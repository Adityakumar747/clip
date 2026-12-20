import { useEffect,useState } from 'react';
import { API_BASE_URL } from '@/lib/constants';

type CacheFile={id:string;project:string|null;kind:string;name:string;bytes:number;protected_by:string[]};
type Space={total:number;free:number;groups:Record<string,number>;projects:Record<string,number>;stale:Record<string,number>;cache:CacheFile[];headroom:Record<string,number>};
function size(bytes:number){return bytes>=1073741824?(bytes/1073741824).toFixed(2)+' GiB':bytes>=1048576?(bytes/1048576).toFixed(1)+' MiB':bytes>=1024?(bytes/1024).toFixed(1)+' KiB':bytes+' B';}
type Project={id:string;name:string;status:string;updated:number;count:number;language:string};
export default function Projects({open}:{open:(id:string|null)=>void}){
  const [items,setItems]=useState<Project[]>();
  const [space,setSpace]=useState<Space>();
  const [checking,setChecking]=useState(false);
  const [notice,setNotice]=useState('');
  const [selected,setSelected]=useState<string[]>([]);
  const rows:CacheFile[]=[...Object.entries(space?.stale||{}).map(([id,bytes])=>({id,bytes,project:null,kind:'Abandoned upload',name:id.slice(0,10),protected_by:[]})),...(space?.cache||[])];
  const eligible=rows.filter(r=>selected.includes(r.id)).reduce((sum,r)=>sum+r.bytes,0);
  async function scan(remove=false){
    if(remove&&!confirm('Permanently remove '+selected.length+' selected items ('+size(eligible)+')? Discarded imports must be restarted.'))return;
    setChecking(true);setNotice('');
    try{
      const endpoint=API_BASE_URL+'/api/storage';
      if(remove){
        const res=await fetch(endpoint+'/cleanup',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ids:selected,confirm:true})});
        if(!res.ok)throw Error();
        const recovered=(await res.json()).recovered;
        setNotice('Freed '+size(recovered)+(recovered<eligible?'. Changed or protected items were skipped.':''));
      }
      const next=await fetch(endpoint,{cache:'no-store'});
      if(!next.ok)throw Error();
      setSpace(await next.json());
      setSelected([]);
    }catch{setNotice('Unable to check local storage. Try again.');}
    finally{setChecking(false);}
  }
  const [filter,setFilter]=useState('');
  const [error,setError]=useState('');
  useEffect(()=>{
    const request=new AbortController();
    fetch(API_BASE_URL+'/api/projects',{cache:'no-store',signal:request.signal}).then(r=>{
      if(!r.ok)throw Error();
      return r.json();
    }).then(setItems).catch(()=>{if(!request.signal.aborted)setError('Projects unavailable. Check that the ClipStudio API is running.');});
    return ()=>request.abort();
  },[]);
  const matches=items?.filter(p=>(p.name+' '+p.language+' '+p.status).toLowerCase().includes(filter.toLowerCase()));
  return <section className="cs"><div className="cs-wrap cs-tools">
    <div className="cs-row"><h2>Projects</h2><button className="cs-go" onClick={()=>open(null)}>+ New project</button></div>
    <details className="cs-card" onToggle={e=>{if(e.currentTarget.open&&!space&&!checking)void scan();}}>
      <summary className="cursor-pointer">Storage {space&&'· '+size(space.total)+' used · '+size(space.free)+' free'}</summary>
      <div className="cs-tools mt-3">
        {space&&Object.entries(space.groups).sort((a,b)=>b[1]-a[1]).map(([name,n])=><div className="cs-row" key={name}><span>{name}</span><strong>{size(n)}</strong></div>)}
        <p className="cs-small">Project sizes include exports, history and review copies. Re-export estimates allow three times the current video sizes plus 64 MiB. Longer edits and effects may need more.</p>
        {space&&<details><summary className="cursor-pointer">Cleanup preview · {rows.filter(r=>!r.protected_by.length).length} available</summary>
          <p className="cs-small">Only unused caches and unfinished transfers at least seven days old are eligible. Completed media, saved versions and active or approved review copies are kept.</p>
          {rows.map(r=><label key={r.id} className="cs-flex py-2">
            <input type="checkbox" disabled={checking||!!r.protected_by.length||(selected.length>=1000&&!selected.includes(r.id))} checked={selected.includes(r.id)}
              onChange={e=>setSelected(e.target.checked?[...selected,r.id]:selected.filter(id=>id!==r.id))}/>
            <span className="break-all">{r.kind} · {size(r.bytes)} · {r.project&&(items?.find(i=>i.id===r.project)?.name||r.project)+' · '}{r.name}</span>
            <span className="cs-small">{r.protected_by.join(' · ')||'No active references'}</span>
          </label>)}
        </details>}
        <div className="cs-flex">
          <button disabled={checking} onClick={()=>void scan()}>Refresh</button>
          {!!selected.length&&<button disabled={checking} onClick={()=>void scan(true)}>Clear {selected.length} selected · {size(eligible)}</button>}
        </div>
        <span role="status">{checking?'Checking storage…':notice}</span>
      </div>
    </details>
    <input type="search" placeholder="Find a project" aria-label="Find a project" value={filter} onChange={e=>setFilter(e.target.value)}/>
    {error || (!matches?'Loading…':matches.length===0?filter?'No matching projects.':'Your first project will appear here.':null)}
    {matches?.map(p=><button key={p.id} className="cs-project" onClick={()=>open(p.id)}>
      <strong>{p.name}</strong><span className="cs-small">{p.status.replaceAll('_',' ')} · {p.count} rendered {space&&space.projects[p.id]? "· "+size(space.projects[p.id]):""} · {new Date(p.updated).toLocaleString()}</span>
      {space&&!!space.headroom[p.id]&&<span className={space.free<space.headroom[p.id]?'cs-error':'cs-small'}>Re-export estimate · {size(space.headroom[p.id])} needed{space.free<space.headroom[p.id]?' · Low space':''}</span>}
    </button>)}
  </div></section>;
}
