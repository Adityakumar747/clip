'use client';
import './editor.css';

import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Copy,
  Crown,
  Download,
  Edit2,
  Loader2,
  Music,
  Pause,
  Play,
  RefreshCw,
  Upload,
  Volume2,
  X,
  Zap,
  Activity,
  Gauge,
  Scissors,
  Send,
} from 'lucide-react';
import TitleStudio, { type Title } from './TitleStudio';
import VideoTimelineEditorModal from '@/components/VideoTimelineEditorModal';

import {
  ClipMeta,
  COLOR_FILTERS,
  JobStatusResponse,
  MusicPreset,
  PLAYBACK_SPEEDS,
  PlaybackSpeed,
  SUBTITLE_STYLES,
  API_BASE_URL,
} from '@/lib/constants';
import {
  fetchMusicPresets,
  ReRenderPayload,
  reRenderAllClips,
  reRenderClip,
  updateClipTitle,
  uploadMusic,
} from '@/lib/studioApi';

// ── Helpers ─────────────────────────────────────────────────────────────────

function fmtDuration(s: number) {
  const m = Math.floor(s / 60);
  const sec = Math.round(s % 60);
  return `${m}:${sec.toString().padStart(2, '0')}`;
}

function clipVideoUrl(clip: ClipMeta): string {
  const token = clip.updated_at || clip.clip_id;
  return `${API_BASE_URL}${clip.download_url}?v=${token}`;
}

// ── Sub-components ───────────────────────────────────────────────────────────

function CopyButton({ text, label }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };
  return (
    <button
      onClick={copy}
      className="flex items-center gap-1 text-xs text-zinc-400 hover:text-white transition-colors px-2 py-1 rounded-lg hover:bg-zinc-700"
    >
      {copied ? <Check className="w-3 h-3 text-green-400" /> : <Copy className="w-3 h-3" />}
      {label || (copied ? 'Copied!' : 'Copy')}
    </button>
  );
}

// ── Main Component ───────────────────────────────────────────────────────────

interface ClipStudioProps {
  jobData: JobStatusResponse;
  onReset: () => void;
  onJobRefresh: (updated: JobStatusResponse) => void;
  onViewProgress?: () => void;
}

export default function ClipStudio(props: ClipStudioProps) {
  const [index, select] = useState(0);
  const clips = props.jobData.clips || [];
  const safeIndex = Math.max(0, Math.min(index, clips.length - 1));
  const active = clips[safeIndex];
  return <ClipWorkspace key={[props.jobData.job_id, safeIndex, active?.clip_id, active?.updated_at].join(':')}
    {...props} safeIndex={safeIndex} setActiveIndex={select} />;
}

