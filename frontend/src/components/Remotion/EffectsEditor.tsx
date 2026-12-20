'use client';

import { useState } from 'react';
import { Play, Trash2, Upload } from 'lucide-react';
import { API_BASE_URL, EditPlan, EditPlanBroll } from '@/lib/constants';
import { uploadBroll } from '@/lib/studioApi';

interface Props {
  plan: EditPlan;
  change: (value: EditPlan) => void;
  seek: (seconds: number) => void;
  playhead: () => number;
  speed: number;
  duration: number;
  onUploadState: (busy: boolean) => void;
}

type Track = 'zooms' | 'sfx' | 'transitions' | 'broll';
type StockShot = {filename:string; filepath:string; url:string; credit:string; tags:string; duration:number};
const catalog = API_BASE_URL + '/api/broll-catalog';

function SaveShot({shot, onSave}: {shot:EditPlanBroll; onSave:(item:StockShot) => void}) {
  const [tags, setTags] = useState(shot.query?.replace(/\.[^.]+$/, '') || '');
  const [credit, setCredit] = useState(shot.credit || '');
  const [status, setStatus] = useState('');
  const filename = shot.url?.split('/').pop();
  if (!filename || !/^[0-9a-f]{32}\.mp4$/.test(filename)) return null;
  const busy = status==='Saving…' || status==='Analyzing opening frames…';
  async function suggest() {
    setStatus('Analyzing opening frames…');
    try {
      const res = await fetch(catalog+'/analyze', {method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({filename})});
      if (!res.ok) throw Error('Could not analyze this shot. Enter keywords manually.');
      const result: {tags:string; objects:Record<string,number>} = await res.json();
      setTags(current => {
        const existing = !shot.credit && current === shot.query?.replace(/\.[^.]+$/, '') ? '' : current;
        const parts = new Set([...existing.split(','),...result.tags.split(',')].map(v=>v.trim()).filter(Boolean));
        return Array.from(parts).join(', ').slice(0,260);
      });
      setStatus(Object.keys(result.objects).length ? 'Review suggested keywords before saving.' :
        'No object identified. Add the main subject before saving.');
    } catch (err) { setStatus(err instanceof Error ? err.message : 'Could not analyze.'); }
  }
  async function save() {
    setStatus('Saving…');
    try {
      const res = await fetch(catalog, {method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({filename, tags:tags.trim(), credit:credit.trim()})});
      if (!res.ok) throw Error('Cannot save this clip. Check the tags and source.');
      onSave(await res.json());
      setStatus('Ready for future edits.');
    } catch (err) {setStatus(err instanceof Error ? err.message : 'Could not save.');}
  }
  return <details>
    <summary className="cursor-pointer">Reuse in future edits</summary>
    <p className="cs-note">Saving lets future projects on this computer match the footage to speech. Only add media you can reuse.</p>
    <button type="button" className="cs-btn" disabled={busy} onClick={suggest}>Suggest tags locally</button>
    <label>Keywords
      <input maxLength={260} placeholder="fitness, workout, gym" value={tags} onChange={e=>setTags(e.target.value)}/>
    </label>
    <label>Source or usage rights
      <input maxLength={200} placeholder="e.g. My studio footage" value={credit} onChange={e=>setCredit(e.target.value)}/>
    </label>
    <button type="button" className="cs-btn" disabled={!credit.trim() || !tags.trim() || busy} onClick={save}>Save to library</button>
    {status && <p role="status" className="cs-note">{status}</p>}
  </details>;
}

function Numeric({label, value, min, max, set}: {
  label: string; value: number; min: number; max: number; set: (value: number) => void;
}) {
  // Let users type decimals freely, commit and clamp once on blur.
  return <label>{label}
    <input type="number" key={value} min={min} max={max} step=".01" defaultValue={+value.toFixed(2)}
      onKeyDown={e => {if (e.key === 'Enter') e.currentTarget.blur();}}
      onBlur={e => {
        const next = Number.isFinite(e.target.valueAsNumber) ?
          Math.max(min, Math.min(e.target.valueAsNumber, max)) : value;
        e.target.value = String(+next.toFixed(2));
        if (Math.abs(next - value) > .0001) set(next);
      }}/>
  </label>;
}

