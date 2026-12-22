import { useEffect, useRef, useState } from 'react';
import { Layers, Plus, Trash2, Play, Loader2 } from 'lucide-react';
import looks from '@/lib/titleLooks.json';
import { API_BASE_URL } from '@/lib/constants';

export type Title = typeof looks[number]['fx'] & {paper?:string;layout?:"left"|"center"|"right"|"";motif?:string;palette?:string;editorial?:boolean;spatial?:boolean; face_safe?:boolean; auto_text?:boolean};
import type { AudioPlan } from './StyleLibrary';
const groups = ['All', ...new Set(looks.map(item => item.group))];
const clip = (id: string) => '/looks/' + id + '.mp4';
const field = 'w-full min-w-0 rounded-lg border border-zinc-700 bg-zinc-800 p-2.5 text-sm text-white';

function Tile({id}: {id:string}) {
  const ref = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const obs = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        el.play().catch(() => undefined);
      } else el.pause();
    });
    obs.observe(el);
    return () => obs.disconnect();
  }, []);
  return <video ref={ref} muted loop playsInline preload="none" poster={'/looks/'+id+'.webp'} src={clip(id)}
    className="w-full aspect-[9/16] object-cover" />;
}

export default function TitleStudio({compact=false, rvm, localUnavailable=false, titles, setTitles, filename, jobId, clipIndex, audio, captionStyle, captionColor, captionChunk}: {
  rvm?:boolean; localUnavailable?:boolean;
  compact?:boolean; captionStyle?:string; captionColor?:string; captionChunk?:number;
  audio?: AudioPlan;
  jobId?:string; clipIndex?:number;
  titles: Title[]; setTitles: (value:Title[]) => void; filename?:string;
}) {
  const [index, select] = useState(0);
  const [group, filter] = useState('All');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<{key:string;url:string}>();
  const [fallback, setSample] = useState(looks[0]);
  const selected = Math.min(index, Math.max(0, titles.length-1));
  const fx = titles[selected];
  const sample = looks.find(l=>fx && l.fx.font===fx.font && l.fx.finish===fx.finish && l.fx.behind===fx.behind && l.fx.motion===fx.motion) ?? fallback;
  const key = JSON.stringify([rvm,filename,jobId,clipIndex,titles,selected,audio,captionStyle,captionColor,captionChunk]);
  const rendered = !!fx && result?.key === key;
  const full = titles.length && Math.max(...titles.map(t=>t.start+t.seconds))-Math.min(...titles.map(t=>t.start)) <= 12;
  const invalid = titles.some(t=>t.seconds<1 || t.seconds>8 || t.start<0 || t.start>7200 || !t.text.replace(/[{}\\]/g,'').trim());
  useEffect(() => () => { if(result) URL.revokeObjectURL(result.url); }, [result]);
  function update(patch: Partial<Title>) {
    setError('');
    setTitles(titles.map((v,i)=> i===selected ? {...v,...patch} : v));
  }
  function choose(item: typeof looks[number]) {
    setSample(item);
    if (!fx) { setTitles([{...item.fx,face_safe:true,auto_text:!jobId}]); select(0); return; }
    const custom = jobId || !fx.auto_text;
    update({...item.fx, spatial:!!item.fx.spatial, start:fx.start, seconds:fx.seconds, text:custom ? fx.text : item.fx.text});
  }
  async function preview() {
    setBusy(true);
    setError('');
    try {
      const previewTitles=(full?titles:[fx]).map(t=>rvm===false?{...t,behind:false,spatial:false,background:'original'}:t);
      const response = await fetch(API_BASE_URL+'/api/title-preview',{
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({filename, caption_style:captionStyle, caption_color:captionColor, caption_chunk:captionChunk, music_file:audio?.file, music_volume:audio?.volume, beat_sync:audio?.sync, job_id: jobId, clip_index: clipIndex, title_fx:previewTitles}),
      });
      if (!response.ok) {
        const data = await response.json().catch(()=>({}));
        throw new Error(typeof data.detail === 'string' ? data.detail : 'Check title text and timing.');
      }
      setResult({key,url:URL.createObjectURL(await response.blob())});
    } catch (e) { setError(e instanceof Error ? e.message : 'Preview failed'); }
    finally { setBusy(false); }
  }
  return <section aria-label="Title effects" className="bg-zinc-950 text-zinc-100 rounded-3xl p-4 sm:p-5 space-y-4 min-w-0">
    <div className="flex items-center justify-between">
      <h3 className="flex items-center gap-2 text-base font-bold"><Layers size={18} className="text-amber-300"/>Title effects</h3>
      <span className="text-xs text-zinc-400">{titles.length} / 5 titles</span>
    </div>
    {!compact&&<>
    <div className="flex flex-wrap gap-1.5">
      {groups.map(g=><button key={g} type="button" aria-pressed={group===g} onClick={()=>filter(g)}
        className="rounded-full px-3 py-2 text-xs bg-zinc-800 aria-pressed:bg-amber-300 aria-pressed:text-zinc-950">{g}</button>)}
    </div>
    <div className="grid grid-cols-3 sm:grid-cols-4 gap-2 overflow-y-auto max-h-80 p-1">
      {looks.filter(x=>group==='All'||x.group===group).map(item=>
        <button type="button" key={item.id} onClick={()=>choose(item)}
          aria-pressed={!!fx && fx.font===item.fx.font && fx.motion===item.fx.motion && fx.finish===item.fx.finish}
          className="rounded-xl overflow-hidden bg-zinc-800 aria-pressed:ring-2 ring-amber-300 hover:brightness-110">
          <Tile id={item.id}/><span className="block py-2 text-[11px] font-semibold">{item.label}</span>
        </button>)}
    </div>
    </>}
    {compact&&!fx&&<button type="button" className="studio-button" onClick={()=>choose(fallback)}>+ Add a title</button>}
    {!fx&&!compact && <p className="text-xs text-zinc-300">Pick a look for a title layer. Edit the text and placement below.</p>}
    {fx && <>
      <div className="flex flex-wrap items-center gap-2">
        {titles.map((t,i)=><button key={i} type="button" onClick={()=>{ select(i);setSample(looks.find(x=>x.fx.font===t.font && x.fx.motion===t.motion) || looks[0]);}}
          aria-pressed={selected===i} className="max-w-32 truncate rounded-lg bg-zinc-800 py-2 px-3 text-xs aria-pressed:bg-white aria-pressed:text-zinc-900">{i+1} · {t.text||'Title'}</button>)}
        {titles.length<5 && <button type="button" className="flex items-center gap-1 text-xs text-amber-300 p-2" onClick={()=>{
          setTitles([...titles,{...fx, start:Math.min(7200,fx.start+fx.seconds)}]);select(titles.length);
        }}><Plus size={14}/>Add layer</button>}
        <button type="button" className="ml-auto p-2" aria-label="Remove title" onClick={()=>{setTitles(titles.filter((_,i)=>i!==selected));select(0);}}><Trash2 size={16}/></button>
      </div>
      <div className="flex gap-2">
        <input className={field} aria-label="Title text" placeholder="Your title" value={fx.text}
          maxLength={48} required onChange={e=>update({text:e.target.value,auto_text:false})}/>
        <input className="w-12 h-11 cursor-pointer rounded-md bg-zinc-800 p-1" type="color" aria-label="Title color"
          value={fx.color} onChange={e=>update({color:e.target.value})}/>
      </div>
      {invalid && <p role="alert" className="text-xs text-amber-300">Check the text and duration of every layer (1–8 seconds).</p>}
      <div className="flex flex-wrap gap-4 text-sm">
        <label><input type="checkbox" checked={fx.behind} onChange={e=>update({behind:e.target.checked})} className="accent-amber-300"/> Behind person</label>
        <label><input type="checkbox" checked={fx.stack} onChange={e=>update({stack:e.target.checked})} className="accent-amber-300"/> {fx.finish==='verse'?'Three lines':'Two lines'}</label>
      </div>
      {fx.behind&&['trace','cover','cutout','aura'].includes(fx.finish)&&<p className="text-xs text-zinc-300">
        {fx.finish==='trace'?'The fill goes behind the speaker. The outline stays in front.':fx.finish==='cover'?'Use two lines for a headline behind the subject and a second line in front.':'The colored edge follows the subject as they move.'}
      </p>}
      <div className="flex flex-wrap gap-3 text-xs text-zinc-200">
        <label><input type="checkbox" checked={!!fx.spatial} onChange={e=>update({spatial:e.target.checked})}/> 3D tracking</label>
        <label><input type="checkbox" checked={!!fx.face_safe} onChange={e=>update({face_safe:e.target.checked})}/> Avoid faces</label>
        {!jobId && <label><input type="checkbox" checked={!!fx.auto_text} onChange={e=>update({auto_text:e.target.checked})}/> Words from speech</label>}
      </div>
      {fx.auto_text && !jobId && <p className="text-xs text-amber-200">The title uses words from your speech. Type a title to override it.</p>}
      <label className="block text-xs text-zinc-300">Background behind subject
        <select value={fx.background} className={field+' mt-1'} onChange={e=>update({background:e.target.value})}>
          <option value="original">Original</option><option value="blur">Soft blur</option>
          <option value="mono">Black and white</option><option value="darken">Dim lights</option>
          <option value="warm">Warm tint</option>
        </select>
      </label>
      <div className="grid grid-cols-2 gap-3 text-xs text-zinc-300">
        {(['motion','finish','font'] as const).map(prop=><label key={prop} className="capitalize">{prop}
          <select className={field+' capitalize mt-1'} value={fx[prop]} onChange={e=>update({[prop]:e.target.value})}>
            {[...new Set(looks.map(x=>x.fx[prop]))].map(v=><option key={v}>{v}</option>)}
          </select></label>)}
        <label>Tilt · {fx.tilt}°<input type="range" min={-15} max={15} value={fx.tilt} onChange={e=>update({tilt:+e.target.value})} className="w-full accent-amber-300 h-10" /></label>
        {(['position','size'] as const).map(prop=><label key={prop} className="capitalize">{prop} · {fx[prop]}%
          <input type="range" min={prop==='size'?50:10} max={prop==='size'?100:80} value={fx[prop]}
            onChange={e=>update({[prop]:+e.target.value})} className="w-full accent-amber-300 h-7"/></label>)}
        <label>Start (s)<input className={field+' mt-1'} type="number" step="0.1" min={0} max={7200} value={fx.start} onChange={e=>update({start:+e.target.value})}/></label>
        <label>Duration (s)<input className={field+' mt-1'} type="number" step="0.1" min={1} max={8} value={fx.seconds} onChange={e=>update({seconds:+e.target.value})}/></label>
      </div>
      {rvm===false&&titles.some(t=>t.behind)&&<p className="text-xs text-amber-300">Subject masking is unavailable. Preview uses foreground titles.</p>}
      {localUnavailable&&<p className="text-xs text-amber-300">Install the local speech model for previews with your own speech.</p>}
      <button type="button" disabled={busy||invalid||localUnavailable} onClick={preview} className="bg-amber-300 disabled:opacity-60 w-full rounded-xl flex justify-center items-center gap-2 font-bold text-sm text-black py-3">
        {busy ? <Loader2 size={16} className="animate-spin"/>:<Play size={16}/>}
        {busy?'Rendering…': (full?(!jobId&&titles.some(t=>t.auto_text)?'Preview speech titles':'Preview titles'):'Preview selected layer')+(jobId?' on clip':filename?' on my video':' on sample')}
      </button>
      <p className="text-xs text-zinc-400">Title study · 9:16 center crop. Check the full render for framing and effects. Press play for sound. {full?'Shows up to 12 seconds.':'Layers span over 12 seconds.'} Timing uses the edited video for export. {jobId ? 'When replacing titles, the preview uses original footage before cuts.' : 'Upload a file to preview your own footage.'}</p>
      {error && <p role="alert" className="text-xs text-red-300">{error}</p>}
    </>}
    {(!compact||rendered)&&<div className="space-y-2 text-center">
      <video key={rendered ? result.url : sample.id} src={rendered ? result.url : clip(sample.id)}
        aria-label="Title preview" playsInline autoPlay={!rendered} controls muted={!rendered} loop className="w-56 max-w-full aspect-[9/16] rounded-2xl mx-auto bg-black"/>
      <p className="text-xs text-zinc-400">{rendered ? (jobId?'Clip preview':filename?'Upload preview':'Custom sample') : 'Stock demo · '+sample.label}</p>
    </div>}
  </section>;
}
