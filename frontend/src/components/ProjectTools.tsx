'use client';
import DubEditor from './DubEditor';
import { useEffect,useState } from 'react';
import { API_BASE_URL, JobStatusResponse } from '@/lib/constants';

type FileOutput={name:string;url:string;created:number};
type Share={id:string;role?:string;name?:string;username?:string;required?:number;expires:number;active:boolean;notes:{author:string;note:string;seconds:number;decision:string}[];events:{actor:string;action:string;created:number}[]};
type Tools={transcript:string;files:FileOutput[];links:Share[];accounts:string[]};
type Result={url?:string;code?:string;text?:string;headline?:string};
const reviewURL=process.env.NEXT_PUBLIC_REVIEW_URL||API_BASE_URL;
async function request<T>(path:string,options?:RequestInit):Promise<T>{
  const response=await fetch(API_BASE_URL+path,{cache:'no-store',...options});
  const result=await response.json();
  if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'Check the input and try again.');
  return result;
}
export default function ProjectTools({data}:{data:JobStatusResponse}){
  const [index,setIndex]=useState(0);
  const clip=data.clips[index] || data.clips[0];
  const [open,setOpen]=useState(false);
  if(!clip)return null;
  const id=clip.clip_index??index+1;
  return <div className="cs"><div className="cs-card cs-tools">
    <div className="cs-row">
      <button aria-expanded={open} onClick={()=>setOpen(!open)}>{open?'−':'+'} Thumbnail, dubbing & team review</button>
      <span className="cs-small">Export history · Saved on this device</span>
    </div>
    {open && <>
      <select aria-label="Clip to work on" value={index} onChange={e=>setIndex(Number(e.target.value))}>
        {data.clips.map((c,i)=><option key={i} value={i}>Clip {c.clip_index||i+1} · {c.title}</option>)}
      </select>
      <Toolbox key={[data.job_id,id,clip.updated_at].join(':')} path={'/api/projects/'+data.job_id+'/'+id} title={clip.title} localOnly={!!data.local_only}/>
    </>}
  </div></div>;
}