function ClipWorkspace({jobData, onReset, onJobRefresh, onViewProgress, safeIndex, setActiveIndex}:
  ClipStudioProps & {safeIndex: number; setActiveIndex: (n: number) => void}) {
  const clips = jobData.clips || [];
  const activeClip = clips[safeIndex];
  const poll = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (poll.current) clearTimeout(poll.current); }, []);

  // Studio settings (pending — not yet applied)
  const [pendingSubtitle, setPendingSubtitle] = useState<string>(
    activeClip?.subtitle_style || 'bold_karaoke_yellow'
  );
  const [pendingFilter, setPendingFilter] = useState<string>(
    activeClip?.color_filter || 'none'
  );
  const [pendingMusicPreset, setPendingMusicPreset] = useState<string>(
    activeClip?.music_preset || 'none'
  );
  const [pendingVolume, setPendingVolume] = useState<number>(activeClip?.music_volume ?? .15);
  const [pendingSpeed, setPendingSpeed] = useState<PlaybackSpeed>(
    (activeClip?.speed as PlaybackSpeed) || 1
  );
  const previousTrack = (activeClip as ClipMeta & {custom_music_path?: string})?.custom_music_path || null;
  const [customMusicPath, setCustomMusicPath] = useState<string | null>(previousTrack);

  // Presets & upload
  const [musicPresets, setMusicPresets] = useState<MusicPreset[]>([]);
  const [uploadingMusic, setUploadingMusic] = useState(false);
  const [uploadedFileName, setUploadedFileName] = useState<string | null>(previousTrack?.split(/[/\\]/).pop() || null);

  // Re-render states
  const [titles, setTitles] = useState<Title[]>(activeClip?.edit_plan?.title_fx || []);
  const [reRendering, setReRendering] = useState(false);
  const [reRenderError, setReRenderError] = useState<string | null>(null);
  const [batchRendering, setBatchRendering] = useState(false);
  const [batchFields, setBatchFields]=useState<string[]>(['captions','filter']);
  const [musicChanged,setMusicChanged]=useState(false);
  const [batchDone, setBatchDone] = useState(false);

  // Title editing
  const [editingTitle, setEditingTitle] = useState(false);
  const [draftTitle, setDraftTitle] = useState(activeClip?.title || '');
  const [savingTitle, setSavingTitle] = useState(false);
  const [altTitlesOpen, setAltTitlesOpen] = useState(false);

  // Player
  const videoRef = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<PlaybackSpeed>(1);
  const [timelineEditorOpen, setTimelineEditorOpen] = useState(false);

  // Load music presets on mount
  useEffect(() => {
    fetchMusicPresets()
      .then(setMusicPresets)
      .catch(() => {});
  }, []);

  // Sync speed
  useEffect(() => {
    if (videoRef.current) videoRef.current.playbackRate = speed;
  }, [speed]);

  const togglePlay = () => {
    if (!videoRef.current) return;
    if (playing) {
      videoRef.current.pause();
      setPlaying(false);
    } else {
      const playPromise = videoRef.current.play();
      if (playPromise !== undefined) {
        playPromise
          .then(() => setPlaying(true))
          .catch(() => setPlaying(false));
      } else {
        setPlaying(true);
      }
    }
  };

  // ── Re-render single clip ──────────────────────────────────────────────
  const handlePreview = useCallback(async () => {
    if (!activeClip) return;
    setReRendering(true);
    setReRenderError(null);
    const clipIndex = activeClip.clip_index ?? (safeIndex + 1);

    const payload: ReRenderPayload = {
      edit_plan: activeClip.edit_plan ? {
        ...activeClip.edit_plan,
        title_fx: titles,
        layers: {...activeClip.edit_plan.layers, music: musicChanged ? !!customMusicPath || pendingMusicPreset !== 'none' : activeClip.edit_plan.layers.music},
        music: {preset: pendingMusicPreset, volume: pendingVolume,
          file: customMusicPath?.split(/[/\\]/).pop() || (pendingMusicPreset === activeClip.music_preset ? activeClip.edit_plan.music?.file : undefined)}
      } : undefined,
      subtitle_style: pendingSubtitle,
      color_filter: pendingFilter,
      music_preset: pendingMusicPreset,
      music_volume: pendingVolume,
      custom_music_path: customMusicPath ?? undefined,
      speed: pendingSpeed,
    };

    try {
      const updated = await reRenderClip(jobData.job_id, clipIndex, payload);
      const updatedWithTimestamp = {
        ...updated,
        updated_at: Date.now(),
      };
      onJobRefresh({...jobData, clips: clips.map((c, i) => i === safeIndex ? updatedWithTimestamp : c)});
    } catch (e: unknown) {
      setReRenderError(e instanceof Error ? e.message : 'Re-render failed');
    } finally {
      setReRendering(false);
    }
  }, [activeClip, titles, safeIndex, jobData, clips, onJobRefresh, pendingSubtitle, pendingFilter, pendingMusicPreset, pendingVolume, customMusicPath, pendingSpeed, musicChanged]);

  // ── Apply style to ALL clips ───────────────────────────────────────────
  const handleApplyAll = async () => {
    if(!activeClip||!batchFields.length||!window.confirm('Apply '+batchFields.join(', ')+' to '+clips.length+' clips? Locked layers and original cuts are preserved.'))return;
    setBatchRendering(true);
    setBatchDone(false);
    setReRenderError(null);

    const payload: ReRenderPayload = {
      batch_fields:batchFields,aspect_ratio:activeClip.aspect_ratio,video_quality:activeClip.video_quality,
      reframe_mode:activeClip.reframe_mode,crop_offset_x:activeClip.crop_offset_x,
      split_left_x:activeClip.split_left_x,split_right_x:activeClip.split_right_x,
      custom_subtitle_style:activeClip.custom_subtitle_style,
      edit_plan:activeClip.edit_plan?{...activeClip.edit_plan,title_fx:titles,
        music:{...activeClip.edit_plan.music,preset:pendingMusicPreset,volume:pendingVolume},
        layers:{...activeClip.edit_plan.layers,music:musicChanged?pendingMusicPreset!=='none':activeClip.edit_plan.layers.music}}:undefined,
      subtitle_style: pendingSubtitle,
      color_filter: pendingFilter,
      music_preset: pendingMusicPreset,
      music_volume: pendingVolume,
      custom_music_path: customMusicPath ?? undefined,
      speed: pendingSpeed,
    };

    try {
      await reRenderAllClips(jobData.job_id, payload);
      const check = async () => {
        try {
          const res = await fetch(`${API_BASE_URL}/api/jobs/${jobData.job_id}`);
          if (!res.ok) throw new Error('Could not check render progress.');
          const data: JobStatusResponse = await res.json();
          if (data.status === 'error' || data.status === 'cancelled') throw new Error(data.error || 'Batch render interrupted.');
          if (data.status === 'done') {
            setBatchRendering(false);
            if(data.batch_error){setReRenderError(data.batch_error);onJobRefresh(data);return;}
            setBatchDone(true);
            onJobRefresh(data);
            return;
          }
          poll.current = setTimeout(check, 2500);
        } catch (error) {
          setBatchRendering(false);
          setReRenderError(error instanceof Error ? error.message : 'Could not check progress.');
        }
      };
      poll.current = setTimeout(check, 2500);
    } catch (e: unknown) {
      setReRenderError(e instanceof Error ? e.message : 'Batch re-render failed');
      setBatchRendering(false);
    }
  };

  // ── Music upload ───────────────────────────────────────────────────────
  const handleMusicUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingMusic(true);
    try {
      const result = await uploadMusic(file);
      setCustomMusicPath(result.music_path);
      setUploadedFileName(file.name);
      setPendingMusicPreset('custom');setMusicChanged(true);
    } catch (err: unknown) {
      setReRenderError(err instanceof Error ? err.message : 'Music upload failed');
    } finally {
      setUploadingMusic(false);
    }
  };

  const clearCustomMusic = () => {
    setCustomMusicPath(null);
    setPendingMusicPreset('none');setMusicChanged(true);
    setUploadedFileName(null);
  };

  // ── Title save ─────────────────────────────────────────────────────────
  const handleSaveTitle = async () => {
    if (!activeClip || !draftTitle.trim()) return;
    setSavingTitle(true);
    const clipIndex = activeClip.clip_index ?? (safeIndex + 1);
    try {
      await updateClipTitle(jobData.job_id, clipIndex, draftTitle.trim());
      onJobRefresh({...jobData, clips: clips.map((clip, i) => i === safeIndex ? {...clip, title: draftTitle.trim()} : clip)});
      setEditingTitle(false);
    } catch (e: unknown) {
      setReRenderError(e instanceof Error ? e.message : 'Failed to save title');
    } finally {
      setSavingTitle(false);
    }
  };

  // ── Render ─────────────────────────────────────────────────────────────
  if (!activeClip) {
    return (
      <div className="flex flex-col items-center justify-center h-64 text-zinc-500 space-y-4">
        <Loader2 className="w-8 h-8 animate-spin text-purple-400" />
        <p>Waiting for first clip to render...</p>
        {onViewProgress && (
          <button
            onClick={onViewProgress}
            className="text-xs text-purple-400 hover:underline"
          >
            View Progress Screen
          </button>
        )}
      </div>
    );
  }

  const isRenderingInProgress = jobData.status === 'rendering';

  return (
    <div className="cs-themed min-h-screen">
      <VideoTimelineEditorModal
        isOpen={timelineEditorOpen}
        onClose={() => setTimelineEditorOpen(false)}
        target={
          activeClip
            ? {
                kind: 'clip',
                jobId: jobData.job_id,
                clipIndex: activeClip.clip_index ?? (safeIndex + 1),
              }
            : null
        }
        onSaved={updated => {
          const updatedClip = updated as ClipMeta;
          const next = clips.map((c, idx) => (idx === safeIndex ? updatedClip : c));
          onJobRefresh({ ...jobData, clips: next });
        }}
      />
      {/* ── Top Bar ── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
        <div>
          <h2 className="text-2xl font-black text-white tracking-tight flex items-center gap-2">
            Clip Studio
            <span className="text-xs bg-purple-500/20 text-purple-300 border border-purple-500/40 px-2.5 py-0.5 rounded-full font-mono">
              {clips.length} ready
            </span>
          </h2>
          <p className="text-sm text-zinc-400 mt-0.5">Preview · Edit · Customise · Download</p>
        </div>
        <div className="flex items-center gap-2">
          {onViewProgress && (
            <button
              onClick={onViewProgress}
              className="flex items-center gap-1.5 text-xs text-zinc-300 hover:text-white bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 px-3 py-2 rounded-xl transition-all"
            >
              <Activity className="w-3.5 h-3.5 text-purple-400" /> View Pipeline
            </button>
          )}
          <button
            onClick={onReset}
            className="flex items-center gap-2 text-xs text-zinc-400 hover:text-white bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 px-3 py-2 rounded-xl transition-all"
          >
            <ChevronLeft className="w-4 h-4" /> New Video
          </button>
        </div>
      </div>

      {/* ── Live Background Rendering Banner ── */}
      {isRenderingInProgress && (
        <div className="mb-4 bg-purple-950/40 border border-purple-700/50 text-purple-200 text-xs px-4 py-3 rounded-2xl flex items-center justify-between shadow-lg">
          <div className="flex items-center gap-2.5">
            <Loader2 className="w-4 h-4 text-purple-400 animate-spin shrink-0" />
            <span>
              <strong className="font-semibold text-purple-300">Rendering remaining clips in background:</strong> {clips.length} of up to {jobData.requested_count} clips ready. New clips appear here automatically!
            </span>
          </div>
          {onViewProgress && (
            <button
              onClick={onViewProgress}
              className="underline text-purple-300 hover:text-white shrink-0 ml-2 font-semibold"
            >
              View Progress
            </button>
          )}
        </div>
      )}

      {/* ── Error Banner ── */}
      {reRenderError && (
        <div className="mb-4 bg-red-950/50 border border-red-800 text-red-300 text-sm px-4 py-3 rounded-xl flex items-center justify-between">
          <span>{reRenderError}</span>
          <button onClick={() => setReRenderError(null)}>
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* ── Batch Rendering Banner ── */}
      {batchRendering && (
        <div className="mb-4 bg-purple-950/50 border border-purple-700 text-purple-200 text-sm px-4 py-3 rounded-xl flex items-center gap-3 animate-pulse">
          <Loader2 className="w-4 h-4 animate-spin" />
          Applying style to all {clips.length} clips in the background…
        </div>
      )}
      {batchDone && (
        <div className="mb-4 bg-emerald-950/50 border border-emerald-700 text-emerald-200 text-sm px-4 py-3 rounded-xl flex items-center gap-2">
          <Check className="w-4 h-4" /> All clips updated successfully!
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-[1fr_380px] gap-6">
        {/* ═══════════════════ LEFT – Player + Clip Rail ═══════════════════ */}
        <div className="space-y-4">

          {/* ── Video Player ── */}
          <div className="relative bg-black rounded-2xl overflow-hidden aspect-[9/16] max-h-[72vh] mx-auto w-full max-w-[340px] shadow-2xl shadow-black/60 group">
            {reRendering && (
              <div className="absolute inset-0 z-20 flex flex-col items-center justify-center bg-black/80 gap-3">
                <Loader2 className="w-10 h-10 text-purple-400 animate-spin" />
                <p className="text-sm text-zinc-300">Re-rendering clip…</p>
                <p className="text-xs text-zinc-500">This takes ~5-15 seconds</p>
              </div>
            )}

            {/* Master Reel badge */}
            {activeClip.is_master_reel && (
              <div className="absolute top-3 left-3 z-10 flex items-center gap-1.5 bg-amber-500/90 backdrop-blur-sm text-black text-xs font-black px-3 py-1.5 rounded-full shadow-lg">
                <Crown className="w-3.5 h-3.5" /> Master Reel
              </div>
            )}

            <video
              key={`video-player-${activeClip.clip_id}-${activeClip.updated_at || 0}-${activeClip.subtitle_style}-${activeClip.color_filter}`}
              ref={videoRef}
              src={clipVideoUrl(activeClip)}
              className="w-full h-full object-contain"
              playsInline
              autoPlay
              onEnded={() => setPlaying(false)}
              onPlay={() => setPlaying(true)}
              onPause={() => setPlaying(false)}
              onError={() => setReRenderError('Playback unavailable. Download the MP4 or render a new version.')}
              controls
            />

            {/* Play/Pause overlay */}
            <div
              className="absolute inset-x-0 top-0 bottom-14 flex items-center justify-center cursor-pointer"
              onClick={togglePlay}
            >
              <div className={`w-16 h-16 rounded-full bg-black/50 backdrop-blur-sm flex items-center justify-center transition-opacity duration-200 ${playing ? 'opacity-0 group-hover:opacity-100' : 'opacity-100'}`}>
                {playing
                  ? <Pause className="w-7 h-7 text-white" />
                  : <Play className="w-7 h-7 text-white ml-1" />
                }
              </div>
            </div>

            {/* Speed pill overlay */}
            <div className="absolute bottom-3 right-3 z-10 flex items-center gap-1 bg-black/70 backdrop-blur-sm rounded-full px-1 py-1">
              {PLAYBACK_SPEEDS.map(s => (
                <button
                  key={s}
                  onClick={() => setSpeed(s)}
                  className={`text-[10px] font-bold px-2 py-0.5 rounded-full transition-all ${speed === s ? 'bg-purple-500 text-white' : 'text-zinc-400 hover:text-white'}`}
                >
                  {s}×
                </button>
              ))}
            </div>
          </div>

          {/* ── Clip Metadata Panel ── */}
          <div className="bg-zinc-900 border border-zinc-800 rounded-2xl p-5 space-y-4">
            {/* Title row */}
            <div className="space-y-2">
              {editingTitle ? (
                <div className="flex items-center gap-2">
                  <input
                    autoFocus
                    value={draftTitle}
                    onChange={e => setDraftTitle(e.target.value)}
                    onKeyDown={e => { if (e.key === 'Enter') handleSaveTitle(); if (e.key === 'Escape') setEditingTitle(false); }}
                    className="flex-1 bg-zinc-800 border border-purple-500 text-white text-base font-bold rounded-xl px-3 py-2 outline-none focus:ring-2 focus:ring-purple-500"
                  />
                  <button
                    onClick={handleSaveTitle}
                    disabled={savingTitle}
                    className="flex items-center gap-1.5 text-sm bg-purple-600 hover:bg-purple-500 text-white px-3 py-2 rounded-xl transition-all disabled:opacity-50"
                  >
                    {savingTitle ? <Loader2 className="w-4 h-4 animate-spin" /> : <Check className="w-4 h-4" />}
                    Save
                  </button>
                  <button onClick={() => setEditingTitle(false)} className="p-2 text-zinc-500 hover:text-white rounded-xl hover:bg-zinc-800 transition-all">
                    <X className="w-4 h-4" />
                  </button>
                </div>
              ) : (
                <div className="flex items-start justify-between gap-2">
                  <h3 className="text-lg font-bold text-white leading-snug flex-1">{activeClip.title}</h3>
                  <button
                    onClick={() => { setDraftTitle(activeClip.title); setEditingTitle(true); }}
                    className="p-1.5 text-zinc-500 hover:text-purple-400 rounded-lg hover:bg-zinc-800 transition-all shrink-0"
                    title="Edit title"
                  >
                    <Edit2 className="w-4 h-4" />
                  </button>
                </div>
              )}

              {/* Alt titles */}
              {activeClip.alt_titles && activeClip.alt_titles.length > 0 && (
                <div>
                  <button
                    onClick={() => setAltTitlesOpen(!altTitlesOpen)}
                    className="flex items-center gap-1.5 text-xs text-zinc-500 hover:text-purple-400 transition-colors"
                  >
                    <ChevronDown className={`w-3.5 h-3.5 transition-transform ${altTitlesOpen ? 'rotate-180' : ''}`} />
                    {altTitlesOpen ? 'Hide' : 'Show'} alt title angles
                  </button>
                  {altTitlesOpen && (
                    <div className="mt-2 space-y-1.5">
                      {activeClip.alt_titles.map((t, i) => (
                        <div key={i} className="flex items-center justify-between gap-2 text-sm text-zinc-300 bg-zinc-800/60 rounded-xl px-3 py-2">
                          <span className="flex-1">{t}</span>
                          <div className="flex gap-1 shrink-0">
                            <button
                              onClick={() => { setDraftTitle(t); setEditingTitle(true); setAltTitlesOpen(false); }}
                              className="text-xs text-purple-400 hover:text-purple-300 px-2 py-0.5 rounded-lg hover:bg-zinc-700 transition-colors"
                            >
                              Use
                            </button>
                            <CopyButton text={t} />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Score + Duration row */}
            <div className="flex flex-wrap gap-2">
              <span className="flex items-center gap-1.5 text-xs bg-emerald-900/40 text-emerald-300 border border-emerald-800/60 px-3 py-1.5 rounded-full font-semibold">
                <Zap className="w-3 h-3" /> {activeClip.score == null ? "Auto Edit" : activeClip.score + (activeClip.edit_plan?.selection_method==="local"?"/10 local estimate":"/10 viral score")}
              </span>
              <span className="text-xs bg-zinc-800 text-zinc-300 border border-zinc-700 px-3 py-1.5 rounded-full">
                ⏱ {fmtDuration(activeClip.duration)}
              </span>
              <span className="text-xs bg-zinc-800 text-zinc-300 border border-zinc-700 px-3 py-1.5 rounded-full">
                Clip #{activeClip.clip_index ?? (safeIndex + 1)}
              </span>
              {activeClip.speed && activeClip.speed !== 1 && (
                <span className="text-xs bg-pink-950/50 text-pink-300 border border-pink-800/60 px-3 py-1.5 rounded-full font-semibold flex items-center gap-1">
                  <Gauge className="w-3 h-3" /> {activeClip.speed}× speed
                </span>
              )}
            </div>

            {/* Description + hashtags */}
            {activeClip.description && (
              <div className="bg-zinc-800/50 rounded-xl p-3 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-zinc-400 uppercase tracking-wide">Caption</span>
                  <CopyButton text={activeClip.description} label="Copy caption" />
                </div>
                <p className="text-sm text-zinc-300 leading-relaxed">{activeClip.description}</p>
                {activeClip.hashtags && activeClip.hashtags.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap gap-1">
                      {activeClip.hashtags.map(tag => (
                        <span key={tag} className="text-xs bg-zinc-700 text-purple-300 px-2 py-0.5 rounded-full">
                          #{tag.replace(/^#/, '')}
                        </span>
                      ))}
                    </div>
                    <CopyButton text={activeClip.hashtags.map(t => `#${t.replace(/^#/, '')}`).join(' ')} label="Copy all tags" />
                  </div>
                )}
              </div>
            )}

            {/* Action row: Timeline Editor + Download */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <button
                type="button"
                disabled={reRendering || batchRendering || uploadingMusic} onClick={() => { videoRef.current?.pause(); setTimelineEditorOpen(true); }}
                className="flex items-center justify-center gap-2 w-full text-sm font-bold bg-zinc-800 hover:bg-amber-600/20 text-amber-300 hover:text-amber-200 border border-amber-500/40 rounded-xl px-4 py-3 transition-all"
              >
                <Scissors className="w-4 h-4" /> Edit in Timeline
              </button>
              <a
                href={clipVideoUrl(activeClip)}
                download={`clip_${activeClip.clip_index ?? safeIndex + 1}.mp4`}
                className="flex items-center justify-center gap-2 w-full text-sm font-semibold bg-gradient-to-r from-purple-600 to-pink-600 hover:from-purple-500 hover:to-pink-500 text-white rounded-xl px-4 py-3 transition-all hover:shadow-lg hover:shadow-purple-500/20"
              >
                <Download className="w-4 h-4" /> Download MP4
              </a>
              {activeClip.srt_url && <a className="cs-btn sm:col-span-2" download href={API_BASE_URL + activeClip.srt_url}>
                <Download size={15}/> Download subtitles (.srt)
              </a>}
            </div>
          </div>

          {/* ── Clip Thumbnail Rail ── */}
          <div className="bg-zinc-900 border border-zinc-800 rounded-2xl p-4">
            <div className="flex items-center justify-between mb-3">
              <p className="text-xs font-semibold text-zinc-500 uppercase tracking-wide">
                Available Reels ({clips.length})
              </p>
              {isRenderingInProgress && (
                <span className="text-[10px] text-purple-400 flex items-center gap-1 font-mono">
                  <Loader2 className="w-3 h-3 animate-spin" /> more rendering...
                </span>
              )}
            </div>
            <div className="grid grid-cols-[repeat(auto-fill,minmax(68px,1fr))] gap-2">
              {clips.map((clip, i) => (
                <button
                  key={`clip-rail-${i}-${clip.clip_id || 'x'}-${clip.updated_at || 0}`}
                  disabled={batchRendering || reRendering} onClick={() => setActiveIndex(i)}
                  className={`relative w-full rounded-xl overflow-hidden border-2 transition-all ${
                    i === safeIndex
                      ? 'border-purple-500 shadow-lg shadow-purple-500/30'
                      : 'border-zinc-700 hover:border-zinc-500'
                  }`}
                >
                  <video
                    src={clipVideoUrl(clip)}
                    className="w-full aspect-[9/16] object-cover pointer-events-none"
                    muted
                    preload="metadata"
                  />
                  {clip.is_master_reel && (
                    <div className="absolute top-1 left-1 bg-amber-500 text-black rounded-full p-0.5">
                      <Crown className="w-2.5 h-2.5" />
                    </div>
                  )}
                  <div className="absolute bottom-0 inset-x-0 bg-gradient-to-t from-black/80 to-transparent px-1 py-1">
                    <span className="text-[9px] text-white font-bold">#{clip.clip_index || i + 1}</span>
                  </div>
                </button>
              ))}
            </div>
          </div>

          {/* ── Navigation arrows (mobile) ── */}
          <div className="flex items-center justify-between xl:hidden">
            <button
              disabled={batchRendering || reRendering || safeIndex === 0}
              onClick={() => setActiveIndex(safeIndex - 1)}
              className="flex items-center gap-2 text-sm text-zinc-400 hover:text-white disabled:opacity-30 disabled:cursor-not-allowed bg-zinc-900 border border-zinc-800 px-4 py-2 rounded-xl transition-all"
            >
              <ChevronLeft className="w-4 h-4" /> Prev
            </button>
            <span className="text-sm text-zinc-500">{safeIndex + 1} / {clips.length}</span>
            <button
              disabled={batchRendering || reRendering || safeIndex === clips.length - 1}
              onClick={() => setActiveIndex(safeIndex + 1)}
              className="flex items-center gap-2 text-sm text-zinc-400 hover:text-white disabled:opacity-30 disabled:cursor-not-allowed bg-zinc-900 border border-zinc-800 px-4 py-2 rounded-xl transition-all"
            >
              Next <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* ═══════════════════ RIGHT – Style Sidebar ═══════════════════ */}
        <div className="space-y-4">

          {activeClip.edit_plan && <div className="space-y-1 text-sm bg-zinc-900 text-zinc-300 p-4 rounded-2xl">
            <strong>Edit summary</strong>
            <p>{activeClip.edit_plan.zooms?.length || 0} zooms · {activeClip.edit_plan.broll?.length || 0} cutaways · {activeClip.edit_plan.sfx?.length || 0} sounds</p>
            {activeClip.edit_plan.story?.hook && <p>Opening · {activeClip.edit_plan.story.hook}</p>}
            {activeClip.edit_plan.story?.payoff && <p>Ending · {activeClip.edit_plan.story.payoff}</p>}
            {activeClip.edit_plan.beat_count !== undefined && <p>{activeClip.edit_plan.beat_count} music beats detected</p>}
            {activeClip.edit_plan.stock_notice && <p className="text-amber-300">{activeClip.edit_plan.stock_notice}</p>}
          </div>}
          {activeClip.edit_plan && <details className="min-w-0 rounded-2xl border border-zinc-700 bg-zinc-950">
            <summary className="cursor-pointer px-4 py-3 text-sm font-bold text-amber-300">Title effects · Behind person ({titles.length})</summary>
            <TitleStudio key={activeClip.clip_id} titles={titles} setTitles={setTitles}
              jobId={jobData.job_id} clipIndex={activeClip.clip_index ?? safeIndex + 1} />
            <p className="text-xs px-4 pb-4 text-zinc-400">Use Re-render this clip to save. Titles apply only to this clip.</p>
          </details>}
          {/* ── Subtitle Style ── */}
          <div className="bg-zinc-900 border border-zinc-800 rounded-2xl p-5">
            <p className="text-xs font-semibold text-zinc-400 uppercase tracking-wide mb-3">Subtitle Style</p>
            <div className="grid grid-cols-2 gap-2">
              {SUBTITLE_STYLES.map(s => (
                <button
                  key={s.id}
                  onClick={() => setPendingSubtitle(s.id)}
                  className={`relative flex flex-col items-center justify-center gap-1.5 p-3 rounded-xl border-2 text-center transition-all ${
                    pendingSubtitle === s.id
                      ? 'border-purple-500 bg-purple-500/10'
                      : 'border-zinc-700 hover:border-zinc-600 bg-zinc-800/50'
                  }`}
                >
                  <div
                    className={`w-full h-8 rounded-lg ${s.bg} flex items-center justify-center`}
                    style={{ fontFamily: 'sans-serif' }}
                  >
                    <span className="text-[10px] font-black" style={{ color: s.highlightColor }}>
                      {s.sampleText}
                    </span>
                  </div>
                  <span className="text-xs font-semibold text-white">{s.name}</span>
                  {pendingSubtitle === s.id && (
                    <div className="absolute top-2 right-2 w-4 h-4 bg-purple-500 rounded-full flex items-center justify-center">
                      <Check className="w-2.5 h-2.5 text-white" />
                    </div>
                  )}
                </button>
              ))}
            </div>
          </div>

          {/* ── Color Filter ── */}
          <div className="bg-zinc-900 border border-zinc-800 rounded-2xl p-5">
            <p className="text-xs font-semibold text-zinc-400 uppercase tracking-wide mb-3">Color Filter</p>
            <div className="grid grid-cols-3 gap-2">
              {COLOR_FILTERS.map(f => (
                <button
                  key={f.id}
                  onClick={() => setPendingFilter(f.id)}
                  className={`relative flex flex-col items-center gap-1.5 p-2 rounded-xl border-2 transition-all ${
                    pendingFilter === f.id
                      ? 'border-purple-500 bg-purple-500/10'
                      : 'border-zinc-700 hover:border-zinc-600 bg-zinc-800/50'
                  }`}
                >
                  <div className={`w-full h-8 rounded-lg bg-gradient-to-br ${f.gradient}`} />
                  <span className="text-[10px] font-semibold text-zinc-300">{f.name}</span>
                  {pendingFilter === f.id && (
                    <div className="absolute top-1 right-1 w-3.5 h-3.5 bg-purple-500 rounded-full flex items-center justify-center">
                      <Check className="w-2 h-2 text-white" />
                    </div>
                  )}
                </button>
              ))}
            </div>
          </div>

          {/* ── Music Panel ── */}
          <div className="bg-zinc-900 border border-zinc-800 rounded-2xl p-5 space-y-4">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold text-zinc-400 uppercase tracking-wide flex items-center gap-2">
                <Music className="w-3.5 h-3.5" /> Background Music
              </p>
            </div>

            {/* Custom upload */}
            <div>
              {uploadedFileName ? (
                <div className="flex items-center gap-2 bg-zinc-800 rounded-xl px-3 py-2.5">
                  <Music className="w-4 h-4 text-purple-400 shrink-0" />
                  <span className="text-xs text-zinc-300 flex-1 truncate">{uploadedFileName}</span>
                  <button onClick={clearCustomMusic} className="text-zinc-500 hover:text-red-400 transition-colors">
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              ) : (
                <label className="flex items-center justify-center gap-2 cursor-pointer text-sm text-zinc-400 hover:text-white border border-dashed border-zinc-700 hover:border-purple-500 rounded-xl px-4 py-3 transition-all">
                  {uploadingMusic
                    ? <Loader2 className="w-4 h-4 animate-spin" />
                    : <Upload className="w-4 h-4" />
                  }
                  {uploadingMusic ? 'Uploading…' : 'Upload Custom Music'}
                  <input
                    type="file"
                    accept=".mp3,.wav,.m4a,.ogg,.aac"
                    className="hidden"
                    onChange={handleMusicUpload}
                    disabled={uploadingMusic}
                  />
                </label>
              )}
            </div>

            {/* Presets grid */}
            {!uploadedFileName && (
              <div className="grid grid-cols-2 gap-2">
                {musicPresets.map(p => (
                  <button
                    key={p.id}
                    onClick={() => {setPendingMusicPreset(p.id);setCustomMusicPath(null);setUploadedFileName(null);setMusicChanged(true);}}
                    className={`flex items-center gap-2 p-2.5 rounded-xl border text-left transition-all ${
                      pendingMusicPreset === p.id
                        ? 'border-purple-500 bg-purple-500/10 text-white'
                        : 'border-zinc-700 hover:border-zinc-600 bg-zinc-800/50 text-zinc-300'
                    }`}
                  >
                    <span className="text-lg leading-none">{p.emoji}</span>
                    <div className="min-w-0">
                      <p className="text-xs font-semibold truncate">{p.name}</p>
                    </div>
                    {pendingMusicPreset === p.id && (
                      <Check className="w-3.5 h-3.5 text-purple-400 ml-auto shrink-0" />
                    )}
                  </button>
                ))}
              </div>
            )}

            {/* Volume slider */}
            {(pendingMusicPreset !== 'none' || uploadedFileName) && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <label className="text-xs text-zinc-400 flex items-center gap-1.5">
                    <Volume2 className="w-3.5 h-3.5" /> Music Volume
                  </label>
                  <span className="text-xs font-mono text-purple-400">{Math.round(pendingVolume * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={0.5}
                  step={0.01}
                  value={pendingVolume}
                  onChange={e => setPendingVolume(parseFloat(e.target.value))}
                  className="w-full accent-purple-500"
                />
              </div>
            )}
          </div>

          {/* ── Video Playback & Render Speed ── */}
          <div className="bg-zinc-900 border border-zinc-800 rounded-2xl p-5 space-y-3">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold text-zinc-400 uppercase tracking-wide flex items-center gap-2">
                <Gauge className="w-3.5 h-3.5 text-pink-400" /> Video Render Speed
              </p>
              <span className="text-xs font-mono font-bold text-pink-400">{pendingSpeed}×</span>
            </div>
            <div className="grid grid-cols-3 sm:grid-cols-6 gap-1.5">
              {PLAYBACK_SPEEDS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => {
                    setPendingSpeed(s);
                    // Export already contains the last speed. Preview only the relative change.
                    setSpeed((s / (activeClip.speed || 1)) as PlaybackSpeed);
                  }}
                  className={`py-2 px-1 rounded-xl text-xs font-bold transition-all border text-center ${
                    pendingSpeed === s
                      ? 'border-pink-500 bg-pink-500/20 text-pink-300 ring-1 ring-pink-500/50'
                      : 'border-zinc-700 hover:border-zinc-600 bg-zinc-800/50 text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  {s}×
                </button>
              ))}
            </div>
            <p className="text-[11px] text-zinc-500 leading-tight">
              Selected speed will be encoded directly into your downloaded MP4 file.
            </p>
          </div>

          {/* ── Action Buttons ── */}
          <div className="space-y-2">
            <button
              onClick={handlePreview}
              disabled={reRendering || batchRendering || uploadingMusic}
              className="w-full flex items-center justify-center gap-2 text-sm font-bold bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white rounded-xl px-4 py-3.5 transition-all hover:shadow-lg hover:shadow-purple-500/20 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {reRendering
                ? <><Loader2 className="w-4 h-4 animate-spin" /> Re-rendering…</>
                : <><RefreshCw className="w-4 h-4" /> Re-render this clip</>
              }
            </button>
            <details className="py-2 text-sm"><summary className="cursor-pointer">Copy settings · {batchFields.length} selected</summary>
              <p className="text-xs py-2">Preserve locked tracks, individual words and trims. Timed effects adapt to each clip.</p>
              <div className="grid grid-cols-2 gap-2">{['titles','captions','filter','music','speed','framing','zooms','broll','sfx','clean_audio','output'].map(key=>
                <label key={key} className="capitalize"><input type="checkbox" checked={batchFields.includes(key)} onChange={e=>setBatchFields(fields=>e.target.checked?[...fields,key]:fields.filter(f=>f!==key))}/> {key.replace('_',' ')}</label>)}</div>
            </details>
            <button
              onClick={handleApplyAll}
              disabled={!batchFields.length || reRendering || batchRendering || uploadingMusic}
              className="w-full flex items-center justify-center gap-2 text-sm font-semibold text-zinc-300 hover:text-white border border-zinc-700 hover:border-zinc-500 bg-zinc-900 hover:bg-zinc-800 rounded-xl px-4 py-3 transition-all disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {batchRendering
                ? <><Loader2 className="w-4 h-4 animate-spin" /> Applying to all clips…</>
                : <><Zap className="w-4 h-4 text-amber-400" /> Apply Style to All {clips.length} Clips</>
              }
            </button>
          </div>

          {/* ── Send to Publisher ── */}
          <button
            onClick={() => {
              videoRef.current?.pause();
              // Dispatch custom event to open Send to Publisher from ResultsGallery if accessible
              window.dispatchEvent(new CustomEvent('open-send-to-publisher', { detail: { job_id: jobData.job_id } }));
            }}
            className="flex items-center justify-center gap-2 w-full text-sm font-bold bg-gradient-to-r from-purple-700 to-indigo-700 hover:from-purple-600 hover:to-indigo-600 text-white rounded-xl px-4 py-3 transition-all hover:shadow-lg hover:shadow-purple-500/20"
          >
            <Send className="w-4 h-4" /> Send to Publisher
          </button>

          {/* ── Zip Download ── */}
          {jobData.zip_download_url && (
            <a
              href={`${API_BASE_URL}${jobData.zip_download_url}`}
              download
              className="flex items-center justify-center gap-2 w-full text-sm font-semibold text-zinc-300 hover:text-white border border-zinc-700 hover:border-zinc-500 bg-zinc-800/50 hover:bg-zinc-800 rounded-xl px-4 py-3 transition-all"
            >
              <Download className="w-4 h-4" /> Download All as ZIP
            </a>
          )}
        </div>
      </div>
    </div>
  );
}
