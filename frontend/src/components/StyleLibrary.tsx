import { useState } from 'react';
import { Search, Music2, Upload, WandSparkles } from 'lucide-react';
import { API_BASE_URL } from '@/lib/constants';
import looks from '@/lib/titleLooks.json';
import type { Title } from './TitleStudio';

const colors = [
  ['Sun','#FFDC40'],['Ice','#78ECFF'],['Rose','#FF98C5'],['Mint','#92FFC6'],
  ['Paper','#FFF9EB'],['Lilac','#D0AEFF']
];
const formats = [
  {name:'Story', motion:'rise', caption:'editorial_bold', chunk:4, vibe:'story', zoom:'subtle', sfx:'light'},
  {name:'Pulse', motion:'pop', caption:'hormozi_pop', chunk:2, vibe:'viral', zoom:'dynamic', sfx:'viral'},
  {name:'Talk', motion:'fade', caption:'clean_creator', chunk:5, vibe:'podcast', zoom:'subtle', sfx:'off'},
  {name:'Orbit', motion:'drift', caption:'space_tech', chunk:3, vibe:'educate', zoom:'subtle', sfx:'light'},
];
const captions = ['editorial_bold','active_box','bebas_impact','space_tech','minimal_white','impact_1word',
  'hormozi_pop','word_reveal','active_box','bold_karaoke_yellow','editorial_bold','clean_creator',
  'word_reveal','bold_karaoke_yellow','space_tech','minimal_white'];

export const library = looks.flatMap((look,i)=>formats.flatMap((mode,j)=>colors.map(([palette,color],k)=>({
  ...mode, color, family:look.label, sample:look.id,
  name:[look.label,mode.name,palette].join(' · '),
  caption:j===0 ? captions[i%captions.length] : mode.caption,
  title:{...look.fx, color, auto_text:true, face_safe:true, spatial:j===3||Boolean(look.fx.spatial),
    motion:j===0 ? look.fx.motion : mode.motion, size: j===2 ? 75 : 92,
    background:j===3?'darken':look.fx.background,
    seconds:[2.8,1.8,3.5,3][j], tilt: k===5 ? 4 : look.fx.tilt} as Title,
}))));
export type Recipe = typeof library[number];
export type AudioPlan = { file:string; volume:number; sync:boolean };
export const defaultAudio:AudioPlan = {file:'studio_lofi',volume:.12,sync:true};