export default function EffectsEditor({plan, change, seek, playhead, duration, speed, onUploadState}: Props) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [library, setLibrary] = useState<StockShot[]>([]);
  const [search, setSearch] = useState('');
  const [libraryState, setLibraryState] = useState('');
  async function refreshLibrary() {
    setLibraryState('Reading local library…');
    try {
      const res = await fetch(catalog, {cache:'no-store'});
      if (!res.ok) throw Error();
      setLibrary(await res.json());
      setLibraryState('');
    } catch {setLibraryState('Local library unavailable.');}
  }
  async function untag(shot:StockShot) {
    if (!window.confirm('Stop matching this shot in future projects? Existing edits and the file will stay intact.')) return;
    try {
      const res = await fetch(catalog+'?filename='+encodeURIComponent(shot.filename), {method:'DELETE'});
      if (!res.ok) throw Error();
      setLibrary(list=>list.filter(s=>s.filename!==shot.filename));
    } catch {setLibraryState('Cannot update the library.');}
  }
  const at = () => Math.max(0, Math.min(duration - .2, playhead()));
  const update = <K extends Track,>(key: K, events: EditPlan[K], enable = false) => change({
    ...plan, [key]: events, layers: {...plan.layers, [key]: enable || plan.layers[key]}
  });
  const patch = <K extends Track,>(key: K, id: string, data: Partial<EditPlan[K][number]>) =>
    update(key, plan[key].map(cue => cue.id === id ? {...cue, ...data} : cue) as EditPlan[K]);

  async function upload(file: File, replace?: EditPlanBroll) {
    setError('');
    setBusy(true);
    onUploadState(true);
    const start = replace?.start ?? at();
    try {
      const media = await uploadBroll(file);
      const end = Math.min(duration, replace?.end || start + 3 * speed, start + media.duration * speed);
      if (end - start < .05) throw new Error('The video is too short for this position.');
      const next: EditPlanBroll = {
        id: replace?.id || 'roll_' + media.filename, layout: replace?.layout || 'fullscreen',
        query: file.name, filepath: media.filepath, url: media.url, duration: media.duration, start, end
      };
      update('broll', replace ? plan.broll.map(cue => cue.id === next.id ? next : cue) : [...plan.broll, next], true);
    } catch (e) { setError(e instanceof Error ? e.message : 'Upload failed.'); }
    finally { onUploadState(false); setBusy(false); }
  }

  function uploadButton(replace?: EditPlanBroll) {
    return <label className="cs-btn cursor-pointer"><Upload size={14}/>{replace ? 'Replace' : 'Add B-roll'}
      <input type="file" accept="video/*" disabled={busy} className="sr-only"
        onChange={e => {
          const file = e.target.files?.[0];
          if (file) void upload(file, replace);
          e.target.value = '';
        }}/>
    </label>;
  }

  function actions(key: Track, title: string, id: string, position: number, locked=false) {
    return <div className="cs-row cs-spread">
      <button className="cs-row min-w-0 text-left break-all" onClick={() => seek(position)}>
        <Play size={12}/> {title} · {(position / speed).toFixed(2)}s
      </button>
      <button disabled={locked} aria-label={'Delete ' + title} onClick={() => update(key, plan[key].filter(c => c.id !== id) as EditPlan[Track])}>
        <Trash2 size={15}/>
      </button>
    </div>;
  }
  function timeField(value: number, set: (seconds: number) => void, min = 0, max = duration - .05, label = 'At (s)') {
    return <Numeric label={label} min={min / speed} max={max / speed}
      value={value / speed} set={seconds => set(seconds * speed)}/>;
  }

  return <div className="space-y-2">
    <strong>Add at preview playhead</strong>
    <div className="cs-row">
      {uploadButton()}
      <button className="cs-btn" onClick={() => {
        const start = at();
        update('zooms', [...plan.zooms, {id: 'zoom_' + Date.now(), start, end: Math.min(start + 1.5 * speed, duration), style: 'smooth', scale: 1.15}], true);
      }}>+ Zoom</button>
      <button className="cs-btn" onClick={() => update('transitions', [...plan.transitions, {
        id: 'fade_' + Date.now(), at: at(), type: 'dip', duration: .35
      }], true)}>+ Transition</button>
      <button className="cs-btn" onClick={() => update('sfx', [...plan.sfx, {
        id: 'sfx_' + Date.now(), at: at(), type: 'whoosh', volume: .25
      }], true)}>+ Sound</button>
    </div>
    {busy && <p role="status">Uploading footage…</p>}
    {error && <p role="alert" className="cs-error">{error}</p>}
    <details className="cs-cue" onToggle={e=>{if(e.currentTarget.open) void refreshLibrary();}}>
      <summary className="cursor-pointer">My B-roll library</summary>
      <input type="search" aria-label="Search saved B-roll" placeholder="Search keywords or source" value={search}
        onChange={e=>setSearch(e.target.value)}/>
      {libraryState && <p role="status" className="cs-note">{libraryState}</p>}
      {!library.length && !libraryState && <p className="cs-note">Upload a cutaway, then use “Reuse in future edits” to save it here.</p>}
      {library.filter(s=>(s.tags+' '+s.credit).toLowerCase().includes(search.toLowerCase().trim())).map(shot=>
        <div key={shot.filename} className="space-y-1">
          <strong>{shot.tags}</strong><p className="cs-note">{shot.credit} · {shot.duration.toFixed(1)} s</p>
          <div className="cs-row">
            <button type="button" disabled={busy} className="cs-btn" onClick={()=>{
              const start=at(), end=Math.min(duration, start+Math.min(shot.duration,3)*speed);
              if (end-start<.05) return setError('Select an earlier point in the clip.');
              update('broll',[...plan.broll,{id:'roll_'+Date.now(), start, end, duration:shot.duration,
                query:shot.tags, credit:shot.credit, filepath:shot.filepath, url:shot.url, layout:'fullscreen'}],true);
            }}>Insert</button>
            <a className="cs-btn" target="_blank" rel="noopener noreferrer" href={API_BASE_URL+shot.url}>Preview</a>
            <button type="button" className="cs-btn" onClick={()=>untag(shot)}>Stop reuse</button>
          </div>
        </div>)}
    </details>
    {plan.stock_notice && <p className="cs-note">{plan.stock_notice}</p>}
    {plan.broll.map(b => <div key={b.id} className="cs-cue">
      {actions('broll', b.query || 'B-roll', b.id, b.start, b.locked)}
      {b.credit && <span className="cs-note">{b.credit}</span>}
      <fieldset className="cs-cue-fields" disabled={b.locked}>
        {timeField(b.start, start => patch('broll', b.id, {start, end: Math.min(duration, start + b.end - b.start)}), 0, duration - .1, 'Start (s)')}
        {timeField(b.end, end => patch('broll', b.id, {end}), b.start + .05, Math.min(duration, b.start + (b.duration || duration / speed) * speed), 'End (s)')}
        <label>Layout<select value={b.layout} onChange={e => patch('broll', b.id, {layout: e.target.value})}>
          {['fullscreen', 'card', 'split'].map(value => <option key={value}>{value}</option>)}
        </select></label>
      </fieldset>
      <div className="cs-row">
        {!b.locked && uploadButton(b)}
        <button type="button" className="cs-btn" aria-pressed={!!b.locked}
          onClick={()=>patch('broll',b.id,{locked:!b.locked})}>{b.locked?'Unlock shot':'Lock shot'}</button>
      </div>
      {!b.locked && <SaveShot key={b.url} shot={b} onSave={item=>{
        patch('broll',b.id,{credit:item.credit,query:item.tags});
        setLibrary(prev=>[item,...prev.filter(s=>s.filename!==item.filename)]);
      }}/>}
    </div>)}
    {plan.zooms.map(z => <div key={z.id} className="cs-cue">
      {actions('zooms', 'Zoom', z.id, z.start)}
      <div className="cs-cue-fields">
        {timeField(z.start, start => patch('zooms', z.id, {start, end: Math.min(duration, start + z.end - z.start)}), 0, duration - .1, 'Start (s)')}
        {timeField(z.end, end => patch('zooms', z.id, {end}), z.start + .05, duration, 'End (s)')}
        <Numeric label="Scale" min={1} max={1.6} value={z.scale} set={scale => patch('zooms', z.id, {scale})}/>
        <label>Motion<select value={z.style} onChange={e => patch('zooms', z.id, {style: e.target.value})}>
          <option>smooth</option><option>punch</option>
        </select></label>
      </div>
    </div>)}
    {plan.transitions.map(t => <div key={t.id} className="cs-cue">
      {actions('transitions', 'Transition', t.id, t.at)}
      <div className="cs-cue-fields">
        {timeField(t.at, at => patch('transitions', t.id, {at}))}
        <Numeric label="Length (s)" min={.1} max={1.5} value={t.duration || .25} set={duration => patch('transitions', t.id, {duration})}/>
        <label>Style<select value={t.type} onChange={e => patch('transitions', t.id, {type: e.target.value})}>
          <option>flash</option><option>dip</option><option>cut</option>
        </select></label>
      </div>
    </div>)}
    {plan.sfx.map(s => <div key={s.id} className="cs-cue">
      {actions('sfx', 'Sound', s.id, s.at)}
      <div className="cs-cue-fields">
        {timeField(s.at, at => patch('sfx', s.id, {at}))}
        <Numeric label="Volume %" min={0} max={100} value={s.volume * 100} set={volume => patch('sfx', s.id, {volume: volume / 100})}/>
        <label>Sound<select value={s.type} onChange={e => patch('sfx', s.id, {type: e.target.value})}>
          <option>whoosh</option><option>pop</option><option>hit</option>
        </select></label>
      </div>
    </div>)}
  </div>;
}
