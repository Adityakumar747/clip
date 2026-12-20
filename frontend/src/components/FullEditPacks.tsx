'use client';

import { useEffect, useRef, useState } from 'react';
import { ArrowRight, Check, Layers, Play, X } from 'lucide-react';
import looks from '@/lib/titleLooks.json';
import { SUBTITLE_STYLES } from '@/lib/constants';
import type { Title } from './TitleStudio';
import type { Recipe } from './StyleLibrary';
import packs from './editPacks.json';

export type EditPack = typeof packs[number];
export const packCount = packs.length;
export const packNames = packs.map(p=>p.name);
type PackTitle = Title & {packAccent?:boolean};

export function packDesign(pack:EditPack, lowMotion:boolean) {
  const look=looks.find(x=>x.id===pack.look)!;
  const titles:PackTitle[]=pack.layers.map((effect,i)=>({
    ...look.fx,
    ...(i?{start:0,behind:false,stack:false,tilt:0,background:'original',packAccent:true}:{}),
    ...effect,auto_text:true,face_safe:true,
    ...(lowMotion?{motion:'fade',spatial:false}:{}),
  }));
  const recipe:Recipe={
    sample:look.id,family:look.label,name:pack.name,caption:pack.caption,
    chunk:pack.chunk,color:pack.color,vibe:pack.vibe,motion:titles[0].motion,title:titles[0],
    zoom:lowMotion?'off':pack.zoom,sfx:lowMotion?'off':pack.sfx,
  };
  return {recipe,accents:titles.slice(1)};
}

const base='/pack-previews/';
const groups=['All','New',...new Set(packs.map(pack=>pack.group))];
const modes:Record<string,string>={auto:'Face tracking',screen:'Screen + speaker',speaker:'Active speaker',center:'Center frame'};

export default function FullEditPacks({active,apply,lowMotion,setLowMotion,locks,launch,action,ready}:{
  launch:(pack:EditPack)=>void;
  action:string;
  ready:boolean;
  active:string;
  apply:(pack:EditPack)=>void;
  lowMotion:boolean;
  setLowMotion:(v:boolean)=>void;
  locks:Record<string,boolean>;
}){
  const [playing,play]=useState('');
  const [group,setGroup]=useState('All');
  const [search,setSearch]=useState('');
  const [reduced,reduce]=useState(true);
  const modal=useRef<HTMLDialogElement>(null);
  const [detail,show]=useState<EditPack>();
  const locked=Object.values(locks).filter(Boolean).length;
  useEffect(()=>{
    const match=window.matchMedia('(prefers-reduced-motion: reduce)');
    const sync=()=>reduce(match.matches);
    queueMicrotask(sync);
    match.addEventListener('change',sync);
    return ()=>match.removeEventListener('change',sync);
  },[]);
  const matches=packs.filter(p=>(group==='All'||(group==='New'?!!p.paper:p.group===group))&&
    [p.name,p.group,p.description].join(' ').toLowerCase().includes(search.trim().toLowerCase()))
    .sort((a,b)=>Number(b.group==='Cinema')-Number(a.group==='Cinema')||Number(!!b.paper)-Number(!!a.paper));
  const details=detail?[
    ['Titles', detail.layers.length+(detail.layers.length===1?' opener':' timed titles')],
    ['Captions',SUBTITLE_STYLES.find(s=>s.id===detail.caption)?.name??detail.caption],
    ['B-roll',detail.roll],['Zooms',lowMotion?'off':detail.zoom],['Sound effects',lowMotion?'off':detail.sfx],
    ['Music',detail.music?'Lo-fi · '+Math.round(detail.music*100)+'%':'off'],
    ['Voice cleanup',detail.clean?'on':'off'],['Framing',modes[detail.framing]],
  ]:[];
  return <section aria-label="Full edit packs" className="styles-pane pack-pane">
    <div className="pack-options">
      <div className="categories">{groups.map(g=><button key={g} type="button" className="category" onClick={()=>setGroup(g)} aria-pressed={group===g}>{g}</button>)}</div>
      <label className="review-switch"><input type="checkbox" checked={lowMotion}
        onChange={e=>setLowMotion(e.target.checked)}/>Reduced motion</label>
    </div>
    <div className="pack-search">
      <input type="search" aria-label="Search edit packs" placeholder="Search styles, effects or subjects"
        value={search} onChange={e=>setSearch(e.target.value)}/>
      <span role="status">{matches.length} {matches.length===1?'pack':'packs'}</span>
    </div>
    {!matches.length&&<button type="button" className="inline-link" onClick={()=>{setSearch('');setGroup('All');}}>Show all packs</button>}
    <p className="pack-note">Select a cover to customize, or start an edit with the button below it.
      {lowMotion?' Unlocked motion and sound effects are reduced.':''}
      {locked?' '+locked+' locked '+(locked===1?'layer stays':'layers stay')+' unchanged.':''}</p>
    <div className="template-grid pack-grid">
      {matches.map(pack=>{
        const current=active===pack.name;
        const live=!reduced&&!lowMotion&&!detail&&playing===pack.id;
        const path=base+pack.id;
        return <article key={pack.id} data-chosen={current}
          onPointerEnter={e=>{if(e.pointerType==='mouse')play(pack.id);}} onPointerLeave={()=>play('')}>
          <button className="choose-template" type="button" aria-label={'Apply '+pack.name} aria-pressed={current}
            onFocus={()=>play(pack.id)} onBlur={()=>play('')} onClick={()=>apply(pack)}>
            <span className="card-art">
              <video key={live?'motion':'poster'} aria-hidden muted playsInline loop autoPlay={live} preload="none"
                poster={path+'.webp?v=3'} src={live?path+'.mp4?v=3':undefined}/>
              {current&&<span className="selected-icon"><Check size={15}/></span>}
              {group==='All'&&!!pack.paper&&!current&&<span className="pack-badge">New</span>}
              <span className="card-kicker"><Layers size={11}/>{pack.group}</span>
            </span>
            <span className="template-name">{pack.name}</span>
            <span className="pack-detail">{pack.description}</span>
          </button>
          <button type="button" className="pack-launch" disabled={!ready} onClick={()=>launch(pack)}
            aria-label={action+' with '+pack.name}>{action} <ArrowRight size={15}/></button>
          <button className="pack-play" type="button" aria-label={'Preview '+pack.name} onClick={()=>{show(pack);play('');modal.current?.showModal();}}>
            <Play size={13} fill="currentColor"/>
          </button>
        </article>;
      })}
    </div>
    <dialog ref={modal} className="look-modal pack-modal" aria-label="Edit pack preview" onClose={()=>show(undefined)}>
      {detail&&<>
        <div className="create-spread"><h3>{detail.name}</h3>
          <button aria-label="Close pack preview" className="icon-btn" onClick={()=>modal.current?.close()}><X size={17}/></button></div>
        <div className="pack-view">
          <video key={detail.id} src={base+detail.id+'.mp4?v=3'} autoPlay controls loop playsInline poster={base+detail.id+'.webp?v=3'}/>
          <div>
            <p>{detail.description}</p>
            <dl>{details.map(([k,v])=><div className="create-spread" key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
            <p className="pack-note">{detail.paper?'Motion study with sample text. Captions, music and cutaways are added during editing.':'Sample footage and titles. Your words, framing and cutaways will vary.'} Synthetic narration.</p>
            <button className="studio-button primary" type="button" disabled={!ready} onClick={()=>{modal.current?.close();launch(detail);}}>{action} <ArrowRight size={15}/></button>
          </div>
        </div>
      </>}
    </dialog>
  </section>;
}
