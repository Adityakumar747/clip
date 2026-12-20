'use client';

import { useEffect, useRef, useState } from 'react';
import { ArrowUpRight, Bookmark, Check, ChevronLeft, ChevronRight, Maximize2, Play, Search, X } from 'lucide-react';
import looks from '@/lib/titleLooks.json';
import {API_BASE_URL} from '@/lib/constants';

export type Look = typeof looks[number];
const featured = ['island','scrap','midnight','dash','luma','tours','grit','takeaway','tune','vogue','sundown','headlinefx','frame','mint','stanza','silhouette','wildcard','disc','noise','picture','press'];
const collection = [...featured.map(id=>looks.find(t=>t.id===id)!),...looks.filter(t=>!featured.includes(t.id))];
const categories = ['All','New','Depth','Multiline','Dynamic','Editorial','Cutouts','Creators','Spatial','FX','Playful','Retro'];
function belongs(item:Look, group:string){
  if(group==='All')return true;
  if(group==='Depth')return item.fx.behind;
  if(group==='Multiline')return item.fx.stack;
  if(group==='New')return 'startAt' in item;
  if(group==='Cutouts')return ['aura','cutout','trace'].includes(item.fx.finish);
  return item.group===group;
}
const labels:Record<string,string> = {Depth:'Behind person',Creators:'Speakers',Spatial:'3D tracking',FX:'Neon & FX'};
const key='clipstudio.saved.templates.v1';
const url=(item:Look)=>'/looks/'+item.id;

