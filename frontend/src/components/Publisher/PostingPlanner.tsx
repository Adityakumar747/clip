'use client';

import { useEffect, useState } from 'react';
import { CalendarDays, Check, ChevronDown, ChevronUp, Clock3 } from 'lucide-react';
import {
  ChannelItem, ChannelRules, PostingPlan, QueueItem, RenderedVideo,
  planPosts, readRules, saveRules, scheduleBulkUpload,
} from '@/lib/shortsApi';
import s from './studio.module.css';

type Action = (fn:()=>Promise<string>)=>Promise<void>;
type Props = {
  account:ChannelItem;
  chosen:RenderedVideo[];
  queue:QueueItem[];
  busy:boolean;
  active:boolean;
  onSuccess:()=>void;
  onMove:(index:number,step:number)=>void;
  perform:Action;
  copy:Record<string,string>;
  edit:(id:string,value:string)=>void;
};

const days=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
const times: Record<string, string> = {
  custom: 'Choose date and interval', immediate: 'As soon as enabled', daily_9am: 'Daily at 9 AM',
  daily_12pm: 'Daily at noon', daily_3pm: 'Daily at 3 PM', daily_6pm: 'Daily at 6 PM',
  daily_8pm: 'Daily at 8 PM', daily_10pm: 'Daily at 10 PM', daily_2x: 'Daily at noon and 8 PM',
  daily_3x: 'Daily at 9 AM, 3 PM and 9 PM',
};

