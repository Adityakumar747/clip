'use client';

import { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { API_BASE_URL } from '@/lib/constants';
import { setSnapshotSampling } from '@/lib/shortsApi';
import s from '../Publisher/studio.module.css';

function Retention({id}:{id:string}){
  const [report,setReport]=useState<{points:number[][];through:string}>();
  const [status,setStatus]=useState('');
  async function refresh(){
    setStatus('Checking…');
    try{
      const r=await fetch(API_BASE_URL+'/api/analytics/retention/'+id,{method:'POST'});
      const data=await r.json();
      if(!r.ok)throw Error(data.detail);
      setReport(data);setStatus(data.points.length?'':'YouTube has no retention report for this post yet.');
    }catch(e){setStatus(e instanceof Error?e.message:'Report unavailable.');}
  }
  const scale=Math.max(1,...(report?.points||[]).map(x=>x[1]));
  return <div>
    <button disabled={status==='Checking…'} onClick={()=>void refresh()}>Check YouTube retention</button>
    <p role="status">{status}</p>
    {!!report?.points.length&&<figure className="mt-3 max-w-xl">
      <svg viewBox="0 0 400 108" role="img" aria-label="Watch ratio across the video">
        <path d="M2 101H398" stroke="currentColor" opacity={.25}/>
        {report.points.map(([at,value])=><rect key={at} x={at*395} width={3} y={101-100*value/scale} height={100*value/scale} fill="currentColor">
          <title>{Math.round(at*100)}% of video · {(value*100).toFixed(1)}% watch ratio</title>
        </rect>)}
      </svg>
      <figcaption>Start → end · Scale 0–{Math.ceil(scale*100)}% · Through {report.through}. Repeat views can push a segment above 100%.</figcaption>
    </figure>}
  </div>;
}

type Statistics = {
  views: number | null; likes: number | null; comments: number | null; fetched_at: string; state: string;
};
type Summary = {
  library: number;
  sampling: boolean;
  sampling_disabled: boolean;
  counts: Record<string, number>;
  posts: {
    id: string; title: string; platform: string; channel: string; external_url?: string;
    published_at: string; metrics: Statistics | null;
    context: {duration?:number; template?:string;hook?:string;language?:string;niche?:string;ratio?:string};
    sample_count:number;
    history:Statistics[];
    windows:{day:Statistics|null;week:Statistics|null};
  }[];
  feedback: {id:string; hook_text:string; niche:string; language:string; score:number; notes?:string}[];
};

type Post=Summary['posts'][number];
type Group = 'template' | 'language' | 'niche' | 'duration' | 'hook';
type Metric = 'views' | 'likes' | 'comments';

function dimension(post:Post,group:Group){
  const ctx=post.context;
  if(group==='duration'){
    if(!ctx.duration)return 'Unknown length';
    return ctx.duration<15?'Under 15s':ctx.duration<30?'15–29s':ctx.duration<60?'30–59s':'60s and over';
  }
  return ctx[group]?.trim()||'Unlabelled';
}

function SnapshotReview({posts}:{posts:Post[]}){
  const [group,setGroup]=useState<Group>('template');
  const [metric,setMetric]=useState<Metric>('likes');
  const [age,setAge]=useState<'day'|'week'>('day');
  const buckets = new Map<string,{name:string;platform:string;available:number;total:number;sum:number}>();
  let available=0;
  for(const post of posts){
    const name=dimension(post,group);
    const key=post.platform+' · '+name;
    const bucket=buckets.get(key)||{name,platform:post.platform,available:0,total:0,sum:0};
    bucket.total++;
    const value=post.windows[age]?.[metric];
    if(value!=null){
      available++;
      bucket.available++;
      bucket.sum+=value;
    }
    buckets.set(key,bucket);
  }
  return <div className={s.stack}>
    <div className={s.bar}>
      <div className={s.row}>
        <button aria-pressed={age==='day'} onClick={()=>setAge('day')}>24 hours</button>
        <button aria-pressed={age==='week'} onClick={()=>setAge('week')}>7 days</button>
      </div>
      <div className={s.row}>
        <label>Compare by<select value={group} onChange={e=>setGroup(e.target.value as Group)}>
          <option value="template">Caption style</option><option value="hook">Opening line</option>
          <option value="duration">Clip length</option><option value="niche">Topic</option><option value="language">Language</option>
        </select></label>
        <label>Average per post<select value={metric} onChange={e=>setMetric(e.target.value as Metric)}>
          <option value="views">YouTube views</option><option value="likes">Likes</option><option value="comments">Comments</option>
        </select></label>
      </div>
    </div>
    <p>{available} of {posts.length} posts have {metric} recorded {age==='day'?'24–26 hours':'168–174 hours'} after publishing. Each post contributes its first observation in this window. Groups show averages, not a prediction.</p>
    <div className={s.scroller}>{[...buckets.entries()].map(([key,b])=><div className={s.line} key={key}>
      <div className={s.bar}><strong>{b.name}</strong><strong>{b.available?(b.sum/b.available).toLocaleString(undefined,{maximumFractionDigits:1}):'—'} {metric}</strong></div>
      <p>{b.platform} · {b.available} of {b.total} sampled</p>
    </div>)}</div>
  </div>;
}

function SampleHistory({post}:{post:Post}){
  if(!post.sample_count)return null;
  return <details><summary>Snapshot history · {post.sample_count}</summary>
    <p>{post.context.template||'Style unavailable'}{post.context.duration?' · '+post.context.duration.toFixed(1)+'s':''} {post.context.ratio||''}</p>
    {post.context.hook&&<p>“{post.context.hook}”</p>}
    {post.sample_count>12&&<p>Showing the latest 12 readings.</p>}
    <div className={s.scroller}>{[...post.history].reverse().map(sample=><div className={s.line} key={sample.fetched_at}>
      <div className={s.bar}><strong>{new Date(sample.fetched_at).toLocaleString()}</strong>
        {post.windows.day?.fetched_at===sample.fetched_at&&<span className={s.badge}>24 hours</span>}
        {post.windows.week?.fetched_at===sample.fetched_at&&<span className={s.badge}>7 days</span>}
      </div>
      <p>{sample.views?.toLocaleString()??'—'} views · {sample.likes?.toLocaleString()??'—'} likes · {sample.comments?.toLocaleString()??'—'} comments</p>
    </div>)}</div>
  </details>;
}

async function analytics<T>(endpoint: string, data?: object): Promise<T> {
  const response = await fetch(API_BASE_URL + '/api/analytics/' + endpoint, data ? {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data),
  } : {cache:'no-store'});
  if (!response.ok) throw new Error('Analytics unavailable.');
  return response.json();
}

