'use client';

import {useState} from 'react';
import type {PackSetup} from '@/lib/constants';
import {uploadVideo} from '@/lib/api';
import packs from './editPacks.json';
import './packControls.css';

type Props={value:PackSetup; change:(value:PackSetup)=>void; review?:boolean;
  disabled?:boolean; uploading?:(busy:boolean)=>void};
export default function PackControls({value,change,review,disabled,uploading}:Props){
  const [error,setError]=useState('');
  const pack=packs.find(item=>item.id===value.id);
  const cinema=pack?.group==='Cinema';
  const update=(patch:Partial<PackSetup>)=>change({...value,...patch});
  async function add(files:File[]){
    if(!files.length)return;
    if(files.length>5){setError('Choose up to five videos.');return;}
    setError('');
    uploading?.(true);
    try{
      const assets=[];
      for(const file of files) assets.push((await uploadVideo(file)).filename);
      update({assets,cards:true});
    }catch(err){setError(err instanceof Error?err.message:'Unable to read the clips.');}
    finally{uploading?.(false);}
  }
  return <details className="pack-controls">
    <summary>{review?pack?.name+' · Edit graphics':'Customize graphics'}</summary>
    <fieldset disabled={disabled}>
      <label className="pack-toggle"><input type="checkbox" checked={value.cards} onChange={e=>update({cards:e.target.checked})}/>{['comment','reply'].includes(value.id)?'Animated reply':pack?.paper?'Motion sequence':'Photo sequence'}</label>
      {value.cards&&<>
        <label>Sequence headline<input value={value.headline} placeholder={value.text||'From speech'} maxLength={44} onChange={e=>update({headline:e.target.value})}/></label>
        <label>Start in edited seconds<input type="number" step=".1" min={0} max={7200} placeholder={value.at===undefined?'Automatic':'Auto · '+value.at.toFixed(1)}
          value={value.manual_at?value.at??'':''} onChange={e=>update({at:e.target.value===''?undefined:Number(e.target.value),manual_at:e.target.value!==''})}/></label>
        {!['comment','reply','ribbon','typecase'].includes(value.id)&&<><small>{value.assets?.length?value.assets.length+' custom videos':cinema?'Live center with frames from this cut.':'Uses frames from this cut.'}</small>
        {uploading&&<label className="pack-file">Choose up to five videos<input type="file" multiple accept="video/*" onChange={e=>{void add(Array.from(e.target.files||[]));e.target.value='';}}/></label>}
        {!!value.assets?.length&&<button type="button" onClick={()=>update({assets:[]})}>Use frames from this cut</button>}</>}
      </>}
      <label className="pack-toggle"><input type="checkbox" checked={value.emphasis!==false} onChange={e=>update({emphasis:e.target.checked})}/>{cinema?'Animate key phrases from speech':'Emphasize a later word'}</label>
      {cinema&&value.emphasis!==false&&value.beats_fx?.map(cue=>{
        const key=cue.source||cue.text;
        return <label key={cue.start}>Phrase at {cue.start.toFixed(1)}s · {cue.role}
          <input value={value.phrases?.[key]??cue.text} maxLength={32} placeholder="Hidden when empty"
            onChange={e=>update({phrases:{...value.phrases,[key]:e.target.value}})}/>
        </label>;
      })}
      {value.emphasis!==false&&<label>Highlight {value.accent_at!==undefined?'· '+value.accent_at.toFixed(1)+'s':''}
        <input maxLength={28} placeholder={value.accent_word||'Auto · for cuts of 10s or more'} value={value.accent_text||''} onChange={e=>update({accent_text:e.target.value})}/></label>}
      {value.emphasis!==false&&<label>Highlight position
        <select value={value.accent_position||'lower'} onChange={e=>update({accent_position:e.target.value==='upper'?'upper':'lower'})}>
          <option value="lower">Above captions</option><option value="upper">Near the top</option>
        </select></label>}
      <label>Comment prompt<input maxLength={28} placeholder="Optional keyword" value={value.keyword} onChange={e=>update({keyword:e.target.value})}/></label>
      <label>Closing tag<input maxLength={45} placeholder="Optional @handle" value={value.handle} onChange={e=>update({handle:e.target.value})}/></label>
      {error&&<small role="alert">{error}</small>}
    </fieldset>
  </details>;
}
