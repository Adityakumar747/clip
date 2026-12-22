'use client';

import {useEffect, useState} from 'react';
import {ArrowUpRight, Bot, Cable, Check, ChevronRight, Copy, Eye, KeyRound, LockKeyhole, PlugZap, ShieldCheck, SlidersHorizontal} from 'lucide-react';
import {API_BASE_URL} from '@/lib/constants';
import './connections.css';

type Provider={id:string;name:string;model:string;models:string[];configured:boolean;source:'saved'|'environment'|'none';verified:boolean};
type Client={id:string;name:string;steps:string;read:string;edit:string};
type Dashboard={providers:Provider[];assistants:Client[];tools:string[]};
type Result={ok:boolean;message:string;tools?:string[]};
const base=API_BASE_URL+'/api/connections';
async function request<T>(path='',method='GET',body?:object,signal?:AbortSignal):Promise<T>{
  const response=await fetch(base+path,{method,cache:'no-store',redirect:'error',signal,
    headers:method==='GET'?{}:{'Content-Type':'application/json','X-ClipStudio':'connections'},
    body:body?JSON.stringify(body):undefined});
  const data=response.status===204?{}:await response.json();
  if(!response.ok||data?.ok===false){
    throw new Error(typeof data?.detail==='string'?data.detail:'Connection failed. Check your settings and try again.');
  }
  return data;
}
function message(e:unknown,key=''){
  const text=e instanceof Error?e.message:'Could not reach ClipStudio.';
  return key&&text.includes(key)?'Request failed. Check your API key and model.':text;
}

export default function Connections(){
  const [data,setData]=useState<Dashboard>();
  const [error,setError]=useState('');
  const [attempt,setAttempt]=useState(0);
  const [tools,setTools]=useState(false);
  const [index,setIndex]=useState(0);
  const [busy,setBusy]=useState(false);
  useEffect(()=>{
    const controller=new AbortController();
    request<Dashboard>('','GET',undefined,controller.signal)
      .then(d=>{if(!controller.signal.aborted)setData(d)})
      .catch(e=>{if(!controller.signal.aborted)setError(message(e))});
    return ()=>controller.abort();
  },[attempt]);
  const entries=(tools?data?.assistants:data?.providers)??[];
  const current=entries[index]??entries[0];
  return <section className="links8">
    <div className="l8-title"><span><Cable size={28}/></span><div><h1>AI Connections</h1>
      <p>Choose how ClipStudio reads your footage and which assistants can use its tools.</p></div></div>
    {error?<div role="alert">{error} <button onClick={()=>{setError('');setAttempt(n=>n+1)}}>Retry</button></div>
      :!data?<p role="status">Loading workspace settings…</p>:<>
      <div className="l8-switch">
        <button disabled={busy} aria-pressed={!tools} onClick={()=>{setTools(false);setIndex(0)}}><Eye size={17}/>Vision models</button>
        <button disabled={busy} aria-pressed={tools} onClick={()=>{setTools(true);setIndex(0)}}><Bot size={17}/>Editing assistants</button>
      </div>
      <div className="l8-grid">
        <aside>
          <h2>{tools?'Select your app':'Select a provider'}</h2>
          {entries.map((item,i)=><button key={item.id} disabled={busy} aria-pressed={item===current} onClick={()=>setIndex(i)}>
            <span className="l8-mark" data-tone={i%4}>{item.name.slice(0,1)}</span>
            <span>{item.name}<small>{'configured' in item?
              item.verified?'Verified':item.configured?'Configured':'Add API key':'MCP setup'}</small></span>
            <ChevronRight size={16}/>
          </button>)}
          <p>{tools?'The assistant uses its own account. No model key is required here.':
            'These keys only power vision analysis in Creative Director. Speech and clip selection have separate settings.'}</p>
        </aside>
        {current&&('configured' in current?
          <ProviderPanel key={current.id} item={current} busy={busy} setBusy={setBusy}
            refresh={async()=>{const d=await request<Dashboard>();setData(d);return d}}/>:
          <AssistantPanel key={current.id} item={current} tools={data.tools} busy={busy} setBusy={setBusy}/>)}
      </div>
    </>}
  </section>;
}