export function TemplateGallery({current,choose,customize,filename,rvm,localOnly,localWhisper}:{current:string;rvm?:boolean;localOnly?:boolean;localWhisper?:boolean;filename?:string;choose:(t:Look)=>void;customize:()=>void}) {
  const [query,search]=useState('');
  const [group,filter]=useState('All');
  const [hover,preview]=useState('');
  const [saved,setSaved]=useState<string[]>([]);
  const [focus,inspect]=useState<Look>();
  const [reduced,setReduced]=useState(false);
  const [warning,setWarning]=useState('');
  const [testUrl,setTestUrl]=useState('');
  const [testing,setTesting]=useState(false);
  const [speech,setSpeech]=useState(false);
  const [testError,setTestError]=useState('');
  const request=useRef<AbortController|null>(null);
  useEffect(()=>()=>{request.current?.abort();},[]);
  useEffect(()=>()=>{if(testUrl)URL.revokeObjectURL(testUrl);},[testUrl]);
  function clearTest(){
    request.current?.abort();
    setTesting(false);setTestUrl('');setTestError('');
  }
  async function onFootage(item:Look,words=false){
    if(testUrl&&speech===words){clearTest();return;}
    setSpeech(words);setTestUrl('');
    const job=new AbortController();
    request.current=job;
    setTesting(true);setTestError('');
    try{
      const result=await fetch(API_BASE_URL+'/api/title-preview',{
        method:'POST',headers:{'Content-Type':'application/json'},signal:job.signal,
        body:JSON.stringify({filename,title_fx:[{...item.fx,face_safe:true,auto_text:words,behind:item.fx.behind&&rvm!==false,spatial:item.fx.spatial&&rvm!==false,background:rvm===false?'original':item.fx.background}]}),
      });
      if(!result.ok){
        const data=await result.json().catch(()=>({}));
        throw Error(typeof data.detail==='string'?data.detail:'Unable to preview this title.');
      }
      const blob=await result.blob();
      if(!job.signal.aborted)setTestUrl(URL.createObjectURL(blob));
    }catch(err){
      if(!job.signal.aborted)setTestError(err instanceof Error?err.message:'Preview unavailable.');
    }finally{if(!job.signal.aborted)setTesting(false);}
  }
  const dialog=useRef<HTMLDialogElement>(null);
  const rail=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    const motion=matchMedia('(prefers-reduced-motion: reduce)');
    const sync=()=>setReduced(motion.matches);
    queueMicrotask(()=>{
      sync();
      try {
        const ids=JSON.parse(localStorage.getItem(key)||'[]');
        if(Array.isArray(ids))setSaved(ids.filter(id=>typeof id==='string'));
      }catch{setWarning('Saved templates are unavailable in this browser.');}
    });
    motion.addEventListener('change',sync);
    return ()=>motion.removeEventListener('change',sync);
  },[]);
  function save(id:string){
    const next=saved.includes(id)?saved.filter(x=>x!==id):[...saved,id];
    setSaved(next);
    try{localStorage.setItem(key,JSON.stringify(next));}catch{setWarning('Bookmarks will last for this session only.');}
  }
  const matches=collection.filter(item=>
    (group==='Saved'?saved.includes(item.id):belongs(item,group))&&
    query.toLowerCase().trim().split(/\s+/).every(word=>[item.label,item.group,labels[item.group],item.fx.behind?'behind person subject depth':'',item.fx.stack?'stack multiline':'',item.fx.text,item.fx.motion,item.fx.font,item.fx.finish].join(' ').toLowerCase().includes(word)));
  function open(item:Look){
    inspect(item);
    dialog.current?.showModal();
  }
  function step(direction:number){
    const next=(matches.findIndex(x=>x.id===focus?.id)+direction+matches.length)%matches.length;
    clearTest();inspect(matches[next]);
  }
  return <section className="styles-pane" aria-label="Template gallery">
    <div className="create-spread catalog-heading">
      <div className="create-inline"><h2>Pick a style</h2><span className="template-count">{matches.length}</span></div>
      <label className="template-search"><Search size={16}/><input aria-label="Search templates" value={query} placeholder="Search styles" onChange={e=>search(e.target.value)}/>
        {query&&<button aria-label="Clear search" onClick={()=>search('')}><X size={15}/></button>}
      </label>
    </div>
    <div className="categories-wrap">
      <div className="categories" ref={rail}>{categories.map(c=><button key={c} className="category" aria-pressed={group===c}
        onClick={e=>{filter(c);e.currentTarget.scrollIntoView({block:'nearest',inline:'nearest'});}}>
        {labels[c]||c}
      </button>)}</div>
      <button className="rail-edge" aria-label="More categories" onClick={()=>{
        const el=rail.current!;
        el.scrollTo({left:el.scrollWidth-el.scrollLeft<=el.clientWidth+2?0:el.scrollLeft+el.clientWidth*.7,behavior:reduced?'instant':'smooth'});
      }}><ChevronRight size={16}/></button>
      <button className="category saved-filter" aria-label="Saved templates" title="Saved templates" aria-pressed={group==='Saved'}
        onClick={()=>filter(group==='Saved'?'All':'Saved')}><Bookmark size={15} fill={group==='Saved'?'currentColor':'none'}/>{saved.length||null}</button>
    </div>
    {warning&&<p role="status">{warning}</p>}
    <div className="template-grid">
      {matches.map(item=>{
        const selected=current===item.id;
        const marked=saved.includes(item.id);
        const play=!focus&&!reduced&&((hover||current)===item.id);
        return <article key={item.id} data-chosen={selected}
          onPointerEnter={e=>{if(e.pointerType==='mouse')preview(item.id);}} onPointerLeave={()=>preview('')}>
          <button className="choose-template" aria-label={'Select '+item.label} aria-pressed={selected} onClick={()=>choose(item)}
            onFocus={()=>preview(item.id)} onBlur={()=>preview('')}>
            <span className="card-art">
              <video key={play?'live':'still'} aria-hidden muted playsInline loop autoPlay={play} preload={play?'auto':'none'}
                  poster={url(item)+'.webp'} src={play?url(item)+'.mp4':undefined}/>
              {selected&&<span className="selected-icon"><Check size={15} strokeWidth={3}/></span>}
              <span className="card-kicker">{item.group==='Spatial'?'3D':item.group}</span>
            </span>
            <span className="template-name">{item.label}</span>
          </button>
          <button className="template-save" aria-pressed={marked} onClick={()=>save(item.id)} aria-label={(marked?'Unsave ':'Save ')+item.label}>
            <Bookmark size={16} fill={marked?'currentColor':'none'}/>
          </button>
          <button className="template-enlarge" aria-label={'Play '+item.label} onClick={()=>open(item)}><Maximize2 size={14}/></button>
        </article>;
      })}
    </div>
    {!matches.length&&<div className="no-templates"><Bookmark size={24}/><strong>{group==='Saved'&&!saved.length?'Bookmark your favorite styles':'No styles found'}</strong>
      <button className="studio-button" onClick={()=>{search('');filter('All');}}>Show all styles</button></div>}
    <dialog className="look-modal" ref={dialog} onClose={()=>{clearTest();inspect(undefined);}}
      onKeyDown={e=>{if(e.target instanceof HTMLVideoElement)return;if(e.key==='ArrowRight')step(1);if(e.key==='ArrowLeft')step(-1);}} aria-label="Motion preview">
      {focus&&<>
        <div className="create-spread"><h3>{focus.label}</h3><button aria-label="Close preview" className="icon-btn" onClick={()=>dialog.current?.close()}><X size={18}/></button></div>
        <div className="template-theater">
          <button className="icon-btn" aria-label="Previous style" onClick={()=>step(-1)}><ChevronLeft size={18}/></button>
          <video key={testUrl||focus.id} src={testUrl||url(focus)+'.mp4'} controls autoPlay loop muted playsInline/>
          <button className="icon-btn" aria-label="Next style" onClick={()=>step(1)}><ChevronRight size={18}/></button>
        </div>
        <p className="template-meta">{focus.fx.behind?'Behind person · ':''}{focus.fx.font} · {focus.fx.motion} · {focus.fx.finish}</p>
        {testError&&<p className="creator-error" role="alert">{testError}</p>}
        {testUrl&&<p className="try-caption">{speech?'Speech-derived title':'Sample copy'} · 9:16 center crop. Use Render preview to check all layers.</p>}
        {focus.fx.behind&&rvm===false&&<p className="try-caption">RVM model unavailable. Your edit will use foreground text.</p>}
        {!(localOnly&&filename&&localWhisper===false)&&<button className="inline-link mx-auto mt-2" disabled={testing} onClick={()=>void onFootage(focus,true)}>
          {testUrl&&speech?'Show style':filename?'Preview my words':'Preview sample speech'}
        </button>}
        <div className="create-inline">
          <button className="studio-button" disabled={testing} onClick={()=>void onFootage(focus)}>{testing?'Rendering…':testUrl&&!speech?'Show style':filename?'Try on upload':'Try on demo'}</button>
          <button className="studio-button" onClick={()=>{choose(focus);dialog.current?.close();customize();}}>Customize <ArrowUpRight size={15}/></button>
          <button className="studio-button primary" onClick={()=>{choose(focus);dialog.current?.close();}}><Play size={15} fill="currentColor"/>Use style</button>
        </div>
      </>}
    </dialog>
  </section>;
}