function suggestion(v:RenderedVideo,instagram:boolean){
  let tags:string[]=[];
  try {
    const raw=JSON.parse(v.tags_json||'[]');
    if(Array.isArray(raw)) tags=raw.filter(t=>typeof t==='string').slice(0,5);
  } catch { /* Old library entries may not carry tags. */ }
  const text=[...new Set([v.hook_text?.trim(),instagram || !v.hook_text ? v.title : ''].filter(Boolean))].join('\n');
  const keywords=tags.map(t=>t.trim().replace(/^#+/,'').replace(/\s+/g,'')).filter(Boolean).map(t=>'#'+t);
  return [text,keywords.join(' ')].filter(Boolean).join('\n\n').slice(0,2000);
}

function when(date:string,zone:string){
  return new Date(date).toLocaleString(undefined,{weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZone:zone});
}

function future(date: Date) {
  return Number.isFinite(date.getTime()) && date.getTime() > Date.now();
}

function slotsChanged(a:ChannelRules|null,b:ChannelRules){
  return !a || a.weekdays.join()!==b.weekdays.join() || a.hours.join()!==b.hours.join() ||
    a.min_gap!==b.min_gap || a.daily_cap!==b.daily_cap || b.timezone!==a.timezone || b.visibility!==a.visibility;
}

function pick(values:number[],n:number){
  return values.includes(n)?values.filter(v=>v!==n):[...values,n].sort((a,b)=>a-b);
}

function WeeklyForm({value,onChange,instagram}:{value:ChannelRules;onChange:(rules:ChannelRules)=>void;instagram:boolean}){
  const set=(data:Partial<ChannelRules>)=>onChange({...value,...data});
  return <div className={s.stack}>
    <div className={s.stack}><strong>Posting days</strong>
      <div className={s.days}>{days.map((day,n)=><button type="button" key={day} aria-pressed={value.weekdays.includes(n)}
        onClick={()=>set({weekdays:pick(value.weekdays,n)})}>{day}</button>)}</div>
    </div>
    <div className={s.stack}><strong>Available hours</strong>
      <div className={s.hours}>{Array.from({length:24},(_,n)=><button type="button" key={n}
        aria-pressed={value.hours.includes(n)} aria-label={'Post at '+n+':00'} onClick={()=>set({hours:pick(value.hours,n)})}>
        {String(n).padStart(2,'0')}</button>)}</div>
      <p>24-hour clock. The scheduler leaves all other hours quiet.</p>
    </div>
    <label>Channel time zone<input value={value.timezone} list="channel-timezones" autoComplete="off"
      onChange={e=>set({timezone:e.target.value})}/></label>
    <datalist id="channel-timezones">{[...new Set([Intl.DateTimeFormat().resolvedOptions().timeZone,'Asia/Kolkata','UTC','Europe/London','Asia/Dubai','Asia/Singapore','America/New_York','America/Los_Angeles','Australia/Sydney'])].map(zone=><option key={zone} value={zone}/>)}</datalist>
    <div className={s.fields}>
      <label>Max per day<input type="number" min="1" max="24" value={value.daily_cap||''}
        onChange={e=>set({daily_cap:Number(e.target.value)})}/></label>
      <label>Gap in minutes<input type="number" min="1" max="1440" value={value.min_gap||''}
        onChange={e=>set({min_gap:Number(e.target.value)})}/></label>
    </div>
    {!instagram&&<label>Default visibility<select value={value.visibility} onChange={e=>set({visibility:e.target.value as ChannelRules['visibility']})}>
      <option value="unlisted">Unlisted</option><option value="private">Private</option><option value="public">Public</option>
    </select></label>}
  </div>;
}

export function PostingPlanner({account,chosen,queue,active,busy,onSuccess,onMove,copy,edit,perform}:Props){
  const zone=Intl.DateTimeFormat().resolvedOptions().timeZone;
  const instagram=account.platform==='instagram';
  const [saved,setSaved]=useState<ChannelRules|null>();
  const [rules,setRules]=useState<ChannelRules>({weekdays:[0,1,2,3,4,5,6],hours:[12,20],daily_cap:2,min_gap:90,
    timezone:zone,visibility:instagram?'public':'unlisted'});
  const [editing,setEditing]=useState(false);
  const [visibility,setVisibility]=useState<QueueItem['privacy']>(instagram?'public':'unlisted');
  const [slot,setSlot]=useState('daily_8pm');
  const [start,setStart]=useState('');
  const [hours,setHours]=useState('24');
  const [error,setError]=useState('');
  const [attempt,setAttempt]=useState(0);
  const [review,setReview]=useState<{key:string;plan?:PostingPlan}>();
  const affected=queue.filter(q=>q.channel_id===account.id&&q.approved&&q.status==='pending').length;
  const key=JSON.stringify([saved,chosen.map(v=>[v.id,v.title,v.duration,copy[v.id]]),visibility,slot,start,hours]);
  const valid=review?.key===key;
  const date=start && (saved || slot!=='immediate')?new Date(start):undefined;
  const dirty=slotsChanged(saved||null,rules);
  const validRules=rules.hours.length>0 && rules.weekdays.length>0 && rules.timezone.trim() &&
    Number.isInteger(rules.daily_cap) && rules.daily_cap>=1 && rules.daily_cap<=24 &&
    Number.isInteger(rules.min_gap) && rules.min_gap>=1 && rules.min_gap<=1440;

  useEffect(()=>{
    let live=true;
    readRules(account.id).then(data=>{
      if(!live)return;
      setSaved(data);
      if(data){setRules(data);setVisibility(instagram?'public':data.visibility);}
    }).catch(()=>{if(live)setError('Could not load this channel’s rules.');});
    return ()=>{live=false;};
  },[account.id,attempt,instagram]);

  function run(action:()=>Promise<string>){
    setError('');
    void perform(async()=>{
      try{return await action();}
      catch(e){setError(e instanceof Error?e.message:'The schedule changed. Refresh and retry.');throw e;}
    });
  }

  function persist(next:ChannelRules|null){
    if(affected && !window.confirm('Changing rules will return '+affected+' pending posts on '+account.name+' to drafts. Review each one again before scheduling. Continue?'))return;
    run(async()=>{
      const stored=await saveRules(account.id,next);
      setSaved(stored);setEditing(false);setReview(undefined);
      if(stored){setRules(stored);setVisibility(instagram?'public':stored.visibility);}
      return stored?'Weekly rules saved. Each new schedule still needs approval.':'Weekly rules removed.';
    });
  }

  function preview(){
    if(!saved && slot==='custom' && !date){setError('Choose the first upload time.');return;}
    if(date && !future(date)){setError('Choose a future time.');return;}
    if(!saved && slot==='custom' && chosen.length>1 && !(Number(hours)>=1/60&&Number(hours)<=8760)){
      setError('Choose a gap from one minute to one year.');return;
    }
    setError('');
    if(!saved){setReview({key});return;}
    run(async()=>{
      const plan=await planPosts(account.id,{count:chosen.length,start:date?.toISOString()});
      setReview({key,plan});
      return 'Review the assigned times and captions below before approving.';
    });
  }

  function schedule(){
    if(!valid||!review||!chosen.length||busy)return;
    const postCopy=Object.fromEntries(chosen.map(v=>[v.id,copy[v.id]?.trim()||'']));
    run(async()=>{
      const ids=await scheduleBulkUpload(chosen.map(v=>v.id),account.platform,account.id,visibility,
        saved?'daily_8pm':slot,saved?undefined:date?.toISOString(),
        !saved&&slot==='custom'?(chosen.length>1?Number(hours):24):undefined,true,review.plan,postCopy);
      onSuccess();setReview(undefined);setStart('');
      return ids.length+' added to the queue. '+(active?'Automatic uploads are on.':'Enable uploads when you are ready.');
    });
  }

  if(saved===undefined)return error?<div role="alert">{error} <button onClick={()=>{setError('');setAttempt(a=>a+1);}}>Retry</button></div>:<p>Checking channel rules…</p>;

  return <div className={s.stack}>
    {error&&<p role="alert" className={s.notice}>{error}</p>}
    <section className={s.item}>
      <div className={s.bar}><span className={s.row}><CalendarDays size={17}/><strong>{saved?'Weekly rules':'Flexible schedule'}</strong></span>
        <button disabled={busy} aria-expanded={editing} onClick={()=>{if(saved)setRules(saved);setEditing(!editing);setReview(undefined);}}>
          {editing?'Cancel':saved?'Edit rules':'Set weekly rules'}</button>
      </div>
      {editing?<><WeeklyForm value={rules} onChange={setRules} instagram={instagram}/>
        <p>Applies across projects on {account.name}. Changing rules returns pending approvals to drafts.</p>
        <div className={s.row}>
          <button className={s.primary} disabled={busy||!validRules||!dirty} onClick={()=>persist(rules)}>Save weekly rules</button>
          {saved&&<button disabled={busy} onClick={()=>persist(null)}>Remove rules</button>}
        </div></>:saved?<p>{saved.weekdays.map(i=>days[i]).join(', ')} · {saved.hours.map(h=>String(h).padStart(2,'0')+':00').join(', ')} · {saved.timezone}<br/>
        Up to {saved.daily_cap} per day · {saved.min_gap} min apart</p>:<p>Set a time for this batch or save recurring slots for this channel.</p>}
    </section>
    {!editing&&<>
      {instagram?<p>Reels are public. Choose MP4 or MOV files.</p>:<label>Visibility<select value={visibility} onChange={e=>setVisibility(e.target.value as QueueItem['privacy'])}>
        <option value="unlisted">Unlisted</option><option value="private">Private</option><option value="public">Public</option>
      </select></label>}
      {!saved&&<label>Posting schedule<select value={slot} onChange={e=>setSlot(e.target.value)}>
        {Object.entries(times).map(([k,title])=><option value={k} key={k}>{title}</option>)}
      </select></label>}
      {(saved||slot!=='immediate')&&<label>{!saved&&slot==='custom'?'First upload':'Start on or after (optional)'} · {zone}
        <input type="datetime-local" value={start} onChange={e=>setStart(e.target.value)}/></label>}
      {!saved&&slot==='custom'&&chosen.length>1&&<label>Hours between posts<input type="number" min="0.017" step="any" value={hours} onChange={e=>setHours(e.target.value)}/></label>}
      {chosen.length>0&&<details><summary>Order and {instagram?'Reel captions':'YouTube descriptions'} · {chosen.length}</summary>
        <div className={s.scroller}>{chosen.map((v,i)=><div className={s.item} key={v.id}>
          <strong>{i+1}. {v.title}</strong>
          <div className={s.row}><button disabled={busy||i===0} aria-label={'Move '+v.title+' earlier'} onClick={()=>onMove(i,-1)}><ChevronUp size={16}/></button>
          <button disabled={busy||i===chosen.length-1} aria-label={'Move '+v.title+' later'} onClick={()=>onMove(i,1)}><ChevronDown size={16}/></button>
          <button disabled={busy||!!copy[v.id]} onClick={()=>edit(v.id,suggestion(v,instagram))}>Use hook & tags</button></div>
          <label>{instagram?'Caption':'Description'}<textarea rows={3} maxLength={2000} value={copy[v.id]||''}
            placeholder={instagram?'Leave empty to post the title':'Optional description'} onChange={e=>edit(v.id,e.target.value)}/></label>
        </div>)}</div></details>}
      {valid&&review?<div className={s.item}>
        <strong>{account.name} · {account.platform} · {visibility}</strong>
        <p>{review.plan?'Weekly schedule · '+review.plan.timezone:times[slot]+(date?' from '+date.toLocaleString():'')+(slot==='custom'&&chosen.length>1?' every '+hours+' hours':'')+' · '+zone}</p>
        <div className={s.scroller}>{chosen.map((v,i)=><div className={s.line} key={v.id}>
          {review.plan&&<span className={s.row}><Clock3 size={15}/>{when(review.plan.dates[i],review.plan.timezone)}</span>}
          <strong>{i+1}. {v.title}</strong><p className={s.postText}>{copy[v.id]?.trim()||(instagram?v.title:'No description')}</p>
        </div>)}</div>
        <p>{active?'Automatic uploads are on. Posts can go live at the selected times.':'Automatic uploads are paused. Enable them before the scheduled time.'}</p>
        <button className={s.primary} disabled={busy} onClick={schedule}><Check size={16}/>Approve {chosen.length} {chosen.length===1?'post':'posts'}</button>
        <button disabled={busy} onClick={()=>setReview(undefined)}>Back to schedule</button>
      </div>:<button className={s.primary} disabled={busy||!chosen.length} onClick={preview}><CalendarDays size={16}/>Review and schedule</button>}
    </>}
  </div>;
}

export function Recovery({missed,busy,perform}:{missed:QueueItem[];busy:boolean;perform:Action}){
  const [checked,setChecked]=useState<string[]>([]);
  const [review,setReview]=useState<{key:string;plan:PostingPlan}>();
  const entries=missed.filter(q=>checked.includes(q.id));
  const ids=entries.map(q=>q.id);
  const key=ids.join('.');
  const account=missed[0];
  const channel=account.channel_id;
  if(!channel)return null;
  function spread(confirm?:string[]){
    if(!channel||!entries.length)return;
    void perform(async()=>{
      const plan=await planPosts(channel,{count:entries.length,missed:ids,confirm});
      if(!confirm){setReview({plan,key});return 'Check the new posting times before approving.';}
      setReview(undefined);setChecked([]);
      return 'Missed posts rescheduled.';
    });
  }
  return <section className={s.notice}>
    <strong>{account.channel_name} · {missed.length} missed</strong>
    <p>These posts are on hold. Select up to 100 to spread them across open slots. You can also upload now or remove individual posts in the queue.</p>
    <div className={s.scroller}>{missed.map(q=><label className={s.row} key={q.id}><input type="checkbox" checked={checked.includes(q.id)} disabled={busy||(!checked.includes(q.id)&&entries.length>=100)}
      onChange={e=>setChecked(e.target.checked?[...ids,q.id]:ids.filter(id=>id!==q.id))}/>{q.video_title} · {q.privacy}</label>)}</div>
    {review?.key===key?<><p>{review.plan.one_time?'One-time recovery at noon and 8 PM · ':'Weekly rules · '}{review.plan.timezone}</p>
      <div className={s.scroller}>{entries.map((q,i)=><div className={s.line} key={q.id}>
        <strong>{when(review.plan.dates[i],review.plan.timezone)}</strong><p>{q.video_title} · {q.privacy}</p>
      </div>)}</div>
      <div className={s.row}><button disabled={busy} className={s.primary} onClick={()=>spread(review.plan.dates)}>Approve new times</button>
      <button disabled={busy} onClick={()=>setReview(undefined)}>Cancel</button></div>
    </>:<div className={s.row}><button disabled={busy||!entries.length} onClick={()=>spread()}>Preview new times</button>
      <button disabled={busy} onClick={()=>setChecked(entries.length?[]:missed.slice(0,100).map(q=>q.id))}>{entries.length?'Clear selection':'Select up to 100'}</button></div>}
  </section>;
}
