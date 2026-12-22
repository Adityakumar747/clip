import {useEffect, useRef, useState} from 'react';
import {Bookmark, Film, Trash2} from 'lucide-react';
import {API_BASE_URL, type ReferenceStyle} from '@/lib/constants';
import './referenceStyle.css';

const storage='clipstudio:reference-styles:v1';
type Saved={name:string;style:ReferenceStyle};

export function readStyle(value:unknown):ReferenceStyle|undefined{
  if(!value||typeof value!=='object')return;
  const {accent,background,pace,contrast,type_position,energy,family,samples,cuts}=value as ReferenceStyle;
  if(![accent,background].every(c=>typeof c==='string'&&/^#[a-f0-9]{6}$/i.test(c))||
    !Number.isFinite(pace)||pace<1.2||pace>5||!Number.isFinite(energy)||energy<0||energy>1||
    !['paper','noir','punch'].includes(family)||!['light','dark'].includes(contrast)||
    !['upper','lower'].includes(type_position)||samples<1||![samples,cuts].every(n=>Number.isSafeInteger(n)&&n>=0&&n<=5000))return;
  return {accent,background,pace,contrast,type_position,energy,family,samples,cuts};
}

function tone(hex:string){
  const [r,g,b]=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16));
  return .299*r+.587*g+.114*b>145?'#181819':'white';
}