export function StyleLibrary({choose, selected}: {choose:(style:Recipe)=>void; selected:string}) {
  const [filter,setFilter] = useState('');
  const [page,go] = useState(0);
  const matches = Array.from({length:24},(_,i)=>looks.map((_,j)=>library[j*24+i])).flat().filter(l=>filter.trim().toLowerCase().split(/\s+/).every(
    term=>[l.name,l.title.motion,l.title.finish,l.caption,l.vibe,l.title.spatial?'3D spatial':''].join(' ').toLowerCase().includes(term)));
  const pages = Math.ceil(matches.length/6);
  return <details className="rounded-xl border border-stone-200 bg-stone-50 p-3">
    <summary className="text-sm font-bold cursor-pointer">Style library · {library.length} variations</summary>
    <p className="mt-2 text-xs text-stone-600">{looks.length} title families × 4 editing styles × 6 palettes. Selecting one sets the first title, captions, zooms and SFX.</p>
    <label className="flex gap-2 items-center mt-3 border rounded-lg bg-white p-2">
      <Search size={16}/><input aria-label="Search styles" placeholder="Try Orbit, Podcast or Neon" value={filter}
        onKeyDown={e=>{if(e.key==='Enter')e.preventDefault();}}
        onChange={e=>{setFilter(e.target.value);go(0);}} className="min-w-0 flex-1 text-sm"/>
    </label>
    <div className="flex gap-1 flex-wrap my-2">
      {['All','Story','Pulse','Talk','Orbit'].map(s=><button type="button" className="text-xs rounded-lg px-3 py-2 bg-white border aria-pressed:bg-amber-200"
        key={s} aria-pressed={filter===(s==='All'?'':s)} onClick={()=>{setFilter(s==='All'?'':s);go(0);}}>{s}</button>)}
    </div>
    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
      {matches.slice(page*6,page*6+6).map(item=><button type="button" key={item.name} aria-pressed={selected===item.name}
        className="overflow-hidden bg-zinc-900 text-white text-left rounded-xl aria-pressed:ring-2 ring-amber-500"
        onClick={()=>choose(item)}>
        <div className="flex gap-2 items-center p-2 text-xs font-bold">
          <span style={{background:item.color}} className="rounded-full size-3 shrink-0"/>{item.family}
        </div>
        <div className="text-lg text-center font-black pt-3 pb-4" style={{color:item.color,fontFamily:item.title.font,
          textShadow:item.title.finish==='glow'?'0 0 10px '+item.color:'2px 2px #000', transform:'rotate('+item.title.tilt+'deg)'}}>{item.title.text}</div>
        <div className="bg-black/50 text-xs py-2 text-center">{item.name.split(' · ').slice(1).join(' · ')}</div>
      </button>)}
    </div>
    <div className="flex justify-between items-center mt-2 text-xs">
      <button type="button" className="p-2 disabled:opacity-40" disabled={!page} onClick={()=>go(page-1)}>Previous</button>
      {pages ? (page+1)+' / '+pages+' · '+matches.length+' styles' : 'No matches'}
      <button type="button" className="p-2 disabled:opacity-40" disabled={page+1>=pages} onClick={()=>go(page+1)}>Next</button>
    </div>
  </details>;
}

export function Soundtrack({value,change,loading,setLoading}:{value:AudioPlan;change:(a:AudioPlan)=>void;loading:boolean;setLoading:(v:boolean)=>void}) {
  const [error,show] = useState('');
  async function upload(file?:File) {
    if(!file) return;
    setLoading(true);show('');
    try {
      const body=new FormData();body.append('file',file);
      const res=await fetch(API_BASE_URL+'/api/upload-music',{method:'POST',body});
      if(!res.ok)throw Error('Music upload failed. Use MP3, M4A, WAV, OGG or AAC.');
      const data=await res.json();
      change({...value,file:data.filename,sync:true});
    }catch(err){show(err instanceof Error?err.message:'Music unavailable');}
    finally{setLoading(false);}
  }
  return <section className="rounded-xl bg-amber-50 p-3 space-y-3 text-sm">
    <div className="flex items-center gap-2"><Music2 size={16}/><strong>Soundtrack</strong>
      <label className="ml-auto flex items-center gap-1 cursor-pointer text-xs font-bold"><Upload size={14}/>{loading?'Uploading…':'Use my music'}
        <input type="file" className="sr-only" disabled={loading} accept=".mp3,.wav,.m4a,.ogg,.aac" onChange={e=>upload(e.target.files?.[0])}/></label>
    </div>
    <select className="w-full bg-white rounded-lg p-2 border border-stone-200" aria-label="Music track" value={value.file} onChange={e=>change({...value,file:e.target.value})}>
      <option value="none">Original audio only</option>
      <option value="studio_lofi">Lo-fi hip hop · omfgdude</option>
      {!['none','studio_lofi'].includes(value.file)&&<option value={value.file}>{value.file.slice(9)}</option>}
    </select>
    {value.file!=='none'&&<div className="flex flex-wrap gap-3 items-center justify-between text-xs">
      <label className="flex gap-1 items-center"><input type="checkbox" checked={value.sync} onChange={e=>change({...value,sync:e.target.checked})}/><WandSparkles size={14}/>Beat sync</label>
      <label className="flex items-center gap-2">Mix {Math.round(value.volume*100)}%<input type="range" min="0" max="0.5" step=".01" value={value.volume} onChange={e=>change({...value,volume:+e.target.value})}/></label>
    </div>}
    {error && <p role="alert">{error}</p>}
  </section>
}
