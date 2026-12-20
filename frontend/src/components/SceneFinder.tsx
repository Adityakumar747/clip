'use client';
import { useState } from 'react';
import { Images, Loader2, Plus, Search, Tag } from 'lucide-react';
import { API_BASE_URL } from '@/lib/constants';

export type Scene = {
  id:number; start:number; end:number; at:number; tags:string[];
  label?:string; ocr?:string; objects?:Record<string,number>|null;
};
type Result={items:Scene[]; count:number; ocr:boolean; object_search:boolean};
type Props={jobId:string; disabled:boolean; add:(scene:Scene)=>void; seek:(start:number,end:number)=>void};

export default function SceneFinder({jobId,disabled,add,seek}:Props){
  const [query,setQuery]=useState('');
  const [busy,setBusy]=useState(false);
  const [result,setResult]=useState<Result>();
  const [note,setNote]=useState('');
  const [chosen,setChosen]=useState<Scene>();
  const [label,setLabel]=useState('');
  const [ocr,setOcr]=useState(false);
  const root=API_BASE_URL+'/api/jobs/'+jobId;
  async function search(text:string){
    setBusy(true);setNote('');setChosen(undefined);setQuery(text);
    try{
      const response=await fetch(root+'/scenes',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,ocr})});
      const value=await response.json();
      if(!response.ok)throw Error(typeof value.detail==='string'?value.detail:'Could not analyse the source.');
      setResult(value);
    }catch(e){setResult(undefined);setNote(e instanceof Error?e.message:'Visual search unavailable.');}
    finally{setBusy(false);}
  }
  function choose(scene:Scene){
    setChosen(scene);
    setLabel(scene.label||'');
    setNote('');
    seek(scene.at,scene.end);
  }
  async function save(){
    if(!chosen)return;
    setBusy(true);
    try{
      const response=await fetch(root+'/scene/'+chosen.id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({label})});
      if(!response.ok)throw Error('Could not save the label.');
      const saved:Scene=await response.json();
      setResult(old=>old&&({...old,items:old.items.map(s=>s.id===saved.id?saved:s)}));
      setChosen(saved);
      setNote(saved.label?'Project label saved. Search by this name next time.':'Label cleared.');
    }catch(e){setNote(e instanceof Error?e.message:'Could not save this label.');}
    finally{setBusy(false)}
  }
  const ready=chosen&&chosen.end-chosen.start>=.5;
  return <details className="cs-box">
    <summary className="cursor-pointer font-semibold"><Images className="inline mr-2" size={16}/>Find shots by picture</summary>
    <form className="grid gap-2 min-w-0 mt-3" onSubmit={e=>{e.preventDefault();void search(query)}}>
      <p className="cs-note">Search for objects, cuts, motion, faces, colors or your own labels. Object names are estimates from one frame per shot. Reveal looks for a scene change.</p>
      <div className="cs-row">
        <input aria-label="Visual search" type="search" className="rounded-lg min-w-0 flex-1 px-3 py-2 border border-[var(--e-rule)]" maxLength={160}
          value={query} onChange={e=>setQuery(e.target.value)} placeholder="Try motorcycle, phone or blue"/>
        <button className="cs-btn" disabled={disabled||busy}>{busy?<Loader2 size={15} className="animate-spin"/>:<Search size={15}/>} Search</button>
      </div>
      <div className="cs-row">{['','Reveal','Motion','Face','Audio'].map(x=><button type="button" className="cs-score" key={x}
        disabled={disabled||busy} onClick={()=>search(x)}>{x||'All shots'}</button>)}</div>
      {result?.ocr&&<label className="cs-note cs-row"><input type="checkbox" checked={ocr} onChange={e=>setOcr(e.target.checked)}/>Read on-screen text · up to 24 more keyframes</label>}
      {result&&!result.ocr&&<p className="cs-note">Install Tesseract to enable on-screen text search.</p>}
      {result&&!result.object_search&&<p className="cs-note">Object detection unavailable for this index. Try a color, motion or a saved label.</p>}
    </form>
    <p className="cs-note" role="status">{busy?'Checking local frames…':note || (result?result.count?
      'Showing '+result.items.length+' of '+result.count+' shots · Select a frame to inspect':'No matching shots. Try a color or browse all shots.':'')}</p>
    {!!result?.items.length&&<div className="grid grid-cols-3 gap-2 max-h-64 overflow-auto">
      {result.items.map(scene=><button key={scene.id} className="min-w-0 p-1 border-2 rounded-lg text-left break-words" type="button"
        aria-pressed={chosen?.id===scene.id} disabled={disabled||busy} onClick={()=>choose(scene)}
        style={{borderColor:chosen?.id===scene.id?'var(--e-accent)':'transparent'}}>
        <picture><img src={root+'/scene/'+scene.id} loading="lazy" alt="" className="w-full object-contain aspect-video rounded-md bg-black"/></picture>
        <span className="cs-note">{scene.at.toFixed(1)}s · {scene.label||Object.keys(scene.objects||{}).slice(0,2).join(', ')||scene.tags.find(t=>t!=='scene')||'Shot'}</span>
      </button>)}
    </div>}
    {chosen&&<div className="grid gap-2 min-w-0">
      <p className="cs-note">{chosen.start.toFixed(2)} – {chosen.end.toFixed(2)}s · {chosen.tags.map(t=>t==='reveal'?'possible reveal':t).join(' · ')}</p>
      {!!Object.keys(chosen.objects||{}).length&&<p className="cs-note">Possible objects at {chosen.at.toFixed(2)}s · {Object.keys(chosen.objects||{}).join(' · ')}</p>}
      {chosen.ocr&&<p className="cs-note break-words">Detected text · {chosen.ocr}</p>}
      <div className="cs-row">
        <input className="min-w-0 flex-1 px-3 py-2 rounded-lg border border-[var(--e-rule)]" aria-label="Project shot label" placeholder="Name this shot" maxLength={120} value={label} onChange={e=>setLabel(e.target.value)}/>
        <button type="button" className="cs-btn" onClick={save} disabled={disabled||busy}><Tag size={15}/> Save</button>
      </div>
      <button type="button" className="cs-btn" disabled={disabled||busy||!ready} onClick={()=>add(chosen)}><Plus size={15}/> Add as clip</button>
      {!ready&&<p className="cs-note">This shot is under half a second. Use the custom range to include nearby footage.</p>}
    </div>}
  </details>
}