export default function ReferenceStylePicker({value,change,disabled,loading}:{
  value?:ReferenceStyle; change:(v?:ReferenceStyle)=>void; disabled:boolean; loading:(status:string)=>void
}){
  const file=useRef<HTMLInputElement>(null);
  const [name,setName]=useState('');
  const [saved,setSaved]=useState<Saved[]>([]);
  const [notice,setNotice]=useState('');
  const [error,setError]=useState('');
  const [remove,setRemove]=useState('');
  useEffect(()=>{
    try{
      const data=JSON.parse(localStorage.getItem(storage)||'[]');
      if(Array.isArray(data))setSaved(data.flatMap(item=>{
        const style=readStyle(item?.style);
        return typeof item?.name==='string'&&style?[{name:item.name,style}]:[];
      }));
    }catch{setError('Saved styles could not be loaded on this device.')}
  },[]);
  function clear(){setError('');setNotice('');setRemove('')}
  function persist(next:Saved[],message:string){
    clear();
    try{
      localStorage.setItem(storage,JSON.stringify(next));
      setSaved(next);setNotice(message);
    }catch{setError('Could not save to this browser. Check local storage permissions.')}
  }
  async function analyse(media:File){
    clear();
    if(!/\.(mp4|mov|webm|jpg|jpeg|png)$/i.test(media.name)||!media.size){
      setError('Choose a non-empty MP4, MOV, WebM, JPG or PNG.');return;
    }
    if(media.size>120*1024*1024){setError('Choose a reference under 120 MiB.');return}
    loading('Reading reference…');
    try{
      const data=new FormData();
      data.append('file',media);
      const result=await fetch(API_BASE_URL+'/api/reference-style',{method:'POST',body:data,redirect:'error'});
      const json=await result.json();
      if(!result.ok||!readStyle(json)){
        setError(typeof json?.detail==='string'?json.detail:'Could not read this reference. Try a different clip.');return;
      }
      change(readStyle(json));setName('');
      setNotice('Reference style applied. Adjust the settings below or save it for another video.');
    }catch{setError('Could not analyze this reference. Check the local server and try again.')}
    finally{loading('')}
  }
  function update(patch:Partial<ReferenceStyle>){
    clear();if(value)change({...value,...patch});
  }
  const existing=saved.find(x=>x.name===name.trim());
  return <fieldset disabled={disabled} className="reference-lab">
    <div className="create-spread">
      <strong>Reference style</strong>
      {value&&<button type="button" className="inline-link" onClick={()=>{clear();change();setName('')}}>Remove style</button>}
    </div>
    <p className="provider-note">Use a short reel or still for color and layout. Video also sets graphic timing. Analyzed by the ClipStudio server · up to 120 MiB.</p>
    <input hidden type="file" aria-label="Style reference file" ref={file} accept=".mp4,.mov,.webm,.jpg,.jpeg,.png"
      onChange={e=>{const media=e.target.files?.[0];e.target.value='';if(media)void analyse(media)}}/>
    <div className="ref-actions">
      <button type="button" className="studio-button" onClick={()=>file.current?.click()}><Film size={15}/>{value?'Replace reference':'Choose reference'}</button>
      {saved.length>0&&<select aria-label="Saved reference styles" value="" onChange={e=>{
        const item=saved.find(x=>x.name===e.target.value);
        if(item){clear();change(item.style);setName(item.name);setNotice('Applied '+item.name)}
      }}><option value="">Saved styles ({saved.length})</option>{saved.map(x=><option key={x.name}>{x.name}</option>)}</select>}
    </div>
    {value&&<>
      <div className={'ref-swatch ref-'+value.family} style={{background:value.background,color:tone(value.background)}}>
        <span style={{alignSelf:value.type_position==='upper'?'flex-start':'flex-end'}}>The <em style={{background:value.accent,color:tone(value.accent)}}>moment</em></span>
        <small>{value.samples>1?value.samples+' frames · '+value.cuts+' cuts':'Still · default pace'}</small>
      </div>
      <div className="ref-options">
        <label>Composition<select value={value.family} onChange={e=>update({family:e.target.value as ReferenceStyle['family']})}>
          <option value="paper">Paper</option><option value="noir">Noir</option><option value="punch">Punch</option></select></label>
        <label>Title position<select value={value.type_position} onChange={e=>update({type_position:e.target.value as ReferenceStyle['type_position']})}>
          <option value="upper">Upper</option><option value="lower">Lower</option></select></label>
        <label>Accent<input type="color" value={value.accent} onChange={e=>update({accent:e.target.value})}/></label>
        <label>Background<input type="color" value={value.background} onChange={e=>update({background:e.target.value,contrast:tone(e.target.value)==='white'?'dark':'light'})}/></label>
        <label>Pace · {value.pace.toFixed(1)}s<input type="range" aria-label="Reference pace" min={1.2} max={5} step={.1} value={value.pace} onChange={e=>update({pace:e.target.valueAsNumber})}/></label>
        <label>Energy · {Math.round(value.energy*100)}%<input type="range" aria-label="Reference energy" min={0} max={1} step={.01} value={value.energy} onChange={e=>update({energy:e.target.valueAsNumber})}/></label>
      </div>
      <div className="ref-actions">
        <input aria-label="Reference style name" placeholder="Name this look" value={name} maxLength={48} onChange={e=>{clear();setName(e.target.value)}}/>
        <button type="button" className="studio-button" disabled={!name.trim()} onClick={()=>persist([{name:name.trim(),style:value},...saved.filter(x=>x!==existing)],'Style saved in this browser.')}><Bookmark size={14}/>{existing?'Update style':'Save style'}</button>
        {existing&&<button type="button" className="studio-button" aria-label="Delete saved style" onClick={()=>setRemove(existing.name)}><Trash2 size={15}/></button>}
      </div>
      {remove&&<div className="ref-actions"><span>Delete “{remove}” from saved styles?</span>
        <button type="button" className="studio-button" onClick={()=>{persist(saved.filter(x=>x.name!==remove),'Saved style deleted. This edit keeps its settings.');setName('')}}>Delete style</button>
        <button type="button" className="inline-link" onClick={()=>setRemove('')}>Cancel</button></div>}
    </>}
    {error&&<p role="alert" className="creator-error">{error}</p>}
    {notice&&<p role="status" className="provider-note">{notice}</p>}
  </fieldset>;
}