interface State {busy:boolean; setBusy:(busy:boolean)=>void}
function ProviderPanel({item,busy,setBusy,refresh}:State&{item:Provider;refresh:()=>Promise<Dashboard>}){
  const [key,setKey]=useState('');
  const [model,setModel]=useState(item.model);
  const [custom,setCustom]=useState(!item.models.includes(item.model));
  const [result,setResult]=useState<Result>();
  const [confirm,setConfirm]=useState(false);
  const [action,setAction]=useState('');
  const valid=!!model.trim()&&(!!key.trim()||item.configured);
  async function run(task:'test'|'save'|'reset'){
    setBusy(true);setAction(task);setResult(undefined);setConfirm(false);
    try{
      const body={model:model.trim(),...(key.trim()?{api_key:key.trim()}:{})};
      if(task==='test'){
        const report=await request<Result>('/'+item.id+'/test','POST',body);
        setResult({ok:true,message:report.message+(key||model!==item.model?' Save to use this configuration.':'')});
        if(!key&&model===item.model)await refresh();
      }else{
        await request('/'+item.id,task==='save'?'PUT':'DELETE',task==='save'?body:undefined);
        setKey('');
        const fresh=await refresh();
        const next=fresh.providers.find(p=>p.id===item.id);
        if(next){setModel(next.model);setCustom(!next.models.includes(next.model))}
        setResult({ok:true,message:task==='save'?'Saved. Choose '+item.name+' in Create under AI Creative Director.':
          'Workspace override removed. Any server defaults apply again.'});
      }
    }catch(e){setResult({ok:false,message:message(e,key.trim())})}
    finally{setBusy(false);setAction('')}
  }
  const clear=()=>{setResult(undefined);setConfirm(false)};
  return <article>
    <div className="l8-row"><h2>{item.name}</h2><span className="l8-badge"><KeyRound size={14}/>
      {item.source==='environment'?'Server default':item.source==='saved'?'Workspace setting':'Setup required'}</span></div>
    <p>Saved settings apply to everyone using this local workspace. Cloud vision stays off until you choose a provider for a job.</p>
    <fieldset disabled={busy}>
      <label>API key
        <input type="password" autoComplete="new-password" spellCheck={false} value={key}
          placeholder={item.configured?'Leave blank to keep the current key':'Paste your API key'}
          onChange={e=>{clear();setKey(e.target.value)}}/>
      </label>
      <label>Vision model
        <select value={custom?'custom':model} onChange={e=>{clear();const value=e.target.value;setCustom(value==='custom');setModel(value==='custom'?'':value)}}>
          {item.models.map(m=><option key={m}>{m}</option>)}<option value="custom">Custom model ID</option>
        </select>
      </label>
      {custom&&<label>Model ID<input spellCheck={false} value={model} placeholder="Enter an image-capable model ID" onChange={e=>{clear();setModel(e.target.value)}}/></label>}
      <div className="l8-row">
        <button disabled={!valid} onClick={()=>run('test')}><PlugZap size={16}/>{action==='test'?'Testing…':'Test connection'}</button>
        <button className="l8-main" disabled={!valid} onClick={()=>run('save')}><Check size={16}/>{action==='save'?'Saving…':'Save settings'}</button>
      </div>
    </fieldset>
    <p>The test sends a small generated image. Your provider may charge for this request.</p>
    {result&&<Notice result={result}/>}
    <footer><LockKeyhole size={16}/>Keys are stored on the server. Only use a trusted workspace.
      {item.source==='saved'&&<button disabled={busy} onClick={()=>setConfirm(!confirm)}>{confirm?'Cancel':'Remove settings'}</button>}</footer>
    {confirm&&<div className="l8-row"><p>Remove this saved configuration and restore any server defaults?</p>
      <button disabled={busy} onClick={()=>run('reset')}>Confirm removal</button></div>}
  </article>
}
function Notice({result}:{result:Result}){
  return <div className="l8-notice" role={result.ok?'status':'alert'}>{result.ok&&<ShieldCheck size={17}/>}{result.message}</div>;
}

function AssistantPanel({item,tools,busy,setBusy}:State&{item:Client;tools:string[]}){
  const [edit,setEdit]=useState(false);
  const [copied,setCopied]=useState('');
  const [result,setResult]=useState<Result>();
  const config=edit?item.edit:item.read;
  async function copy(){
    try{await navigator.clipboard.writeText(config);setCopied('Copied')}
    catch{setCopied('Select and copy the text manually')}
  }
  async function check(){
    setBusy(true);setResult(undefined);
    try{setResult(await request<Result>('/bridge/check','POST'))}
    catch(e){setResult({ok:false,message:message(e)})}
    finally{setBusy(false)}
  }
  return <article>
    <div className="l8-row"><h2>{item.name}</h2><span className="l8-badge"><SlidersHorizontal size={14}/>MCP setup</span></div>
    <p style={{whiteSpace:'pre-line'}}>{item.steps}</p>
    <div className="l8-switch">
      <button aria-pressed={!edit} onClick={()=>{setEdit(false);setCopied('')}}>Read only</button>
      <button aria-pressed={edit} onClick={()=>{setEdit(true);setCopied('')}}>Allow editing</button>
    </div>
    <p>{edit?'Allows timeline changes and rendering. ':''}Your assistant may share tool results with its provider. Review permissions before connecting.</p>
    <pre tabIndex={0}>{config}</pre>
    <div className="l8-row">
      <button className="l8-main" onClick={copy}><Copy size={15}/>Copy setup</button>
      <button disabled={busy} onClick={check}><Cable size={16}/>{busy?'Checking…':'Check local bridge'}</button>
    </div>
    {copied&&<p role="status">{copied}</p>}
    {result&&<Notice result={result}/>}
    <p>The bridge check only tests ClipStudio. To verify the connection, ask {item.name} to list ClipStudio templates.</p>
    <details><summary>ClipStudio tools <ArrowUpRight size={15}/></summary><div className="l8-tools">{(result?.tools??tools).map(t=><code key={t}>{t}</code>)}</div></details>
  </article>
}
