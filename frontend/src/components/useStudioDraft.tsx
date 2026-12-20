'use client';

import { useEffect, useRef, useState } from 'react';
import { API_BASE_URL } from '@/lib/constants';

type RecordState<T> = { version:number; draft:T|null; pending?:boolean };
type Conflict<T> = { remote: RecordState<T>; local:T };

// Every write carries the revision it was based on. Keep the browser copy until
// the studio acknowledges it, including offline and rapid tab-switch cases.
export function useStudioDraft<T extends object>(key:string, state:T|null, restore:(draft:T)=>boolean){
  const [status,notice]=useState('');
  const [conflict,showConflict]=useState<Conflict<T>>();
  const current = useRef(state);
  const restoreFn = useRef(restore);
  const saving = useRef<Promise<void>|null>(null);
  const pending = useRef(false);
  const active = useRef(false);
  const version = useRef(0);
  const last = useRef('');
  const timer = useRef<ReturnType<typeof setTimeout>|undefined>(undefined);
  const paused = useRef(false);
  const discard = useRef(false);
  const enabled = !!state;
  const endpoint = API_BASE_URL+'/api/drafts/'+encodeURIComponent(key);
  const storage = key+':sync';
  const persist = (value:T|null, dirty:boolean) => {
    try{
      localStorage.setItem(storage,JSON.stringify({version:version.current, draft:value, pending:dirty}));
      return true;
    }catch{return false;}
  };
  const sync = async () => {
    if (saving.current || !pending.current || paused.current || discard.current) return;
    saving.current=(async()=>{
      while(pending.current&&!discard.current&&!paused.current){
        const value=current.current;
        if(!value)return;
        pending.current=false;
        try{
          const res=await fetch(endpoint,{method:'PUT',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({version:version.current, draft:value})});
          if(res.status===409){
            const response=await fetch(endpoint,{cache:'no-store'});
            if(!response.ok) throw Error();
            const remote=await response.json() as RecordState<T>;
            if (JSON.stringify(remote.draft)!==JSON.stringify(value)){
              paused.current=true;
              showConflict({remote,local:current.current||value});
              notice('Another session saved changes');
              return;
            }
            version.current=remote.version;
          } else {
            if(!res.ok)throw Error();
            version.current=(await res.json()).version;
          }
          if(discard.current)return;
          // An older page may still be finishing a request after navigation.
          if(active.current) persist(current.current,pending.current);
          if(!pending.current)notice('Saved to studio');
        }catch{
          pending.current=true;
          notice(persist(current.current,true)?'Saved in this browser':'Draft not saved');
          break;
        }
      }
    })();
    try{await saving.current;}finally{saving.current=null;}
  };
  const accept = (draft:T|null, label:string) => {
    if(!draft||!restoreFn.current(draft))return false;
    current.current=draft;
    last.current=JSON.stringify(draft);
    notice(label);
    return true;
  };
  useEffect(()=>{
    current.current=state;
    restoreFn.current=restore;
  });
  useEffect(()=>{
    if(!enabled)return;
    let alive=true;
    active.current=true;
    last.current=JSON.stringify(current.current);
    const init=async()=>{
      await Promise.resolve();
      if(!alive)return;
      let cached:RecordState<T>|null=null;
      try{cached=JSON.parse(localStorage.getItem(storage)||'null');}catch{}
      if(cached?.draft&&accept(cached.draft,'Draft restored')){
        version.current=cached.version||0;
        pending.current=!!cached.pending;
      }
      try{
        const res=await fetch(endpoint,{cache:'no-store'});
        if(!res.ok) return;
        const remote=await res.json() as RecordState<T>;
        if(!alive||discard.current||saving.current)return;
        if(pending.current){
          if(remote.version===version.current||JSON.stringify(remote.draft)===JSON.stringify(current.current)){
            version.current=remote.version;
            void sync();
          } else if(current.current){
            paused.current=true;
            showConflict({remote,local:current.current});
            notice('Another session saved changes');
          }
        }else if(remote.version>=version.current){
          version.current=remote.version;
          if(remote.draft&&accept(remote.draft,'Draft restored'))persist(remote.draft,false);
        }
      }catch{ /* Local storage remains the offline fallback. */ }
    };
    void init();
    const retry=()=>{void sync();};
    window.addEventListener('online',retry);
    return ()=>{
      alive=false;
      active.current=false;
      window.removeEventListener('online',retry);
      clearTimeout(timer.current);
      void sync();
    };
    // The current value and restore function are kept in refs. Initialize once per session.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  },[key,enabled]);
  useEffect(()=>{
    if(!state||discard.current)return;
    const hash=JSON.stringify(state);
    if(hash===last.current)return;
    last.current=hash;
    pending.current=true;
    const stored=persist(state,true);
    queueMicrotask(()=>notice(paused.current?'Another session saved changes':stored?'Saved locally':'Saving…'));
    clearTimeout(timer.current);
    timer.current=setTimeout(sync,500);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  },[state]);
  async function clear(){
    discard.current=true;
    clearTimeout(timer.current);
    pending.current=false;
    try{localStorage.removeItem(storage);}catch{}
    await saving.current;
    if(paused.current)return;
    try{
      await fetch(endpoint+'?version='+version.current,{method:'DELETE'});
    }catch{}
  }
  function resolve(keepMine:boolean){
    if(!conflict)return;
    const other=keepMine?conflict.remote.draft:current.current;
    if(other){
      try{localStorage.setItem(storage+':backup',JSON.stringify(other));}catch{
        notice('Free up storage before resolving this draft.');return;
      }
    }
    version.current=conflict.remote.version;
    paused.current=false;
    showConflict(undefined);
    if(!keepMine&&accept(conflict.remote.draft,'Studio draft restored')){
      pending.current=false;
      persist(conflict.remote.draft,false);
    }else {pending.current=true;void sync();}
  }
  function recover(){
    try{
      const backup=JSON.parse(localStorage.getItem(storage+':backup')||'null');
      if(!backup||!current.current||!restoreFn.current(backup))throw Error();
      localStorage.setItem(storage+':backup',JSON.stringify(current.current));
    }catch{notice('No matching backup found');}
  }
  const [backup,setBackup]=useState(false);
  useEffect(()=>{
    try{const exists=Boolean(localStorage.getItem(storage+':backup'));queueMicrotask(()=>setBackup(exists));}catch{}
  },[storage,conflict]);
  const controls=conflict?<span className="flex flex-wrap gap-2 text-xs" role="alert">
    <button type="button" className="underline" onClick={()=>resolve(true)}>Keep mine</button>
    {conflict.remote.draft&&<button type="button" className="underline" onClick={()=>resolve(false)}>Load studio draft</button>}
  </span>:backup?<button type="button" className="text-xs underline" onClick={recover}>Swap with backup</button>:null;
  return {status,controls,clear};
}
