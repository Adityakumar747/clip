'use client';

import { useRef, useState } from 'react';
import { GalleryHorizontal, X } from 'lucide-react';
import { API_BASE_URL, ReviewCandidate } from '@/lib/constants';
import packs from './editPacks.json';
import styles from './CompareDesigns.module.css';

type Example={changes:Partial<ReviewCandidate>;notes:string[];video:string};
type Card={id:string;result?:Example;error?:string;pending?:boolean};

export default function CompareDesigns({jobId,clip,disabled,apply}:{
  jobId:string;clip:ReviewCandidate;disabled:boolean;apply:(next:ReviewCandidate)=>void;
}){
  const modal=useRef<HTMLDialogElement>(null);
  const pending=useRef<AbortController|null>(null);
  const [cards,setCards]=useState<Card[]>([{id:'sky'},{id:'crimson'},{id:'evergreen'}]);
  const [running,setRunning]=useState(false);
  const update=(index:number,value:Partial<Card>)=>setCards(items=>items.map((item,i)=>i===index?{...item,...value}:item));
  function close(){
    pending.current?.abort();pending.current=null;setRunning(false);
    setCards(items=>items.map(({id})=>({id})));
  }
  async function generate(){
    const controller=new AbortController();
    pending.current=controller;setRunning(true);
    for(const [i,card] of cards.entries()){
      if(controller.signal.aborted)break;
      if(card.result)continue;
      update(i,{pending:true,error:undefined});
      try{
        const r=await fetch(API_BASE_URL+'/api/jobs/'+jobId+'/candidates/'+clip.clip_index+'/compare',{
          method:'POST',headers:{'Content-Type':'application/json'},signal:controller.signal,
          body:JSON.stringify({candidate:clip,template:card.id})
        });
        const data=await r.json();
        if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Check this clip and try again.');
        if(!controller.signal.aborted)update(i,{result:data,pending:false});
      }catch(e){
        if(!controller.signal.aborted)update(i,{pending:false,error:e instanceof Error?e.message:'Preview failed.'});
      }
    }
    if(!controller.signal.aborted)setRunning(false);
  }
  return <>
    <button className="cs-btn" disabled={disabled} onClick={()=>modal.current?.showModal()}><GalleryHorizontal size={16}/> Compare looks</button>
    <dialog className={styles.panel} ref={modal} onClose={close} aria-label="Compare looks">
      <div className="cs-row">
        <h2>One clip, three looks</h2>
        <button className="cs-btn" aria-label="Close comparison" onClick={()=>modal.current?.close()}><X size={16}/></button>
      </div>
      <p className="cs-note">Compare graphics, titles, captions and color on the first seven seconds. Your cuts, sound, custom titles and locked layers stay in place.</p>
      <div className={styles.grid}>
        {cards.map(({id,result,error,pending},i)=><section key={i}>
          <select aria-label={'Design '+(i+1)} disabled={running} value={id} onChange={e=>update(i,{id:e.target.value,result:undefined,error:undefined})}>
            {packs.map(p=><option key={p.id} value={p.id} disabled={cards.some((c,j)=>i!==j&&c.id===p.id)}>{p.name}</option>)}
          </select>
          {result?<video controls playsInline preload="metadata" src={'data:video/mp4;base64,'+result.video}
            onPlay={e=>modal.current?.querySelectorAll('video').forEach(v=>{if(v!==e.currentTarget)v.pause();})}/>
            :<div className={styles.tile} aria-live="polite">{pending?'Rendering…':error||'Look 0'+(i+1)}</div>}
          {result&&<><button className="cs-btn prime" onClick={()=>{
            apply({...clip,...result.changes,rendered_clip_url:undefined,rendered_updated_at:undefined});
            modal.current?.close();
          }}>Use this look</button>
          {result.notes.map((note,j)=><p key={j} className="cs-note">{note}</p>)}</>}
        </section>)}
      </div>
      <div className="cs-row">
        <p className="cs-note">Local previews · No changes until you choose a look</p>
        <button className="cs-btn prime" disabled={running||cards.every(c=>c.result)} onClick={()=>void generate()}>
          {running?'Rendering previews…':cards.every(c=>c.result)?'All previews ready':cards.some(c=>c.result)?'Render remaining':'Render three previews'}
        </button>
      </div>
    </dialog>
  </>;
}
