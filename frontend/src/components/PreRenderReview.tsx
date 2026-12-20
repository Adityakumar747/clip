'use client';

import PackControls from './PackControls';
import CompareDesigns from './CompareDesigns';
import {useStudioDraft} from './useStudioDraft';
import SceneFinder from "./SceneFinder";
import { useEffect, useRef, useState } from 'react';
import { ArrowRight, Check, Download, Film, Loader2, Play, Plus, Scissors, Timer } from 'lucide-react';
import { API_BASE_URL, JobStatusResponse, ReviewCandidate } from '@/lib/constants';
import { renderReviewedClips, renderSingleCandidate } from '@/lib/studioApi';
import VideoTimelineEditorModal, { TimelineEditorTarget } from './VideoTimelineEditorModal';
import './editor.css';

interface PreRenderReviewProps {
  jobData: JobStatusResponse;
  onRenderStarted: () => void;
  onCancel: () => void;
}

function time(s: number) {
  const seconds = Math.round(s * 10) / 10;
  return Math.floor(seconds / 60) + ':' + (seconds % 60).toFixed(1).padStart(4, '0');
}

// A new job must start with its own selection, playback state and draft key.
export default function PreRenderReview(props: PreRenderReviewProps) {
  return <Moments key={props.jobData.job_id} {...props} />;
}

