'use client';

import { useCallback, useEffect, useState } from 'react';
import { CalendarClock, Film, Link2, Pause, Play, RefreshCw, Trash2, Upload } from 'lucide-react';
import VideoTimelineEditorModal from '@/components/VideoTimelineEditorModal';
import { API_BASE_URL } from '@/lib/constants';
import {
  ChannelItem, QueueItem, RenderedVideo, SchedulerStatus, createChannel, deleteChannel,
  deleteQueueItem, deleteRenderedVideo, fetchChannels, fetchPublishQueue, fetchRenderedVideos,
  fetchSchedulerStatus, importZipToPublisher, runSingleQueueUpload,
  setAutomation, startYouTubeOAuth, updateChannel, uploadDirectVideos,
} from '@/lib/shortsApi';
import s from './studio.module.css';

import { ChannelInbox } from './ChannelInbox';
import { PostingPlanner, Recovery } from './PostingPlanner';

function local(value?: string | null) {
  return value ? new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : 'No date';
}

function errorText(error: unknown) {
  return error instanceof Error ? error.message : 'Cannot reach the studio. Please try again.';
}

export function PublisherHub() {
  const [videos, setVideos] = useState<RenderedVideo[]>([]);
  const [channels, setChannels] = useState<ChannelItem[]>([]);
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [status, setStatus] = useState<SchedulerStatus>();
  const [selected, setSelected] = useState<string[]>([]);
  const [editing, setEditing] = useState<string>();
  const [previewVersion, setPreviewVersion] = useState(0);
  const [channelId, setChannelId] = useState('');
  const [captions,setCaptions]=useState<Record<string,Record<string,string>>>({});
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [offline, setOffline] = useState('');
  const [search, setSearch] = useState('');
  const [editAccount, setEditAccount] = useState('');
  const [igId, setIgId] = useState('');
  const [token, setToken] = useState('');
  const [show, setShow] = useState(6);

  const refresh = useCallback(async () => {
    try {
      const [library, accounts, items, scheduler] = await Promise.all([
        fetchRenderedVideos(), fetchChannels(), fetchPublishQueue(), fetchSchedulerStatus(),
      ]);
      setVideos(library);
      setChannels(accounts);
      setQueue(items);
      setStatus(scheduler);
      setOffline('');
    } catch (error) {
      setOffline(errorText(error));
    }
  }, []);

  useEffect(() => {
    const initial = window.setTimeout(() => {
      void refresh();
      const ids = sessionStorage.getItem('publisherSelection');
      if (ids) {
        sessionStorage.removeItem('publisherSelection');
        setSelected(JSON.parse(ids));
      }
    }, 0);
    const timer = window.setInterval(refresh, 15000);
    return () => { window.clearTimeout(initial); window.clearInterval(timer); };
  }, [refresh]);

  async function perform(action: () => Promise<string>) {
    setBusy(true);
    setNotice('');
    try { setNotice(await action()); }
    catch (error) { setNotice(errorText(error)); }
    finally { await refresh(); setBusy(false); }
  }

  const account = channels.find(c => c.id === channelId && c.configured);
  const filtered = videos.filter(v => v.title.toLowerCase().includes(search.toLowerCase()));
  const chosen = selected.map(id => videos.find(v => v.id === id)).filter((v): v is RenderedVideo => !!v);
  const disabled = busy || !!offline || !status;
  const queueItems = [...queue].sort((a, b) => {
    const due = (item: QueueItem) => item.status === 'pending' && item.approved ? Date.parse(item.scheduled_time || '') : Infinity;
    return due(a) - due(b);
  });

  function pick(id: string) {
    setSelected(old => old.includes(id) ? old.filter(v => v !== id) : [...old, id]);
  }

  function importFiles(files: File[]) {
    if (!files.length) return;
    void perform(async () => {
      const zip = files.some(file => /\.zip$/i.test(file.name));
      if (zip && files.length > 1) throw new Error('Import one ZIP at a time.');
      const result = zip
        ? await importZipToPublisher(files[0], { niche: 'general', language: 'auto', platform: 'youtube', privacy: 'unlisted' })
        : await uploadDirectVideos(files, { language: 'auto' });
      setSelected(result.videos.slice(0, 100).map(v => v.video_id));
      setSearch('');
      return `Imported ${result.imported_count} videos.` + (result.errors.length ? ` Skipped ${result.errors.length}. ${result.errors[0].error}` : '');
    });
  }

  const missedIds=new Set(status?.missed_ids||[]);
  const missed=queueItems.filter(q=>missedIds.has(q.id));
  const channelsToRecover=[...new Set(missed.map(q=>q.channel_id).filter(Boolean))];
  const copy=captions[channelId]||{};
  const clock=status?.last_tick?new Date(status.last_tick).toLocaleTimeString():'Waiting for worker';

  function move(index:number,step:number){
    const ids=chosen.map(v=>v.id);
    const next=index+step;
    if(next<0||next>=ids.length)return;
    [ids[index],ids[next]]=[ids[next],ids[index]];
    setSelected(ids);
  }

  return <div className={s.studio}>
    <VideoTimelineEditorModal isOpen={!!editing} target={editing ? {kind:'video', videoId:editing} : null}
      onClose={() => setEditing(undefined)} onSaved={() => { setEditing(undefined); setPreviewVersion(n => n+1); void refresh(); }} />
    <header className={s.bar}>
      <div><h1>Publisher</h1><p>Choose your clips, review the destination and set a time.</p></div>
      <div className={s.row}>
        <button onClick={refresh} disabled={busy} aria-label="Refresh publisher"><RefreshCw size={16}/></button>
        <label className={s.picker + ' ' + s.primary}><Upload size={16}/> Import videos or ZIP
          <input className="sr-only" type="file" disabled={busy} multiple accept=".mp4,.mov,.webm,.m4v,.mkv,.avi,.zip"
            onChange={e => { importFiles(Array.from(e.target.files || [])); e.target.value = ''; }} />
        </label>
      </div>
    </header>
    {(offline || notice || busy) && <div role="status" className={s.notice}>{offline || (busy ? 'Working…' : notice)}</div>}
    <section className={s.panel}>
      <div className={s.bar}>
        <div className={s.row}><CalendarClock size={20}/><h2>Automatic uploads</h2>
          <span className={s.badge} data-state={status?.active ? 'active' : ''}>{offline ? 'Offline' : status?.active ? 'On' : status ? 'Paused' : 'Loading'}</span>
        </div>
        <button disabled={disabled||status?.upload_disabled} className={!status?.active ? s.primary : undefined} onClick={() => {
          if (!status?.active && !window.confirm('Enable uploads for approved posts at their scheduled times? Posts up to 15 minutes late can run immediately. Older posts stay on hold. This choice persists after restart.')) return;
          void perform(async () => (await setAutomation(!status?.active)).active ? 'Automatic uploads enabled.' : 'Paused. Uploads in progress will finish.');
        }}>{status?.active ? <><Pause size={15}/> Pause</> : <><Play size={15}/> Enable uploads</>}</button>
      </div>
      <p>Keep this computer awake and online with the studio server or standalone publisher running. You can close the browser. Posts over 15 minutes late stay on hold.</p>
      {status&&<div className={s.row}>
        <span className={s.badge} data-state={offline||status.worker_stale?'failed':'active'}>
          {offline?'Disconnected':status.upload_disabled?'Uploads disabled':status.worker_stale?'Check worker':'Worker online'}</span>
        <p>Last check · {clock}</p>
        {status.standalone_tick&&<p>Standalone publisher · {status.standalone_online?'Online':'Last seen '+local(status.standalone_tick)}</p>}
        {!!status.missed_count&&<strong>{status.missed_count} held</strong>}
      </div>}
      {status && <div className={s.row}><strong>{status.pending_count} scheduled</strong><span>· {status.draft_count} drafts · {status.published_count} posted</span>
        {status.next_scheduled_time && <p>Next · {status.next_video_title} · {local(status.next_scheduled_time)}</p>}</div>}
    </section>
    {!offline&&status&&!status.upload_disabled&&<ChannelInbox/>}
    {channelsToRecover.map(channel=><Recovery key={channel} missed={missed.filter(q=>q.channel_id===channel)}
      busy={disabled} perform={perform}/>)}
    <div className={s.columns}>
      <section className={s.panel}>
        <div className={s.bar}><h2>Video library · {videos.length}</h2>
          <button onClick={() => setSelected(selected.length ? [] : filtered.slice(0,100).map(v => v.id))} disabled={!videos.length}>
            {selected.length ? 'Clear selection' : 'Select up to 100'}</button></div>
        {!!videos.length && <input type="search" aria-label="Search videos" placeholder="Search your library" value={search} onChange={e => setSearch(e.target.value)} />}
        {!filtered.length && <div className={s.item}><Film size={24}/><strong>{videos.length ? 'No matching videos' : 'Your clips will appear here'}</strong>
          <p>Import a video or ZIP, or send finished clips here from your editor.</p></div>}
        <div className={s.grid}>{filtered.slice(0,show).map(video => <div key={video.id} className={s.item}>
          <video key={previewVersion} aria-label={video.title} src={API_BASE_URL + video.url + '?v=' + previewVersion} controls playsInline preload="metadata" />
          <label className={s.row}><input type="checkbox" checked={selected.includes(video.id)} onChange={() => pick(video.id)}
            disabled={!selected.includes(video.id) && selected.length >= 100}/><strong>{video.title}</strong></label>
          <div className={s.bar}><button onClick={() => setEditing(video.id)}>Edit video</button>
            <button disabled={busy} aria-label={'Delete ' + video.title} onClick={() => {
              if (window.confirm('Permanently delete “' + video.title + '” from the library and disk?')) void perform(async () => {
                await deleteRenderedVideo(video.id); setSelected(old => old.filter(id => id !== video.id)); return 'Video removed.';
              });
            }}><Trash2 size={15}/></button></div>
        </div>)}</div>
        {filtered.length > show && <button onClick={() => setShow(show + 6)}>Show more</button>}
      </section>
      <div className={s.stack}>
        <section className={s.panel}>
          <h2>Schedule · {chosen.length} selected</h2>
          <label>Destination<select value={account?.id || ''} onChange={e => setChannelId(e.target.value)}>
            <option value="">Choose an account</option>
            {channels.filter(c => c.configured).map(c => <option key={c.id} value={c.id}>{c.name} · {c.platform}</option>)}
          </select></label>
          {account?<PostingPlanner key={account.id} account={account} chosen={chosen} queue={queue}
            busy={disabled} active={!!status?.active} perform={perform} onSuccess={()=>setSelected([])}
            onMove={move} copy={copy} edit={(id,value)=>setCaptions(prev=>({...prev,[channelId]:{...prev[channelId],[id]:value}}))}/>
            :<p>Select an account to edit captions, set weekly posting rules or choose a one-time schedule.</p>}
        </section>
        <section className={s.panel}>
          <h2>Accounts</h2>
          {channels.map(c => <div className={s.item} key={c.id}><strong>{c.name}</strong><p>{c.platform} · {c.configured ? 'Configured' : 'Setup required'}</p>
            <div className={s.bar}><button disabled={busy} onClick={() => {
              if (c.platform === 'youtube') void perform(async () => (await startYouTubeOAuth(c.id)).message);
              else {setEditAccount(c.id);setIgId('');setToken('');}
            }}>Reconnect</button>
            {c.platform==='youtube'&&<button disabled={busy} onClick={()=>{
              if(window.confirm('Reconnect the same YouTube channel with read access to its Analytics reports? Review scheduled posts after reconnecting.'))
                void perform(async ()=>(await startYouTubeOAuth(c.id,true)).message);
            }}>Connect retention reports</button>}
            <button aria-label={'Disconnect ' + c.name} disabled={busy} onClick={() => {
              if (window.confirm('Remove ' + c.name + ' from this computer?')) void perform(async () => { await deleteChannel(c.id);return 'Account removed.'; });
            }}><Trash2 size={15}/></button></div></div>)}
          <button disabled={busy} onClick={() => void perform(async () => (await startYouTubeOAuth()).message)}><Link2 size={15}/> Connect YouTube</button>
          <details open={!!editAccount || undefined}>
            <summary>{editAccount ? 'Update Instagram' : 'Connect Instagram'}</summary>
            <form className={s.stack} onSubmit={e => {
              e.preventDefault();
              void perform(async () => {
                const credentials = {ig_user_id:igId.trim(), access_token:token.trim()};
                if(editAccount) await updateChannel(editAccount, {credentials});
                else setChannelId(await createChannel({platform:'instagram',name:'Instagram',credentials}));
                setEditAccount('');setToken('');setIgId('');return 'Instagram account verified.';
              });
            }}>
              <p>Use a professional Instagram account linked to a Facebook Page.</p>
              <label>Instagram user ID<input required inputMode="numeric" pattern="[0-9]+" value={igId} onChange={e => setIgId(e.target.value)} /></label>
              <label>Page access token<input type="password" required autoComplete="off" value={token} onChange={e => setToken(e.target.value)}/></label>
              <button disabled={busy}>Verify and save</button>
              {!!editAccount && <button type="button" onClick={() => { setEditAccount('');setToken('');setIgId(''); }}>Cancel</button>}
            </form>
          </details>
          <p>Credentials are stored in the local studio database. Only connect on a trusted computer.</p>
        </section>
      </div>
    </div>
    <section className={s.panel}>
      <h2>Posting queue</h2>
      {!queue.length && <p>No posts queued yet.</p>}
      {queueItems.map(item => {
        const draft = !item.approved && item.status === 'pending';
        const label = missedIds.has(item.id) ? 'Missed' : draft ? 'Draft' : !item.approved && item.status === 'published' ? 'Legacy record' : item.status;
        return <div className={s.item} key={item.id}>
          <div className={s.bar}><div className={s.stack}><strong>{item.video_title || 'Removed video'}</strong>
            <p>{item.channel_name || item.platform} · {item.privacy} · {local(item.published_at || item.scheduled_time)}</p>
          </div><span className={s.badge} data-state={label}>{label}</span></div>
          {item.post_copy&&<details><summary>{item.platform==='instagram'?'Reel caption':'Video description'}</summary>
            <p className={s.postText}>{item.post_copy}</p></details>}
          {item.log_message && <p>{item.log_message}</p>}
          <div className={s.row}>
            {(draft || item.status === 'failed') && <button onClick={() => {setSelected([item.video_id]);setChannelId(item.channel_id || '');
              const cid=item.channel_id||'';
              setCaptions(prev=>({...prev,[cid]:{...prev[cid],[item.video_id]:item.post_copy||''}}));
              window.scrollTo({top:0,behavior:'smooth'});}}>Select for scheduling</button>}
            {item.status === 'pending' && !draft && <button disabled={disabled||status?.upload_disabled} onClick={() => {
              if (window.confirm('Upload “' + item.video_title + '” to ' + item.channel_name + ' now? Visibility is ' + item.privacy + '. This overrides the scheduled time.'+(item.post_copy?'\n\n'+item.post_copy:''))) void perform(async () => {
                const {result} = await runSingleQueueUpload(item.id); return result.error || 'Upload accepted by the platform.';
              });
            }}>Upload now</button>}
            {['pending','failed'].includes(item.status) && <button disabled={busy} onClick={() => {
              if (window.confirm('Remove this entry from the queue?')) void perform(async () => {await deleteQueueItem(item.id);return 'Queue entry removed.';});
            }}>Remove</button>}
            {!!item.approved && item.external_url?.startsWith('https://') && <a href={item.external_url} target="_blank" rel="noreferrer">View post</a>}
          </div>
        </div>;
      })}
    </section>
  </div>;
}