function Toolbox({path,title,localOnly}:{path:string;title:string;localOnly:boolean}){
  const [tools,setTools]=useState<Tools>();
  const [error,setError]=useState('');
  const [busy,setBusy]=useState('');
  const [link,setLink]=useState('');
  const [copied,setCopied]=useState(false);
  const [role,setRole]=useState('commenter');
  const [reviewer,setReviewer]=useState('');
  const [account,setAccount]=useState('');
  const [code,setCode]=useState('');
  const [layout,setLayout]=useState('underline');
  const [aspect,setAspect]=useState('9:16');
  const [accent,setAccent]=useState('#ffd34d');
  const [headline,setHeadline]=useState(title?.slice(0,65)||'');
  const [output,setOutput]=useState('');
  useEffect(()=>{
    const abort=new AbortController();
    request<Tools>(path+'/tools',{signal:abort.signal}).then(t=>{
      setTools(t);
    }).catch(e=>{if(!abort.signal.aborted)setError(e.message);});
    return ()=>abort.abort();
  },[path]);
  async function run(action:string,body?:object) {
    if(busy)return;
    setError('');setBusy(action);setOutput('');
    try {
      if(action!=='refresh'){
        const r=await request<Result>(path+'/'+action,{
          method:action==='approval'||action.startsWith('share/')?'DELETE':'POST',
          headers:{'Content-Type':'application/json'},body:JSON.stringify(body)
        });
        if(action==='share' && r.url){setLink(reviewURL+r.url);setCode(r.code||'');setCopied(false);}
        else if(action.startsWith('share/')||action==='approval'){setLink('');setCode('');}
        else if(r.url)setOutput(API_BASE_URL+r.url);
        if(r.headline)setHeadline(r.headline);

      }
      setTools(await request<Tools>(path+'/tools'));
    }catch(e){setError(e instanceof Error?e.message:'Request failed.');}
    finally{setBusy('');}
  }
  return <>
    <fieldset disabled={!!busy || !tools} className="grid md:grid-cols-2 gap-6 min-w-0">
      <section className="cs-tools min-w-0"><h3>Thumbnail</h3>
        <label>Headline<input maxLength={65} value={headline} onChange={e=>setHeadline(e.target.value)}/></label>
        <div className="cs-flex">
          <label>Design<select value={layout} onChange={e=>setLayout(e.target.value)}>
            <option value="underline">Lower third</option><option value="poster">Poster frame</option><option value="banner">Color banner</option>
          </select></label>
          <label>Format<select value={aspect} onChange={e=>setAspect(e.target.value)}>
            <option value="9:16">Story · 9:16</option><option value="4:5">Feed · 4:5</option>
          </select></label>
        </div>
        <label>Accent color<input type="color" value={accent} onChange={e=>setAccent(e.target.value)}/></label>
        <div className="cs-flex">
          <button onClick={()=>run('cover',{headline,accent,layout,aspect})}>Create cover</button>
          <button disabled={localOnly} title={localOnly?'Unavailable in Local only mode':''} onClick={()=>run('cover',{ai_title:true,accent,layout,aspect})}>Use AI headline</button>
        </div>
        <p className="cs-small">Selects a sharp frame automatically. AI headlines and translation use a configured Groq or Gemini account.</p>
      </section>
      <DubEditor path={path} transcript={tools?.transcript||''} localOnly={localOnly} onSaved={()=>void run('refresh')}/>
    </fieldset>
    <div aria-live="polite">{busy && 'Working…'}{error&&<p className="cs-error">{error}</p>}</div>
    {output && <div className="cs-tools items-center">
      {output.endsWith('.jpg')?<picture><img className="max-h-96 rounded-xl" src={output} alt="Generated thumbnail"/></picture>:<video src={output} controls playsInline/>}
      <a href={output} download>Download {output.endsWith('.jpg')?'thumbnail':'dubbed video'}</a>
    </div>}
    <section className="cs-tools">
      {tools?.transcript&&<>
        <h3>Caption files</h3>
        <p className="cs-small">Key points keeps selected sentence groups with original timing. A single group stays intact.</p>
        <div className="cs-flex">{['full','key'].map(m=>['srt','vtt'].map(ext=>
          <a key={m+ext} href={API_BASE_URL+path+'/captions/'+m+'.'+ext} download>{m==='key'?'Key points':'Full'} · {ext.toUpperCase()}</a>))}</div>
      </>}
      <h3>Team review</h3>
      <div className="cs-flex">
        <label>Permission<select value={role} onChange={e=>setRole(e.target.value)}>
          <option value="viewer">View only</option><option value="commenter">Comment</option><option value="approver">Approve for publishing</option>
        </select></label>
        <label>Access<select value={account} onChange={e=>setAccount(e.target.value)}>
          <option value="">Guest link{role==='approver'?' + code':''}</option>
          {tools?.accounts.map(name=><option key={name} value={name}>Sign in · {name}</option>)}
        </select></label>
        {!account&&<label>Reviewer{role!=='approver'?' (optional)':''}<input value={reviewer} maxLength={50} onChange={e=>setReviewer(e.target.value)} placeholder="Name"/></label>}
      </div>
      {!tools?.accounts.length&&<p className="cs-small">To require sign-in, create a reviewer from the backend folder with <code>python review_accounts.py set username</code>, then refresh.</p>}
      {role==='approver'&&<p className="cs-small">Publishing this clip will require this reviewer’s approval. A new approver replaces the previous assignment. Re-rendering requires fresh approval.</p>}
      <div className="cs-flex">
        <button disabled={!!busy||(role==='approver'&&!account&&!reviewer.trim())} onClick={()=>run('share',{role,name:reviewer.trim(),username:account})}>Create 7-day review link</button>
        <button disabled={!!busy} onClick={()=>run('refresh')}>Refresh comments</button>
      </div>
      <p className="cs-small">Guest links let anyone with the link watch this version. Account links require the assigned reviewer to sign in. Localhost links work on this computer only. Copy the link now to keep it.</p>
      {code&&<label>Approval code · Send separately and keep a copy<input readOnly value={code} onClick={e=>e.currentTarget.select()}/></label>}
      {tools?.links.some(s=>s.required)&&<div className="cs-flex"><strong>Approval required</strong>
        <button disabled={!!busy} onClick={()=>{if(confirm('Allow publishing without this reviewer’s approval?'))void run('approval');}}>Remove requirement</button>
      </div>}
      {link&&<div className="cs-flex"><input className="flex-1" aria-label="Review link" readOnly value={link} onClick={e=>e.currentTarget.select()}/>
        <button onClick={async()=>{try{await navigator.clipboard.writeText(link);setCopied(true);}catch{setError('Select the link and copy it manually.');}}}>{copied?'Copied':'Copy'}</button>
        <a target="_blank" rel="noreferrer" href={link}>Open review</a></div>}
      {tools?.links.map(s=><div key={s.id}>
        <div className="cs-flex"><strong>{s.name||s.id.slice(0,6)} · {s.role||"Guest"}{s.required?" · Assigned":""}</strong>{s.active?<><span>Expires {new Date(s.expires*1000).toLocaleString()}</span><button disabled={!!busy} onClick={()=>run('share/'+s.id)}>Revoke</button></>:<span>Closed</span>}</div>
        {s.notes.map((n,i)=><p className="my-2 break-words" key={i}>{n.seconds.toFixed(1)}s · {n.author} · <strong>{n.decision}</strong> {n.note}</p>)}
        <details className="cs-small"><summary className="cursor-pointer">Review log · {s.username?'Account required':'Guest access'}</summary>
          {s.events.map((e,i)=><p key={i}>{new Date(e.created*1000).toLocaleString()} · {e.actor} · {e.action}</p>)}
          {!s.events.length&&<p>No events recorded for this older link.</p>}
        </details>
      </div>)}
    </section>
    <section className="cs-tools"><h3>Previous exports</h3>
      {tools?.files.length===0&&<p className="cs-small">Re-render a clip to keep its previous version here.</p>}
      {tools?.files.map(f=><a key={f.url} download href={API_BASE_URL+f.url}>{new Date(f.created).toLocaleString()} · {f.name.includes('cover')?'Thumbnail':f.name.includes('_hi.')?'Hindi dub':f.name.includes('_en.')?'English dub':f.name.endsWith('.srt')?'Captions':'Previous video'}</a>)}
    </section>
  </>;
}