function Moments({jobData, onRenderStarted, onCancel}: PreRenderReviewProps) {
  const storageKey = 'clipstudio:review:v1:' + jobData.job_id;
  const [choices, setChoices] = useState(jobData.review_candidates || []);
  const [active, setActive] = useState(0);
  const [draftReady, setDraftReady] = useState(false);
  const [editor, setEditor] = useState<TimelineEditorTarget | null>(null);
  const [busy, setBusy] = useState<'proof' | 'export' | null>(null);
  const [error, setError] = useState('');
  const [proof, setProof] = useState(Boolean(jobData.review_candidates?.[0]?.rendered_clip_url));
  const video = useRef<HTMLVideoElement>(null);
  const stopAt = useRef<number | null>(null);
  const [sourceDuration, setSourceDuration] = useState(jobData.source_duration || 0);
  const [start, setStart] = useState('0');
  const [end, setEnd] = useState(String(Math.min(30, sourceDuration || 30)));
  const current = choices[active];
  const count = choices.filter(c => c.enabled).length;
  const proofUrl = current?.rendered_clip_url;
  const src = proof && proofUrl ? proofUrl + '?v=' + current.rendered_updated_at : jobData.source_url;

  useEffect(() => {
    let closing = false;
    queueMicrotask(() => {
      if (closing) return;
      try {
        const saved = JSON.parse(localStorage.getItem(storageKey) || 'null');
        if (saved?.length && Array.isArray(saved) && saved.every(c => Array.isArray(c?.keep_segments))) {
          setChoices(saved);setProof(Boolean(saved[0]?.rendered_clip_url));
        }
      } catch { /* Fall back to the project copy. */ }
      setDraftReady(true);
    });
    return () => { closing = true; };
  }, [storageKey]);

  const draft=useStudioDraft(storageKey,draftReady?{choices}:null,value=>{
    if(!Array.isArray(value.choices)||!value.choices.every(c=>Array.isArray(c.keep_segments)))return false;
    const extras=(jobData.review_candidates||[]).filter(c=>!value.choices.some(old=>old.clip_index===c.clip_index));
    const combined=[...value.choices,...extras];
    setChoices(combined);
    setActive(i=>Math.max(0,Math.min(i,combined.length-1)));
    setProof(Boolean(combined[active]?.rendered_clip_url));
    return true;
  });

  function select(i: number) {
    video.current?.pause();
    if (video.current && !proof) video.current.currentTime = choices[i].start;
    stopAt.current = null;
    setProof(Boolean(choices[i]?.rendered_clip_url));
    setActive(i);
    setError('');
  }

  function audition(padding: number) {
    if (!video.current || !current) return;
    video.current.currentTime = Math.max(0, current.start - padding);
    stopAt.current = current.end + padding;
    video.current.play().catch(() => setError('Playback failed. Check the source video format.'));
  }

  function edit() {
    video.current?.pause();
    setEditor({
      kind: 'candidate', jobId: jobData.job_id, clipIndex: current.clip_index, candidate: current,
      onSaveCandidate: next => {
        setProof(Boolean(next.rendered_clip_url));
        setChoices(prev => prev.map((c, i) => i === active ? next : c));
      }
    });
  }

  async function render(mode: 'proof' | 'export') {
    setBusy(mode);
    setError('');
    video.current?.pause();
    stopAt.current = null;
    try {
      if (mode === 'export') {
        await renderReviewedClips(jobData.job_id, choices);
        void draft.clear();
        try { localStorage.removeItem(storageKey); } catch { /* Storage may be disabled. */ }
        onRenderStarted();
      } else {
        const clip = await renderSingleCandidate(jobData.job_id, current.clip_index, current);
        const updated = clip.updated_at || Date.now();
        setChoices(prev => prev.map((c, i) => i === active ?
          {...c, ...clip, clip_index:c.clip_index, rendered_clip_url: clip.download_url, rendered_updated_at: updated} : c));
        setProof(true);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Render failed.');
    } finally { setBusy(null); }
  }

  function addRange(from=Number(start),to=Number(end)) {
    if (choices.length>=80){setError('A project accepts up to 80 clips.');return;}
    if ( !Number.isFinite(to - from) || from < 0 || to - from < 0.5 ||
        (sourceDuration && to > sourceDuration + 0.01)) {
      setError('Choose at least half a second within the source video.');
      return;
    }
    const index = Math.max(0, ...choices.map(c => c.clip_index)) + 1;
    const defaults = choices[0];
    const next: ReviewCandidate = {
      clip_index: index, title: 'Custom clip ' + index, score: null, reason: 'Custom selection',
      start: from, end: to, hook_text: '', enabled: true, duration: to - from,
      keep_segments: [[from, to]], subtitle_style: defaults?.subtitle_style,
      custom_subtitle_style: defaults?.custom_subtitle_style, reframe_mode: defaults?.reframe_mode,
      color_filter: defaults?.color_filter
    };
    video.current?.pause();
    if (video.current && !proof) video.current.currentTime = from;
    setError('');
    setProof(false);
    stopAt.current = null;
    setActive(choices.length);
    setChoices(prev => [...prev, next]);
  }

  return (
    <section className="cs-moments">
      <VideoTimelineEditorModal isOpen={!!editor} onClose={() => setEditor(null)} target={editor} />
      <div className="cs-row cs-spread">
        <div>
          <p className="cs-kicker">{choices.length} moment{choices.length===1?'':'s'} · {count} selected</p>
          <h2>Choose your clips.</h2>
        </div>
        <div className="cs-row">
          <button className="cs-btn" disabled={!!busy} onClick={onCancel}>Cancel job</button>
          <button className="cs-btn prime" disabled={!!busy || !count || !draftReady} onClick={() => render('export')}>
            {busy === 'export' && <Loader2 className="animate-spin" size={16}/>}
            Export {count} clip{count === 1 ? '' : 's'} <ArrowRight size={16}/>
          </button>
        </div>
      </div>
      {jobData.notice && <p className="cs-note">{jobData.notice}</p>}
      {error && <p role="alert" className="cs-error">{error}</p>}
      <div className="cs-review-grid">
        <div className="cs-shotlist">
          {choices.length ? choices.map((clip, i) => (
            <article key={clip.clip_index} data-active={active === i}>
              <button className="cs-check" aria-label={'Include ' + clip.title} aria-pressed={clip.enabled}
                disabled={!!busy} onClick={() => setChoices(prev => prev.map((c, j) => j === i ? {...c, enabled: !c.enabled} : c))}>
                {clip.enabled && <Check size={15} strokeWidth={3}/>}
              </button>
              <button className="cs-shot" aria-pressed={active === i} disabled={!!busy} onClick={() => select(i)}>
                <span className="cs-note">{time(clip.start)} – {time(clip.end)} · {clip.duration.toFixed(1)} s</span>
                <strong>{clip.title || 'Untitled clip'}</strong>
                {clip.hook_text && clip.hook_text!==clip.title && <span className="cs-hook">{clip.hook_text}</span>}
                {clip.score != null && <span className="cs-score">Hook score {clip.score}</span>}
              </button>
            </article>
          )) : <div className="cs-box">
            <Film size={28}/><h3>Pick a range from the source</h3>
            <p className="cs-note">Mark the start and end while watching, then add a clip to open the editor.</p>
          </div>}
          <div className="cs-box">
            <div className="cs-row cs-spread"><strong>Custom clip</strong><span className="cs-note">Source · {time(sourceDuration)}</span></div>
            <div className="cs-range">
              {(['Start', 'End'] as const).map((label, i) => (
                <label key={label}>{label} (s)
                  <input type="number" step="0.01" min={0} max={sourceDuration || undefined} value={i ? end : start}
                    onChange={e => (i ? setEnd : setStart)(e.target.value)}/>
                  <button type="button" disabled={proof || !src} onClick={() => (i ? setEnd : setStart)((video.current?.currentTime || 0).toFixed(2))}>
                    <Timer size={13}/> Set from player
                  </button>
                </label>
              ))}
            </div>
            <button className="cs-btn" disabled={!!busy || !jobData.source_url || !draftReady} onClick={()=>addRange()}><Plus size={15}/> Add clip</button>
          </div>
          <SceneFinder jobId={jobData.job_id} disabled={!!busy||!draftReady}
            add={scene=>addRange(scene.start,scene.end)} seek={(a,b)=>{
              setProof(false); setStart(String(a));setEnd(String(b));
              if(!proof&&video.current){video.current.currentTime=a;stopAt.current=b;void video.current.play().catch(()=>{});}
            }}/>
          <p className="cs-note" role="status">{draft.status||'Changes save automatically'}</p>{draft.controls}
        </div>
        <section className="cs-screen cs-box">
          <div className="cs-row cs-spread">
            <span className="cs-kicker">{proof ? 'Rendered preview' : 'Source video'}</span>
            {proofUrl && <button className="cs-btn" disabled={!!busy} onClick={() => { stopAt.current = null; setProof(!proof); }}>
              {proof ? 'Show source' : 'Watch preview'}</button>}
          </div>
          {src && <video key={src} ref={video} src={API_BASE_URL + src} controls playsInline preload="metadata"
            onLoadedMetadata={e => {
              if (!proof) {
                if (Number.isFinite(e.currentTarget.duration)) setSourceDuration(e.currentTarget.duration);
                e.currentTarget.currentTime = current?.start || 0;
              }
            }}
            onTimeUpdate={e => {
              if (stopAt.current !== null && e.currentTarget.currentTime >= stopAt.current) {
                e.currentTarget.pause();
                stopAt.current = null;
              }
            }} />}
          {current && <>
            <div className="cs-row">
              {!proof && current.edit_plan?.design && !proofUrl&&
                <button className="cs-btn prime" disabled={!!busy} onClick={()=>void render('proof')}>
                  {busy==='proof'?'Rendering…':'Preview my edit'}</button>}
              {!proof && src && <>
                <button className="cs-btn" onClick={() => audition(0)}><Play size={15}/> Play range</button>
                <button className="cs-btn" onClick={() => audition(3)}>±3s context</button>
              </>}
              {proof && src && <a className="cs-btn" href={API_BASE_URL + src} download><Download size={15}/> MP4</a>}
            </div>
            {jobData.notice&&<p className="cs-note">{jobData.notice}</p>}
            {current.edit_plan?.design&&current.edit_plan.layers?.titles!==false&&
              <PackControls review value={current.edit_plan.design} disabled={!!busy||current.edit_plan.locks?.titles}
                change={value=>{
                  setChoices(list=>list.map((c,i)=>active===i&&c.edit_plan?{...c,
                    rendered_clip_url:undefined,rendered_updated_at:undefined,
                    edit_plan:{...c.edit_plan,design:{...value,edited:true}}}:c));
                  setProof(false);
                }}/>}
            <h3>{current.title}</h3>
            <p className="cs-note">{current.reason}</p>
            {current.edit_plan?.evidence&&<div className="cs-note">
              {current.edit_plan.evidence.opening&&<p>Opening · {current.edit_plan.evidence.opening}</p>}
              {current.edit_plan.evidence.ending&&<p>Ending · {current.edit_plan.evidence.ending}</p>}
              {current.edit_plan.evidence.terms?.length?<p>Matched · {current.edit_plan.evidence.terms.join(', ')}</p>:null}
              {Number(current.edit_plan.evidence.next_end)>current.end&&<button className="cs-btn" onClick={()=>addRange(current.start,Number(current.edit_plan?.evidence?.next_end))}>Add extended answer</button>}
            </div>}
            {current.edit_plan?.title_notices?.map((n,i)=><p className="cs-note" key={i}>{n}</p>)}
            {current.edit_plan?.story?.fallback_reason&&<p className="cs-note">{current.edit_plan.story.fallback_reason}</p>}
            {!!current.edit_plan?.story?.cuts?.length&&<details><summary>Review removed takes</summary>{current.edit_plan.story.cuts.map(c=><p key={c.start}><button className="cs-btn" disabled={proof} onClick={()=>{if(video.current){stopAt.current=c.end;video.current.currentTime=c.start;void video.current.play().catch(()=>{});}}}>{c.start.toFixed(1)}s</button> {c.text}</p>)}</details>}
            <div className="cs-row">
              <button className="cs-btn prime" disabled={!!busy} onClick={edit}><Scissors size={16}/> Edit clip</button>
              <button className="cs-btn" disabled={!!busy} onClick={() => render('proof')}>
                {busy === 'proof' ? <><Loader2 className="animate-spin" size={16}/> Rendering…</> :
                  <><Film size={16}/> Render preview</>}
              </button>
            </div>
            <CompareDesigns key={current.clip_index} clip={current} jobId={jobData.job_id} disabled={!!busy} apply={next=>{
              setChoices(prev=>prev.map((choice,i)=>i===active?next:choice));setProof(false);
            }}/>
            <p className="cs-note">Render a preview to check the final cuts, framing, captions and audio.</p>
          </>}
        </section>
      </div>
    </section>
  );
}
