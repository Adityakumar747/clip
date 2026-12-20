'use client';
import {useRef,useState} from 'react';
import {ArrowDown,ArrowUp,Clapperboard,Copy,Lock,Unlock,Undo2,X} from 'lucide-react';
import {API_BASE_URL} from '@/lib/constants';
import {uploadVideo} from '@/lib/api';
import s from './StoryBuilder.module.css';

type Shot={asset:string;start:number;end:number;role:string;transition:string;enabled:boolean;sound:boolean;locked:boolean;label:string};
type Board={id:string;name:string;style:string;brief:string;version:number;status:string;notice?:string;progress:string;shots:Shot[];history:Shot[][];assets:Record<string,{duration:number;words?:{start:number;end:number;word:string}[]}>;result?:{filename:string;duration:number;video_path:string}};
type Source={url:string;name:string;filename:string;duration:number;local:string};
const src=(name:string)=>API_BASE_URL+'/api/uploaded/'+encodeURIComponent(name);
async function story<T>(path='',method='GET',body?:unknown):Promise<T>{
  const r=await fetch(API_BASE_URL+'/api/stories'+path,{method,cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data=await r.json();
  if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Check the take list and time ranges.');
  return data;
}
export default function StoryBuilder({onReady,packName}:{onReady:(source:Source,finish?:boolean)=>void;packName:string}){
  const dialog=useRef<HTMLDialogElement>(null);
  const [board,setBoard]=useState<Board>();
  const [recent,setRecent]=useState<Board[]>([]);
  const [files,setFiles]=useState<File[]>([]);
  const [name,setName]=useState('');
  const [style,setStyle]=useState('interview');
  const [brief,setBrief]=useState('');
  const [analyze,setAnalyze]=useState(true);
  const [busy,setBusy]=useState('');
  const [error,setError]=useState('');
  const [shots,setShots]=useState<Shot[]>([]);
  const [selected,select]=useState(0);
  const dirty=!!board&&JSON.stringify(shots)!==JSON.stringify(board.shots);
  const duration=shots.reduce((sum,a)=>sum+(a.enabled?a.end-a.start:0),0);
  function update(value:Board){setBoard(value);setShots(value.shots);select(i=>Math.min(i,Math.max(0,value.shots.length-1)));}
  async function task(action:()=>Promise<unknown>){
    setBusy('Preparing…');setError('');
    try{await action();}catch(e){setError(e instanceof Error?e.message:'Could not open the storyboard.');}
    finally{setBusy('');}
  }
  async function load(id:string){
    for(;;){
      const data=await story<Board>('/'+id);
      if(!['analyzing','rendering'].includes(data.status)){
        update(data);if(data.status==='error')setError(data.progress);
        setRecent(await story<Board[]>());return data;
      }
      setBusy(data.progress);
      await new Promise(resolve=>setTimeout(resolve,1400));
    }
  }
  function sendToEditor(data:Board,finish=false){
    const f=data.result;
    if(!f||!dialog.current?.open)return;
    onReady({url:f.video_path,local:src(f.filename),filename:f.filename,name:data.name,duration:f.duration},finish);
    dialog.current.close();
  }
  async function create(auto_render=false,finish=false){
    const assets=[];
    for(const [i,file] of files.entries()){
      setBusy('Checking '+file.name);
      const video=await uploadVideo(file,n=>setBusy('Importing '+(i+1)+' of '+files.length+' · '+n+'%'));
      assets.push(video.filename);
    }
    const {id}=await story<{id:string}>('','POST',{name:name||'New story',assets,style,brief,analyze,auto_render});
    select(0);
    const result=await load(id);
    if(finish&&result.status!=='error')sendToEditor(result,true);
  }
  async function persist(render=false){
    if(!board)return;
    const current=dirty?await story<Board>('/'+board.id,'PUT',{version:board.version,shots}):board;
    update(current);
    if(render){
      await story('/'+current.id+'/render','POST',{version:current.version});
      await load(current.id);
    }
  }
  function move(index:number,other:number){
    if(shots[other]?.locked||!shots[other])return;
    const next=[...shots];[next[other],next[index]]=[next[index],next[other]];setShots(next);select(other);
  }
  function patch(i:number,value:Partial<Shot>){setShots(all=>all.map((x,j)=>j===i?{...x,...value}:x));}
  const focus=shots[selected];
  function snap(i:number,edge:'start'|'end'){
    const item=shots[i], at=item[edge];
    const word=board?.assets[item.asset].words?.find(w=>w.start<at&&w.end>at);
    if(word)patch(i,{[edge]:word[edge]});
  }
  return <>
    <button type="button" className={s.launch} onClick={()=>{dialog.current?.showModal();if(!busy)void task(async()=>setRecent(await story<Board[]>()));}}><Clapperboard size={16}/> Build a story <small>Multiple raw clips</small></button>
    <dialog className={s.sheet} ref={dialog} aria-label="Build a story">
      <div className={s.head}><div><small>RAW FOOTAGE · LOCAL WORKSPACE</small><h2>{board?.name||'Build a story'}</h2></div>
      <button aria-label="Close storyboard" type="button" onClick={()=>dialog.current?.close()}><X size={18}/></button></div>
      <fieldset disabled={!!busy}>
        <div className={s.line}>
          <select aria-label="Saved story" value={board?.id||''} onChange={e=>{
            if(dirty&&!window.confirm('Discard the unsaved changes and switch story?'))return;
            const id=e.target.value;setError('');if(!id){setBoard(undefined);setShots([]);setFiles([]);}else void task(()=>load(id));
          }}><option value="">+ New story</option>{recent.map(b=><option key={b.id} value={b.id}>{b.name} · v{b.version}</option>)}</select>
          {board&&<><button onClick={()=>{if(!dirty||window.confirm('Reload the saved timeline and discard unsaved changes?'))void task(()=>load(board.id))}}>Reload</button><span>{board.id} · v{board.version}</span></>}
        </div>
        {!board?<div className={s.setup}>
          <label className={s.drop}><Clapperboard size={26}/><b>{files.length?files.length+' takes selected':'Select 2–30 raw clips'}</b>
            <span>MP4, MOV, MKV, WebM, M4V or AVI</span>
            <input type="file" accept=".mp4,.mov,.mkv,.webm,.m4v,.avi" multiple onChange={e=>setFiles(Array.from(e.target.files||[]))}/></label>
          {files.length>0&&<div className={s.names}>{files.map((f,i)=><span key={i}>{i+1} · {f.name}</span>)}</div>}
          <label>Story name<input placeholder="Launch week" maxLength={120} value={name} onChange={e=>setName(e.target.value)}/></label>
          <label>Story structure<select value={style} onChange={e=>setStyle(e.target.value)}><option value="interview">Interview · question to answer</option><option value="tutorial">Tutorial · ordered steps</option><option value="launch">Product · result first</option><option value="montage">Montage · file order and fades</option></select></label>
          <label>Opening topic (optional)<textarea rows={2} value={brief} onChange={e=>setBrief(e.target.value)} maxLength={450} placeholder="Which lens is best for portraits?"/></label>
          <label className={s.line}><input type="checkbox" checked={analyze} onChange={e=>setAnalyze(e.target.checked)}/> Use local speech for opening selection, step order and pause cuts</label>
          <p>{style==='montage'?'Keep upload order with fade entrances.':analyze?'Match opening questions to your topic. Name silent shots after the subject to place them near related speech.':'Keep upload order and timing.'} Undo restores the original takes.</p>
          <div className={s.line}>
            <button type="button" className={s.cta} disabled={files.length<2||files.length>30} onClick={()=>void task(()=>create(true,true))}>Build with {packName} →</button>
            <small>Applies your current edit settings locally and opens a review. Keep this window open to continue automatically.</small>
            <button type="button" disabled={files.length<2||files.length>30} onClick={()=>void task(()=>create(true))}>Render assembly only</button>
            <button type="button" disabled={files.length<2||files.length>30} onClick={()=>void task(()=>create())}>Review cuts first</button>
          </div>
        </div>:<>
          {board.status==='error'&&<button onClick={()=>void task(async()=>{
            await story('/'+board.id+'/retry','POST',{version:board.version});await load(board.id);
          })}>Retry interrupted task</button>}
          {board.brief&&<p>{board.brief}</p>}{board.notice&&<p>{board.notice}</p>}
          <p>{Object.keys(board.assets).length} takes · {duration.toFixed(1)}s selected · {shots.filter(a=>!a.enabled).length} skipped · {Math.max(0,Object.values(board.assets).reduce((total,a)=>total+a.duration,0)-duration).toFixed(1)}s removed</p>
          <div className={s.timeline}>{shots.map((x,i)=>x.enabled&&<button key={i} aria-pressed={selected===i} style={{flexGrow:Math.max(.1,x.end-x.start)}} onClick={()=>select(i)}>{i+1} · {x.role}</button>)}</div>
          <div className={s.body}>
            <div className={s.viewer}>
            {board.result&&!dirty?<><video controls playsInline src={src(board.result.filename)}/><small>Rendered master · 1080 × 1920</small></>:focus&&<>
              <video controls playsInline key={focus.asset+selected+focus.start} src={src(focus.asset)} onLoadedMetadata={e=>{e.currentTarget.currentTime=focus.start;}} onTimeUpdate={e=>{if(e.currentTarget.currentTime>=focus.end)e.currentTarget.pause();}} onPlay={e=>{if(e.currentTarget.currentTime>=focus.end)e.currentTarget.currentTime=focus.start;}}/>
              <small>Source · Take {selected+1}</small>
            </>}</div>
            <div className={s.shots}>{shots.map((x,i)=><div key={i} className={s.card} data-selected={i===selected}>
              <div className={s.line}>
                <button onClick={()=>select(i)}>{i+1} · {x.role}</button>
                <label className={s.line}><input type="checkbox" checked={x.enabled} disabled={x.locked} onChange={e=>patch(i,{enabled:e.target.checked})}/>Use</label>
                <button disabled={x.locked||i===0||shots[i-1]?.locked} aria-label="Move earlier" onClick={()=>move(i,i-1)}><ArrowUp size={15}/></button>
                <button disabled={x.locked||i===shots.length-1||shots[i+1]?.locked} aria-label="Move later" onClick={()=>move(i,i+1)}><ArrowDown size={15}/></button>
                <button disabled={x.locked||shots.length===60||shots.slice(i+1).some(a=>a.locked)} aria-label="Duplicate shot" onClick={()=>{const copy=[...shots];copy.splice(i+1,0,{...x});setShots(copy);}}><Copy size={15}/></button>
                <button aria-label={x.locked?'Unlock shot':'Lock shot'} onClick={()=>patch(i,{locked:!x.locked})}>{x.locked?<Lock size={15}/>:<Unlock size={15}/>}</button>
              </div>
              <small>{x.asset.slice(9)}</small>
              <p>{x.label}</p>
              <fieldset className={s.line} disabled={x.locked}>
                {(['start','end'] as const).map(edge=><label key={edge}>{edge==='start'?'In':'Out'} (s)<input type="number" min={0} max={board.assets[x.asset].duration} step={.01} value={x[edge]} onBlur={()=>snap(i,edge)} onChange={e=>patch(i,{[edge]:+e.target.value})}/></label>)}
                <label>Entrance<select disabled={!i} value={x.transition} onChange={e=>patch(i,{transition:e.target.value})}>{['cut','fade','white','blur'].map(t=><option key={t}>{t}</option>)}</select></label>
                <label className={s.line}><input type="checkbox" checked={x.sound} onChange={e=>patch(i,{sound:e.target.checked})}/>Audio</label>
              </fieldset></div>)}</div>
          </div>
          <div className={s.line}>
            <strong>{duration.toFixed(1)}s · {shots.filter(a=>a.enabled).length} shots</strong>
            <button disabled={!dirty&&!board.history.length} onClick={()=>dirty?update(board):void task(async()=>update(await story<Board>('/'+board.id+'/undo','POST',{version:board.version})))}><Undo2 size={15}/> Undo</button>
            <button disabled={!dirty} onClick={()=>void task(()=>persist())}>Save edits</button>
            {board.result&&!dirty?<button className={s.cta} onClick={()=>sendToEditor(board)}>Use in Auto Edit →</button>:
              <button className={s.cta} disabled={!shots.length||duration<=0} onClick={()=>void task(()=>persist(true))}>Render story →</button>}
          </div>
        </>}
      </fieldset>
      {busy&&<p role="status">{busy}</p>}{error&&<p role="alert">{error}</p>}
    </dialog>
  </>;
}
