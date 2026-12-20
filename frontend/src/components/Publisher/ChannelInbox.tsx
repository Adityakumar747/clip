'use client';
import {useEffect,useState} from 'react';
import { API_BASE_URL } from '@/lib/constants';
import { submitClippingJob } from '@/lib/api';
import s from './studio.module.css';

type Inbox={
  disabled:boolean;
  channels:Array<{id:string;name:string;checked:number;error?:string}>;
  entries:Array<{channel:string;video:string;title:string;posted:string}>;
};

async function load(path='',method='GET',channel?:string):Promise<Inbox>{
  const r=await fetch(API_BASE_URL+'/api/publisher/watch'+path,{method,cache:'no-store',
    headers:{'Content-Type':'application/json'},body:channel?JSON.stringify({channel}):undefined});
  const value=await r.json();
  if(!r.ok)throw Error(typeof value.detail==='string'?value.detail:'Could not open this feed.');
  return value;
}

export function ChannelInbox(){
  const [data,setData]=useState<Inbox>();
  const [channel,setChannel]=useState('');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  useEffect(()=>{
    let ignore=false;
    load().then(d=>{if(!ignore)setData(d);}).catch(()=>{if(!ignore)setError('Channel monitoring unavailable.');});
    return ()=>{ignore=true;};
  },[]);
  async function run(action:()=>Promise<Inbox>){
    setError('');setBusy(true);
    try{setData(await action());}
    catch(e){setError(e instanceof Error?e.message:'Request failed.');}
    finally{setBusy(false);}
  }
  if(data?.disabled)return null;
  return <details className={s.panel}>
    <summary className="cursor-pointer">YouTube inbox · {data?.entries.length??0} videos to review</summary>
    <p>Follow public channels you manage. The server checks YouTube for new titles every 30 minutes while online. Importing a video requires a separate click.</p>
    <div className={s.row}>
      <input aria-label="YouTube channel ID" placeholder="Channel ID starting with UC" value={channel} onChange={e=>setChannel(e.target.value.trim())}/>
      <button disabled={busy||!/^UC[a-zA-Z0-9_-]{22}$/.test(channel)} onClick={()=>void run(async()=>{
        const next=await load('','POST',channel);setChannel('');return next;
      })}>Follow channel</button>
      <button disabled={busy} onClick={()=>void run(()=>load())}>Reload inbox</button>
    </div>
    {error&&<p role="alert">{error}</p>}
    {data?.channels.map(c=><div key={c.id} className={s.row}>
      <strong>{c.name}</strong><p>{c.error||'Last checked'} · {new Date(c.checked*1000).toLocaleString()}</p>
      <button disabled={busy} onClick={()=>void run(()=>load('/'+c.id,'DELETE'))}>Stop following</button>
    </div>)}
    {!!data?.entries.length&&<p>Find clips imports the selected video for analysis using your configured providers. Every result stops for review.</p>}
    <div className="max-h-96 overflow-auto">{data?.entries.map(v=><div key={v.video} className={s.row}>
      <span className="flex-1 break-words">{v.title}</span>
      <button disabled={busy} onClick={()=>void run(async()=>{
        const id=await submitClippingJob({url:'https://www.youtube.com/watch?v='+v.video,project_name:v.title,
          clip_count:3,min_len:15,max_len:60,subtitle_style:'clean_creator',color_filter:'none',
          auto_reframe:true,language:'auto',ai_provider:'auto',smart_edit:true,story_edit:true,review_before_render:true});
        window.location.assign('/?project='+encodeURIComponent(id));
        return data;
      })}>Find clips</button>
      <button disabled={busy} onClick={()=>void run(()=>load('/'+v.channel+'/'+v.video+'/hide','POST'))}>Dismiss</button>
    </div>)}</div>
  </details>;
}