export function FeedbackTracker() {
  const [data,setData] = useState<Summary>();
  const [note,setNote] = useState('');
  const [busy,setBusy] = useState(false);

  useEffect(() => {
    let mounted = true;
    analytics<Summary>('summary').then(value => {if (mounted) setData(value);})
      .catch(() => {if (mounted) setNote('Could not load analytics. Check your studio server.');});
    return () => {mounted=false;};
  }, []);

  async function sync(form?: HTMLFormElement) {
    setBusy(true);
    setNote('');
    try {
      if (form) {
        await analytics('feedback', Object.fromEntries(new FormData(form)));
        form.reset();
        setNote('Hook rating saved.');
      } else if (data?.posts.length) {
        const result = await analytics<{updated:number; unavailable:number}>('sync', {});
        setNote(`Updated ${result.updated} posts.` + (result.unavailable ? ` ${result.unavailable} unavailable. Check account access. Previous statistics are retained.` : ''));
      }
      setData(await analytics<Summary>('summary'));
    } catch {
      setNote('Could not update analytics. Check your connection and try again.');
    } finally {
      setBusy(false);
    }
  }

  async function sampling(enabled:boolean){
    setBusy(true);
    try{
      const result=await setSnapshotSampling(enabled);
      setData(previous=>previous?{...previous,sampling:result.enabled}:previous);
      setNote(result.enabled?'Automatic statistics enabled for connected accounts.':'Automatic statistics paused. Saved readings are retained.');
    }catch(error){setNote(error instanceof Error?error.message:'Unable to save analytics settings.');}
    finally{setBusy(false);}
  }

  const numbers = (key:'views'|'likes'|'comments') => {
    const values = data?.posts.flatMap(post => post.metrics?.[key] == null ? [] : [post.metrics[key]]) || [];
    return values.length ? values.reduce((a,b) => a+b,0).toLocaleString() : '—';
  };
  return <div className={s.studio}>
    <header className={s.bar}>
      <div><h1>Analytics</h1><p>Local activity and the latest statistics from your connected accounts.</p></div>
      <button className={s.primary} onClick={() => void sync()} disabled={busy}><RefreshCw size={16}/>{busy ? 'Updating…' : 'Refresh statistics'}</button>
    </header>
    {note && <div className={s.notice} role="status">{note}</div>}
    {data && <>
      <div className={s.grid}>
        {Object.entries({'Videos in library':data.library, 'Uploads accepted':data.posts.length,
          'YouTube views':numbers('views'), Likes:numbers('likes'), Comments:numbers('comments')}).map(([name,value]) =>
          <div key={name} className={s.panel}><p>{name}</p><strong className={s.stat}>{value}</strong></div>)}
      </div>
      <section className={s.panel}>
        <div className={s.bar}><h2>Compare at the same age</h2>
          <label className={s.row}><input type="checkbox" checked={data.sampling}
            disabled={busy||data.sampling_disabled} onChange={e=>void sampling(e.target.checked)}/>Auto-save at 24h and 7d</label>
        </div>
        <p>When enabled, the running server requests statistics from connected accounts around each milestone, even when uploads are paused. Refresh statistics to save a manual snapshot. Missed readings stay empty.</p>
        {data.posts.length?<SnapshotReview posts={data.posts}/>:<p>Performance by opening line, duration and style will appear here after the first confirmed uploads.</p>}
      </section>
      <section className={s.panel}>
        <div className={s.bar}><h2>Published videos</h2>
          <p>{data.counts.pending || 0} scheduled · {data.counts.uploading || 0} uploading · {(data.counts.failed || 0)+(data.counts.uncertain || 0)} need attention</p></div>
        {!data.posts.length ? <div className={s.item}><strong>No confirmed uploads yet</strong><p>Schedule your first clip in Publish. Once the platform accepts it, refresh statistics here.</p></div>
        : <p>Totals include available figures only. A dash means the platform has not supplied that metric. Instagram views are excluded.</p>}
        {data.posts.map(post => <article key={post.id} className={s.item}>
          <div className={s.bar}><strong>{post.title}</strong>
            {post.external_url?.startsWith('https://') && <a href={post.external_url} target="_blank" rel="noreferrer">View post</a>}</div>
          <p>{post.channel} · {post.platform} · {new Date(post.published_at).toLocaleString()} · {post.metrics?.state || 'Awaiting statistics'}</p>
          {post.metrics && <div className={s.bar}>
            <strong>{post.metrics.views?.toLocaleString() ?? '—'} views · {post.metrics.likes?.toLocaleString() ?? '—'} likes · {post.metrics.comments?.toLocaleString() ?? '—'} comments</strong>
            <p>Checked {new Date(post.metrics.fetched_at).toLocaleString()}</p>
          </div>}
          {post.platform==='youtube'&&!data.sampling_disabled&&<Retention id={post.id}/>}
          <SampleHistory post={post}/>
        </article>)}
      </section>
      <section className={s.columns}>
        <div className={s.panel}><h2>Hook journal</h2><p>Your last 20 personal ratings, kept separate from platform statistics.</p>
          {!data.feedback.length && <strong>No ratings yet</strong>}
          {data.feedback.map(entry => <div key={entry.id} className={s.item}>
            <strong>{entry.score}/10 · {entry.hook_text}</strong><p>{entry.language} · {entry.niche}</p>{entry.notes && <p>{entry.notes}</p>}
          </div>)}
        </div>
        <form className={s.panel} onSubmit={event => {event.preventDefault();void sync(event.currentTarget);}}>
          <h2>Rate a hook</h2>
          <label>Opening line<textarea name="hook_text" required maxLength={600} /></label>
          <label>Topic<input name="niche" required defaultValue="General"/></label>
          <label>Language<select name="language"><option>English</option><option>Hindi</option><option>Hinglish</option></select></label>
          <label>Your score out of 10<input name="score" required type="number" min="1" max="10" defaultValue="8"/></label>
          <label>Notes<textarea name="notes" /></label>
          <button disabled={busy} className={s.primary}>Save rating</button>
        </form>
      </section>
    </>}
  </div>;
}
