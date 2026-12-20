'use client';
import {useRef,useState} from 'react';
import { API_BASE_URL } from '@/lib/constants';
import {compareWords,excerptSrt} from './speechComparison';

type Word={start:number;end:number;text:string};
type Segment={start:number;end:number;raw:string;display:string;words:Word[]};
type Check={raw:string;display:string;reference?:string;audio:string;duration:number;segments:Segment[]};

function Results({output,language}:{output:Check;language:string}){
  const player=useRef<HTMLAudioElement>(null);
  const stop=useRef<number|undefined>(undefined);
  const [reference,setReference]=useState(output.reference||'');
  const segments=output.segments.length?output.segments:[{start:0,end:output.duration,raw:'',display:'',words:[]}];
  const [edited,setEdited]=useState(segments.map(s=>s.display));
  const before=compareWords(reference,output.display);
  const after=compareWords(reference,edited.join(' '));
  const srt=excerptSrt(segments.map((s,i)=>({...s,text:edited[i]})));
  function replay(word:Word){
    const audio=player.current;
    if(!audio)return;
    audio.currentTime=Math.max(0,word.start-.1);
    stop.current=word.end+.12;
    void audio.play();
  }
  return <div className="grid gap-2 py-3 text-sm">
    <audio className="w-full" ref={player} controls src={'data:audio/wav;base64,'+output.audio}
      onPause={()=>{stop.current=undefined}} onTimeUpdate={e=>{
        if(stop.current!==undefined&&e.currentTarget.currentTime>=stop.current)e.currentTarget.pause();
      }}/>
    <p><b>Raw Whisper transcript</b><br/>{output.raw||'No speech detected'}</p>
    {language==='hinglish'&&<p><b>Romanized transcript</b><br/>{output.display}</p>}
    <label>{output.reference?'Sample script':'Reference transcript (optional)'}
      <textarea rows={3} maxLength={1800} className="w-full p-2" value={reference} readOnly={!!output.reference}
        placeholder={language==='hinglish'?'Type the spoken words in Roman Hinglish':'Type the words you hear'}
        onChange={e=>setReference(e.target.value)}/>
    </label>
    {segments.map((segment,i)=><div className="grid gap-1" key={i}>
      {segment.words.length>0&&<div className="flex flex-wrap gap-1">
        <small className="w-full">Select a word to replay it.</small>
        {segment.words.map((word,j)=><button key={j} type="button" className="rounded border px-1.5 py-1"
          title={'Replay at '+word.start.toFixed(2)+' s'} onClick={()=>replay(word)}>{word.text}</button>)}
      </div>}
      <label>Corrected caption · {segment.start.toFixed(2)}–{segment.end.toFixed(2)} s
        <textarea className="w-full p-2" rows={2} value={edited[i]} maxLength={1800}
          onChange={e=>setEdited(edited.map((text,index)=>index===i?e.target.value:text))}/>
      </label>
    </div>)}
    {before&&after&&<div role="status">
      <b>Word edits against {before.count} reference words</b>
      <p>{language==='hinglish'?'Romanized':'Raw'} {before.edits} · Corrected {after.edits}</p>
      <small>Counts missing, extra and changed words. Ignores case and most punctuation. Spelling variants count.</small>
    </div>}
    <div className="flex flex-wrap gap-3">
      <button type="button" className="underline" onClick={()=>setEdited(segments.map(s=>s.display))}>Reset captions</button>
      {srt&&<a className="underline" href={'data:text/plain;charset=utf-8,'+encodeURIComponent(srt)}
        download={'speech-'+language+'.srt'}>Download excerpt SRT</a>}
    </div>
    <small>Reference and edits stay in this tab. Times start at the beginning of this excerpt.</small>
  </div>;
}
export default function SpeechCheck({asset,local}:{asset?:string;local?:boolean}){
  const [language,setLanguage]=useState('hinglish');
  const [source,setSource]=useState(false);
  const [time,setTime]=useState('0');
  const [output,setOutput]=useState<Check>();
  const [message,setMessage]=useState('');
  const [loading,setLoading]=useState(false);
  async function listen(){
    setOutput(undefined);setMessage('Listening on this device…');setLoading(true);
    try{
      const r=await fetch(API_BASE_URL+'/api/speech-check',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({language,asset:source?asset:undefined,start:source?Number(time):0})});
      const value=await r.json();
      if(!r.ok)throw Error(typeof value.detail==='string'?value.detail:'Check the source and time.');
      setOutput(value);setMessage('');
    }catch(e){setMessage(e instanceof Error?e.message:'Speech check unavailable.');}
    finally{setLoading(false);}
  }
  return <details className="provider-note">
    <summary className="cursor-pointer py-2">Test speech recognition</summary>
    <p className="pb-2">Compare the audio and local transcript before editing. This check leaves your project unchanged.</p>
    <fieldset disabled={loading} onChange={()=>{setOutput(undefined);setMessage('');}} className="grid gap-2">
      <label>Language<select className="w-full p-2" value={language} onChange={e=>setLanguage(e.target.value)}>
        <option value="en">English</option><option value="hi">Hindi</option><option value="hinglish">Hinglish</option>
      </select></label>
      {asset&&<label className="review-switch"><input type="checkbox" checked={source} onChange={e=>setSource(e.target.checked)}/>Use 12 seconds from this upload</label>}
      {source?<label>Start in seconds<input type="number" min={0} step="any" value={time} onChange={e=>setTime(e.target.value)}/></label>
        :<small>Uses a synthetic voice. Results on real recordings can vary.</small>}
      <button type="button" className="studio-button" disabled={local===false||(source&&(!time||Number(time)<0))} onClick={()=>void listen()}>Check {source?'upload':'sample'}</button>
    </fieldset>
    <span role="status">{local===false?'Install local Whisper to run this check.':message}</span>
    {output&&<Results output={output} language={language}/>}
  </details>;
}
