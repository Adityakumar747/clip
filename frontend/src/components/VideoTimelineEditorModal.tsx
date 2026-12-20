'use client';

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Check,
  Crop,
  Eye,
  EyeOff,
  Film,
  Gauge,
  History,
  Image as ImageIcon,
  Layers,
  Loader2,
  Music,
  Palette,
  Pause,
  Play,
  Plus,
  Scissors,
  Sliders,
  Sparkles,
  Trash2,
  Type,
  Undo2,
  Redo2,
  Upload,
  Volume2,
  VolumeX,
  Wand2,
  X,
} from 'lucide-react';
import {
  API_BASE_URL,
  ClipMeta,
  COLOR_FILTERS,
  CustomSubtitleStyleConfig,
  EditPlan,
  EditableCaption,
  MusicPreset,
  PLAYBACK_SPEEDS,
  PlaybackSpeed,
  ReviewCandidate,
  SUBTITLE_STYLES,
} from '@/lib/constants';
import { useStudioDraft } from './useStudioDraft';
import { CropPins, ratios, type Ratio } from './OutputOptions';
import SceneFraming from './SceneFraming';
import { emptyPlan, Framing, rebasePlan } from './editorTimeline';
import './editor.css';
import Remotion7TrackPanel from './Remotion/Remotion7TrackPanel';
import {
  editAndReRenderVideo,
  fetchClipEditorData,
  fetchMusicPresets,
  fetchVideoEditorData,
  polishCaptionsToHinglish,
  reRenderClip,
  renderSingleCandidate,
  uploadMusic,
  uploadThumbnail,
  VideoEditRenderResult,
  WaveformPoint,
} from '@/lib/studioApi';

// ── Types & Pure Timeline Helpers ───────────────────────────────────────────

export type TimelineEditorTarget =
  | { kind: 'clip'; jobId: string; clipIndex: number }
  | {
      kind: 'candidate';
      jobId: string;
      clipIndex: number;
      candidate: ReviewCandidate;
      onSaveCandidate: (updated: ReviewCandidate) => void;
    }
  | { kind: 'video'; videoId: string };

interface VideoTimelineEditorModalProps {
  isOpen: boolean;
  onClose: () => void;
  target: TimelineEditorTarget | null;
  onSaved?: (result: ClipMeta | VideoEditRenderResult | ReviewCandidate) => void;
}

interface EditorSnapshot {
  editPlan: EditPlan | null;
  titleSpeed: number;
  ratio: Ratio;
  split: {left:number;right:number};
  keepSegments: [number, number][];
  captions: EditableCaption[];
  hookText: string;
  title: string;
  subtitleStyle: string;
  customStyle: CustomSubtitleStyleConfig;
  applyCaptions: boolean;
  colorFilter: string;
  musicPreset: string;
  musicVolume: number;
  customMusicPath: string | null;
  uploadedMusicName: string | null;
  speed: PlaybackSpeed;
  reframeMode: Framing;
  cropOffsetX: number;
  endCardThumbnail: string | null;
  endCardThumbUrl: string | null;
  endCardDuration: number;
}

function fmtSec(sec: number): string {
  const s = Math.max(0, sec);
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  return `${mins}:${rem < 10 ? '0' : ''}${rem.toFixed(1)}`;
}

function getTotalRawDuration(segments: [number, number][]): number {
  return segments.reduce((acc, [s, e]) => acc + Math.max(0, e - s), 0);
}

function sourceToEditedTime(sourceT: number, segments: [number, number][]): number {
  let acc = 0;
  for (const [s, e] of segments) {
    if (sourceT <= s) return acc;
    if (sourceT <= e) return acc + (sourceT - s);
    acc += e - s;
  }
  return acc;
}

function editedToSourceTime(editedT: number, segments: [number, number][]): number {
  let rem = Math.max(0, editedT);
  for (const [s, e] of segments) {
    const len = Math.max(0, e - s);
    if (rem <= len) return s + rem;
    rem -= len;
  }
  return segments.length > 0 ? segments[segments.length - 1][1] : 0;
}

function subtractCutRange(
  segments: [number, number][],
  cutStart: number,
  cutEnd: number
): [number, number][] {
  const cs = Math.min(cutStart, cutEnd);
  const ce = Math.max(cutStart, cutEnd);
  if (ce - cs < 0.2) return segments;

  const out: [number, number][] = [];
  for (const [s, e] of segments) {
    if (ce <= s || cs >= e) {
      out.push([s, e]);
      continue;
    }
    if (cs > s + 0.35) {
      out.push([s, Number(cs.toFixed(2))]);
    }
    if (ce < e - 0.35) {
      out.push([Number(ce.toFixed(2)), e]);
    }
  }
  return out;
}

function isInsideSegments(t: number, segments: [number, number][]): number {
  for (let i = 0; i < segments.length; i++) {
    if (t >= segments[i][0] - 0.05 && t <= segments[i][1] + 0.05) {
      return i;
    }
  }
  return -1;
}

function getCssFilter(filterKey: string): string {
  switch (filterKey) {
    case 'vibrant':
      return 'saturate(1.32) contrast(1.1)';
    case 'warm':
      return 'sepia(0.22) saturate(1.18) brightness(1.03)';
    case 'cool':
      return 'hue-rotate(12deg) saturate(1.08) contrast(1.04)';
    case 'moody_bw':
      return 'grayscale(1) contrast(1.25) brightness(0.96)';
    case 'cinematic_vignette':
      return 'contrast(1.12) saturate(1.1) brightness(0.95)';
    default:
      return 'none';
  }
}

const DEFAULT_CUSTOM_STYLE: CustomSubtitleStyleConfig = {
  font_family: 'Arial',
  font_size: 72,
  primary_color: '#FFE600',
  secondary_color: '#FFFFFF',
  outline_color: '#000000',
  outline_width: 4,
  box_enabled: false,
  box_color: '#000000',
  box_opacity: 0.7,
  position: 'bottom',
  chunk_size: 4,
  glow_enabled: false,
  glow_color: '#00F0FF',
};

// ── Main Component ──────────────────────────────────────────────────────────

export default function VideoTimelineEditorModal(props: VideoTimelineEditorModalProps) {
  const {target} = props;
  if (!props.isOpen || !target) return null;
  const key = target.kind === 'video' ? 'video:' + target.videoId :
    target.kind + ':' + target.jobId + ':' + target.clipIndex;
  return <EditorSession key={key} {...props} draftKey={'clipstudio:editor:v2:' + key} />;
}

function EditorSession({
  draftKey,
  isOpen,
  onClose,
  target: initialTarget,
  onSaved,
}: VideoTimelineEditorModalProps & {draftKey: string}) {
  // A polling update to the parent must never reload an active edit.
  const [target] = useState(initialTarget);
  const [titleSpeed,setTitleSpeed]=useState(1);
  const [ratio,setRatio]=useState<Ratio>('9:16');
  const [split,setSplit]=useState({left:.25,right:.75});
  const [ready, setReady] = useState(false);
  const [search, setSearch] = useState('');
  const [replace, setReplace] = useState('');
  const [uploadingRoll, setUploadingRoll] = useState(false);

  const dialog = useRef<HTMLDialogElement>(null);
  const [redoStack, setRedoStack] = useState<EditorSnapshot[]>([]);
  useEffect(() => {
    const el = dialog.current;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    el?.showModal();
    return () => {
      el?.close();
      document.body.style.overflow = overflow;
    };
  }, []);
  // Loading & saving
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [reverting, setReverting] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  // Source media info
  const [sourceUrl, setSourceUrl] = useState<string>('');
  const [sourceDuration, setSourceDuration] = useState<number>(60);
  const [hasOriginalBackup, setHasOriginalBackup] = useState<boolean>(false);

  // Editable state
  const [keepSegments, setKeepSegments] = useState<[number, number][]>([[0, 30]]);
  const [selectedSegIdx, setSelectedSegIdx] = useState<number>(0);
  const [captions, setCaptions] = useState<EditableCaption[]>([]);
  const [hookText, setHookText] = useState<string>('');
  const [title, setTitle] = useState<string>('');
  const [subtitleStyle, setSubtitleStyle] = useState<string>('bold_karaoke_yellow');
  const [customStyle, setCustomStyle] = useState<CustomSubtitleStyleConfig>(DEFAULT_CUSTOM_STYLE);
  const [applyCaptions, setApplyCaptions] = useState<boolean>(true);
  const [colorFilter, setColorFilter] = useState<string>('none');
  const [musicPreset, setMusicPreset] = useState<string>('none');
  const [musicVolume, setMusicVolume] = useState<number>(0.15);
  const [customMusicPath, setCustomMusicPath] = useState<string | null>(null);
  const [uploadedMusicName, setUploadedMusicName] = useState<string | null>(null);
  const [uploadingMusic, setUploadingMusic] = useState<boolean>(false);
  const [speed, setSpeed] = useState<PlaybackSpeed>(1);
  const [reframeMode, setReframeMode] = useState<Framing>('auto');
  const [cropOffsetX, setCropOffsetX] = useState<number>(0.5);
  const [endCardThumbnail, setEndCardThumbnail] = useState<string | null>(null);
  const [endCardThumbUrl, setEndCardThumbUrl] = useState<string | null>(null);
  const [endCardDuration, setEndCardDuration] = useState<number>(5);
  const [uploadingThumb, setUploadingThumb] = useState<boolean>(false);
  const [renderingSingle, setRenderingSingle] = useState<boolean>(false);
  const [waveform, setWaveform] = useState<WaveformPoint[]>([]);
  const [silences, setSilences] = useState<[number, number][]>([]);
  const [editPlan, setEditPlan] = useState<EditPlan | null>(null);
  const [polishingHinglish, setPolishingHinglish] = useState<boolean>(false);

  // Undo stack
  const [undoStack, setUndoStack] = useState<EditorSnapshot[]>([]);

  // Presets & UI tabs
  const [musicPresets, setMusicPresets] = useState<MusicPreset[]>([]);
  const [rightTab, setRightTab] = useState<'captions' | 'layers' | 'style' | 'audio'>('captions');
  const [zoomMode, setZoomMode] = useState<'clip' | '2x' | '4x' | 'full'>('clip');
  const [markIn, setMarkIn] = useState<number | null>(null);
  const [markOut, setMarkOut] = useState<number | null>(null);
  const [lockedView, setLockedView] = useState<{ viewStart: number; viewEnd: number } | null>(null);

  // Video playback & scrubbing
  const videoRef = useRef<HTMLVideoElement>(null);
  const timelineRef = useRef<HTMLDivElement>(null);
  const [playing, setPlaying] = useState(false);
  const [muted, setMuted] = useState(false);
  const [sourceTime, setSourceTime] = useState(0);
  const [dragState, setDragState] = useState<
    | null
    | { type: 'playhead' }
    | { type: 'seg-start'; segIdx: number; snapshotTaken: boolean }
    | { type: 'seg-end'; segIdx: number; snapshotTaken: boolean }
  >(null);

  const takeSnapshot = useCallback((): EditorSnapshot => ({
    editPlan, titleSpeed, ratio, split, keepSegments, captions,
    hookText,
    title,
    subtitleStyle,
    customStyle: { ...customStyle },
    applyCaptions,
    colorFilter,
    musicPreset,
    musicVolume,
    customMusicPath,
    uploadedMusicName,
    speed,
    reframeMode,
    cropOffsetX,
    endCardThumbnail,
    endCardThumbUrl,
    endCardDuration,
  }), [
    editPlan, titleSpeed, ratio, split, keepSegments, captions, hookText, title, subtitleStyle, customStyle,
    applyCaptions, colorFilter, musicPreset, musicVolume, customMusicPath,
    uploadedMusicName, speed, reframeMode, cropOffsetX,
    endCardThumbnail, endCardThumbUrl, endCardDuration,
  ]);

  const pushUndo = useCallback(() => {
    const snap = takeSnapshot();
    setRedoStack([]);
    setUndoStack(prev => [...prev.slice(-24), snap]);
  }, [takeSnapshot]);

  const restore = useCallback((prev: EditorSnapshot) => {
    setEditPlan(prev.editPlan);
    setTitleSpeed(prev.titleSpeed||prev.speed||1);
    setRatio(prev.ratio||'9:16');
    setSplit(prev.split||{left:.25,right:.75});
    setSelectedSegIdx(0);
    setMarkIn(null);
    setMarkOut(null);
    setSourceTime(prev.keepSegments[0][0]);
    if (videoRef.current) videoRef.current.currentTime = prev.keepSegments[0][0];
    setKeepSegments(prev.keepSegments);
    setCaptions(prev.captions);
    setHookText(prev.hookText);
    setTitle(prev.title);
    setSubtitleStyle(prev.subtitleStyle);
    setCustomStyle(prev.customStyle);
    setApplyCaptions(prev.applyCaptions);
    setColorFilter(prev.colorFilter);
    setMusicPreset(prev.musicPreset);
    setMusicVolume(prev.musicVolume);
    setCustomMusicPath(prev.customMusicPath);
    setUploadedMusicName(prev.uploadedMusicName);
    setSpeed(prev.speed);
    setReframeMode(prev.reframeMode);
    setCropOffsetX(prev.cropOffsetX);
    setEndCardThumbnail(prev.endCardThumbnail);
    setEndCardThumbUrl(prev.endCardThumbUrl);
    setEndCardDuration(prev.endCardDuration);
  }, []);

  const handleUndo = useCallback(() => {
    if (!undoStack.length) return;
    setRedoStack(s => [...s, takeSnapshot()]);
    setUndoStack(s => s.slice(0, -1));
    restore(undoStack[undoStack.length - 1]);
  }, [restore, takeSnapshot, undoStack]);

  const handleRedo = useCallback(() => {
    if (!redoStack.length) return;
    setUndoStack(s => [...s, takeSnapshot()]);
    setRedoStack(s => s.slice(0, -1));
    restore(redoStack[redoStack.length - 1]);
  }, [restore, takeSnapshot, redoStack]);

  const draft=useStudioDraft(draftKey,ready?{source:new URL(sourceUrl,location.origin).pathname,draft:takeSnapshot()}:null,saved=>{
    const state=saved?.draft;
    if(saved?.source!==new URL(sourceUrl,location.origin).pathname||!state?.keepSegments?.length||
       !Array.isArray(state.captions)||!state.keepSegments.every(([s,e])=>s>=0&&s<e&&e<=sourceDuration+.1))return false;
    setUndoStack([takeSnapshot()]);
    restore(state);
    return true;
  });
  function clearDraft(){
    try{localStorage.removeItem(draftKey);}catch{}
    void draft.clear();
  }

  const effectivePlan = useMemo(() => {
    const plan = rebasePlan(editPlan || emptyPlan(keepSegments), keepSegments, titleSpeed, speed);
    return {
      ...plan,
      captions: {...plan.captions, style: subtitleStyle},
      music: {...plan.music, preset: musicPreset, volume: musicVolume},
      layers: {...plan.layers, captions: applyCaptions},
      clean_audio: {...plan.clean_audio, enabled: plan.layers.clean_audio}
    };
  }, [editPlan, keepSegments, titleSpeed, speed, subtitleStyle, musicPreset, musicVolume, applyCaptions]);

  function commitPlan(plan:EditPlan){
    setTitleSpeed(speed);
    setEditPlan(plan);
  }

  function selectMusic(preset: string, file?: string) {
    setMusicPreset(preset);
    commitPlan({...effectivePlan, music: {...effectivePlan.music, preset, file},
      layers: {...effectivePlan.layers, music: !!file || preset !== 'none'}});
  }

  // Load presets on mount
  useEffect(() => {
    if (!isOpen) return;
    fetchMusicPresets().then(setMusicPresets).catch(() => {});
  }, [isOpen]);

  // Load editor data when opened
  useEffect(() => {
    if (!isOpen || !target) return;

    let cancelled = false;

    const load = async () => {
      await Promise.resolve();
      if (cancelled) return;
      setLoading(true);
      setLoadError(null);
      setSaveError(null);
      setUndoStack([]);
      setPlaying(false);
      setZoomMode('clip');
      setMarkIn(null);
      setMarkOut(null);
      setLockedView(null);
      try {
        if (target.kind === 'clip' || target.kind === 'candidate') {
          const data = await fetchClipEditorData(
            target.jobId,
            target.clipIndex,
            target.kind === 'candidate'
          );
          if (cancelled) return;
          const c = target.kind === 'candidate' ? target.candidate : data.clip;
          const segs: [number, number][] = (c.keep_segments && c.keep_segments.length > 0)
            ? c.keep_segments.map(s => [Number(s[0]), Number(s[1])])
            : data.keep_segments.map(s => [Number(s[0]), Number(s[1])]);

          setSourceUrl(`${API_BASE_URL}${data.source_url}`);
          setSourceDuration(data.source_duration || Math.max(segs[segs.length - 1]?.[1] || 60, 60));
          setKeepSegments(segs);
          setSelectedSegIdx(0);
          setCaptions((c.custom_captions || data.captions || [])
            .filter(cap => cap.end > (segs[0]?.[0] || 0) - 5 && cap.start < (segs.at(-1)?.[1] || data.source_duration) + 5)
            .map(cap => ({ ...cap })));
          setHookText(c.hook_text || '');
          setTitle(c.title || '');
          setSubtitleStyle(c.subtitle_style || 'bold_karaoke_yellow');
          setCustomStyle({ ...DEFAULT_CUSTOM_STYLE, ...(c.custom_subtitle_style || {}) });
          setApplyCaptions((c.edit_plan || data.edit_plan)?.layers?.captions ?? true);
          setColorFilter(c.color_filter || 'none');
          setMusicPreset(c.music_preset || 'none');
          setMusicVolume(typeof c.music_volume === 'number' ? c.music_volume : 0.15);
          const track = 'custom_music_path' in c && c.custom_music_path || null;
          setCustomMusicPath(track);
          setUploadedMusicName(track?.split(/[/\\]/).pop() || null);
          setSpeed(((c.speed as PlaybackSpeed) || 1));
          setTitleSpeed(c.speed||1);
          setRatio(c.aspect_ratio||'9:16');
          setSplit({left:c.split_left_x??.25,right:c.split_right_x??.75});
          setReframeMode((c.reframe_mode as Framing) || 'auto');
          setCropOffsetX(typeof c.crop_offset_x === 'number' ? c.crop_offset_x : 0.5);
          const thumbPath = c.end_card_thumbnail || null;
          setEndCardThumbnail(thumbPath);
          setEndCardThumbUrl(
            thumbPath
              ? `${API_BASE_URL}/api/thumbnails/${thumbPath.split(/[/\\]/).pop()}`
              : null
          );
          setEndCardDuration(typeof c.end_card_duration === 'number' ? c.end_card_duration : 5);
          setWaveform(data.waveform || []);
          setSilences(data.silences || []);
          const loadedPlan = c.edit_plan || data.edit_plan;
          const isManual = target.kind === 'candidate' && !c.edit_plan && c.reason === 'Custom selection';
          setEditPlan(isManual ? emptyPlan(segs) : loadedPlan || null);
          setHasOriginalBackup(data.has_original_backup);
          setSourceTime(segs[0]?.[0] || 0);
        } else {
          const data = await fetchVideoEditorData(target.videoId);
          if (cancelled) return;
          const v = data.video;
          const segs: [number, number][] = data.keep_segments.map(s => [Number(s[0]), Number(s[1])]);

          setSourceUrl(`${API_BASE_URL}${data.source_url}`);
          setSourceDuration(data.source_duration || v.duration || 30);
          setKeepSegments(segs);
          setSelectedSegIdx(0);
          setCaptions((data.captions || []).map(cap => ({ ...cap })));
          setHookText(v.hook_text || '');
          setTitle(v.title || '');
          setSubtitleStyle(v.subtitle_style || 'bold_karaoke_yellow');
          setCustomStyle({ ...DEFAULT_CUSTOM_STYLE, ...(v.custom_subtitle_style || {}) });
          setApplyCaptions(Boolean(v.apply_captions));
          setColorFilter(v.color_filter || 'none');
          setMusicPreset(v.music_preset || 'none');
          setMusicVolume(typeof v.music_volume === 'number' ? v.music_volume : 0.15);
          setCustomMusicPath(null);
          setUploadedMusicName(null);
          setSpeed(((v.speed as PlaybackSpeed) || 1));
          setTitleSpeed(v.speed||1);
          setReframeMode('center');
          setCropOffsetX(0.5);
          const vThumb = v.end_card_thumbnail || null;
          setEndCardThumbnail(vThumb);
          setEndCardThumbUrl(
            vThumb ? `${API_BASE_URL}/api/thumbnails/${vThumb.split(/[/\\]/).pop()}` : null
          );
          setEndCardDuration(typeof v.end_card_duration === 'number' ? v.end_card_duration : 5);
          setWaveform(data.waveform || []);
          setSilences(data.silences || []);
          setEditPlan(data.edit_plan || null);
          setHasOriginalBackup(data.has_original_backup);
          setSourceTime(segs[0]?.[0] || 0);
        }
        if (!cancelled) setReady(true);
      } catch (err: unknown) {
        if (!cancelled) setLoadError(err instanceof Error ? err.message : 'Failed to load timeline editor.');
      } finally {
        if (!cancelled) setLoading(false);
      }
    };

    load();
    return () => {
      cancelled = true;
    };
  }, [isOpen, target]);

  // Sync video element speed & mute & initial seek
  useEffect(() => {
    if (videoRef.current) {
      videoRef.current.playbackRate = speed;
    }
  }, [speed]);

  useEffect(() => {
    if (videoRef.current) {
      videoRef.current.muted = muted;
    }
  }, [muted]);

  const seekVideoTo = useCallback((t: number) => {
    const clamped = Math.max(0, Math.min(sourceDuration || 9999, t));
    setSourceTime(clamped);
    if (videoRef.current) {
      videoRef.current.currentTime = clamped;
    }
  }, [sourceDuration]);

  // Multi-segment live playback skipper (skips deleted middle cuts in real time!)
  const handleTimeUpdate = () => {
    if (!videoRef.current) return;
    const t = videoRef.current.currentTime;
    setSourceTime(t);

    if (!playing || keepSegments.length === 0) return;

    // Find current or next segment
    for (let i = 0; i < keepSegments.length; i++) {
      const [s, e] = keepSegments[i];
      if (t < s - 0.08) {
        videoRef.current.currentTime = s;
        setSourceTime(s);
        return;
      }
      if (t >= s - 0.08 && t <= e) {
        return; // inside active segment
      }
      if (t > e && i < keepSegments.length - 1) {
        const nextStart = keepSegments[i + 1][0];
        if (t < nextStart - 0.08) {
          // Jump over deleted middle section!
          videoRef.current.currentTime = nextStart;
          setSourceTime(nextStart);
          return;
        }
      }
    }

    // Reached end of last segment
    const lastEnd = keepSegments[keepSegments.length - 1][1];
    if (t >= lastEnd - 0.05) {
      videoRef.current.pause();
      setPlaying(false);
      const firstStart = keepSegments[0][0];
      videoRef.current.currentTime = firstStart;
      setSourceTime(firstStart);
    }
  };

  const togglePlay = useCallback(() => {
    if (!videoRef.current) return;
    if (playing) {
      videoRef.current.pause();
      setPlaying(false);
    } else {
      const idx = isInsideSegments(videoRef.current.currentTime, keepSegments);
      if (idx === -1 && keepSegments.length > 0) {
        videoRef.current.currentTime = keepSegments[0][0];
      }
      videoRef.current.playbackRate = speed;
      videoRef.current.play().then(() => setPlaying(true)).catch(() => setPlaying(false));
    }
  }, [playing, keepSegments, speed]);

  // ── Timeline Cut & Segment Actions ───────────────────────────────────────

  const handleSplitAtPlayhead = useCallback(() => {
    const idx = keepSegments.findIndex(([s, e]) => sourceTime > s + 0.4 && sourceTime < e - 0.4);
    if (idx === -1) {
      setSaveError('Move the playhead inside a segment (at least 0.4s from edges) to split.');
      setTimeout(() => setSaveError(null), 2500);
      return;
    }
    pushUndo();
    const [s, e] = keepSegments[idx];
    const splitT = Number(sourceTime.toFixed(2));
    const next: [number, number][] = [
      ...keepSegments.slice(0, idx),
      [s, splitT],
      [splitT, e],
      ...keepSegments.slice(idx + 1),
    ];
    setKeepSegments(next);
    setSelectedSegIdx(idx + 1);
  }, [keepSegments, sourceTime, pushUndo]);

  const handleTrimLeftToPlayhead = useCallback(() => {
    const idx = keepSegments.findIndex(([s, e]) => sourceTime > s + 0.1 && sourceTime < e - 0.4);
    if (idx === -1) {
      setSaveError('Place playhead inside a segment (at least 0.4s before its end) to trim left.');
      setTimeout(() => setSaveError(null), 2500);
      return;
    }
    pushUndo();
    const t = Number(sourceTime.toFixed(2));
    setKeepSegments(prev => prev.map((seg, i) => (i === idx ? [t, seg[1]] : seg)));
    setSelectedSegIdx(idx);
  }, [keepSegments, sourceTime, pushUndo]);

  const handleTrimRightToPlayhead = useCallback(() => {
    const idx = keepSegments.findIndex(([s, e]) => sourceTime > s + 0.4 && sourceTime < e - 0.1);
    if (idx === -1) {
      setSaveError('Place playhead inside a segment (at least 0.4s after its start) to trim right.');
      setTimeout(() => setSaveError(null), 2500);
      return;
    }
    pushUndo();
    const t = Number(sourceTime.toFixed(2));
    setKeepSegments(prev => prev.map((seg, i) => (i === idx ? [seg[0], t] : seg)));
    setSelectedSegIdx(idx);
  }, [keepSegments, sourceTime, pushUndo]);

  const handleCutMarkedRange = () => {
    if (markIn === null || markOut === null) return;
    const cs = Math.min(markIn, markOut);
    const ce = Math.max(markIn, markOut);
    if (ce - cs < 0.25) {
      setSaveError('Marked cut range must be at least 0.25s long.');
      setTimeout(() => setSaveError(null), 2500);
      return;
    }
    const next = subtractCutRange(keepSegments, cs, ce);
    if (next.length === 0) {
      setSaveError('Cannot remove the entire clip — at least one segment must remain.');
      setTimeout(() => setSaveError(null), 2500);
      return;
    }
    pushUndo();
    setKeepSegments(next);
    setSelectedSegIdx(0);
    setMarkIn(null);
    setMarkOut(null);
    seekVideoTo(next[0][0]);
  };

  const handleDeleteSegment = useCallback((idx: number) => {
    if (keepSegments.length <= 1) {
      setSaveError('At least one video segment must remain.');
      setTimeout(() => setSaveError(null), 2500);
      return;
    }
    pushUndo();
    const next = keepSegments.filter((_, i) => i !== idx);
    setKeepSegments(next);
    const nextSel = Math.min(idx, next.length - 1);
    setSelectedSegIdx(nextSel);
    seekVideoTo(next[nextSel][0]);
  }, [keepSegments, pushUndo, seekVideoTo]);

  const handleAddCaptionAtPlayhead = () => {
    pushUndo();
    const capStart = Number(Math.max(0, sourceTime).toFixed(2));
    const capEnd = Number(Math.min(sourceDuration || capStart + 2.0, capStart + 2.0).toFixed(2));
    const newCap: EditableCaption = {
      id: `custom_${Date.now()}`,
      start: capStart,
      end: Math.max(capStart + 0.4, capEnd),
      text: 'New caption',
      enabled: true,
    };
    setCaptions(prev => [...prev, newCap].sort((a, b) => a.start - b.start));
    setApplyCaptions(true);
    setRightTab('captions');
  };

  const handleCutAtCaption = (cap: EditableCaption) => {
    const next = subtractCutRange(keepSegments, cap.start, cap.end);
    if (next.length === 0) {
      setSaveError('Cannot remove the entire clip.');
      setTimeout(() => setSaveError(null), 2500);
      return;
    }
    pushUndo();
    setKeepSegments(next);
    setSelectedSegIdx(0);
    setCaptions(prev => prev.map(c => (c.id === cap.id ? { ...c, enabled: false } : c)));
    seekVideoTo(next[0][0]);
  };

  const handleAutoCutSilences = () => {
    if (!silences || silences.length === 0) {
      setSaveError('No long pauses (>0.7s) detected in this clip.');
      setTimeout(() => setSaveError(null), 2500);
      return;
    }
    let next = keepSegments.map(s => [...s] as [number, number]);
    for (const [silS, silE] of silences) {
      const candidate = subtractCutRange(next, silS, silE);
      if (candidate.length > 0) next = candidate;
    }
    if (getTotalRawDuration(next) < 1.5) {
      setSaveError('Auto-cut skipped: remaining speech would be under 1.5s.');
      setTimeout(() => setSaveError(null), 2500);
      return;
    }
    pushUndo();
    setKeepSegments(next);
    setSelectedSegIdx(0);
  };

  const handlePolishHinglish = async () => {
    if (captions.length === 0) return;
    setPolishingHinglish(true);
    setSaveError(null);
    try {
      const polished = await polishCaptionsToHinglish(captions, title || '');
      pushUndo();
      setCaptions(polished);
    } catch (err: unknown) {
      setSaveError(err instanceof Error ? err.message : 'AI Hinglish conversion failed');
    } finally {
      setPolishingHinglish(false);
    }
  };

  const handleRestoreGap = (leftIdx: number) => {
    if (leftIdx < 0 || leftIdx >= keepSegments.length - 1) return;
    pushUndo();
    const merged: [number, number] = [keepSegments[leftIdx][0], keepSegments[leftIdx + 1][1]];
    const next: [number, number][] = [
      ...keepSegments.slice(0, leftIdx),
      merged,
      ...keepSegments.slice(leftIdx + 2),
    ];
    setKeepSegments(next);
    setSelectedSegIdx(leftIdx);
  };

  const nudgeSelectedEdge = (edge: 'start' | 'end', delta: number) => {
    const seg = keepSegments[selectedSegIdx];
    if (!seg) return;
    pushUndo();
    const minBound = selectedSegIdx > 0 ? keepSegments[selectedSegIdx - 1][1] + 0.05 : 0;
    const maxBound =
      selectedSegIdx < keepSegments.length - 1
        ? keepSegments[selectedSegIdx + 1][0] - 0.05
        : sourceDuration;

    const next = keepSegments.map((item, i) => {
      if (i !== selectedSegIdx) return item;
      if (edge === 'start') {
        const ns = Number(Math.max(minBound, Math.min(item[1] - 0.4, item[0] + delta)).toFixed(2));
        seekVideoTo(ns);
        return [ns, item[1]] as [number, number];
      } else {
        const ne = Number(Math.min(maxBound, Math.max(item[0] + 0.4, item[1] + delta)).toFixed(2));
        seekVideoTo(Math.max(item[0], ne - 0.5));
        return [item[0], ne] as [number, number];
      }
    });
    setKeepSegments(next);
  };

  // Viewport calculation for Timeline ruler (frozen during active drag so track doesn't jump)
  const { viewStart, viewEnd } = useMemo(() => {
    if (lockedView) return lockedView;
    const maxDur = Math.max(1, sourceDuration);
    if (zoomMode === 'full' || keepSegments.length === 0) {
      return { viewStart: 0, viewEnd: maxDur };
    }
    const minS = keepSegments[0][0];
    const maxE = keepSegments[keepSegments.length - 1][1];
    const clipSpan = Math.max(4, maxE - minS);

    if (zoomMode === '2x' || zoomMode === '4x') {
      const targetSpan = zoomMode === '4x' ? Math.max(5, clipSpan * 0.25) : Math.max(8, clipSpan * 0.5);
      const half = targetSpan / 2;
      const center = Math.max(minS, Math.min(maxE, sourceTime));
      const vs = Math.max(0, center - half);
      const ve = Math.min(maxDur, vs + targetSpan);
      return { viewStart: Math.max(0, ve - targetSpan), viewEnd: ve };
    }

    const pad = Math.max(8, clipSpan * 0.2);
    const vs = Math.max(0, minS - pad);
    const ve = Math.min(maxDur, maxE + pad);
    return { viewStart: vs, viewEnd: Math.max(vs + 2, ve) };
  }, [lockedView, zoomMode, keepSegments, sourceDuration, sourceTime]);

  const rulerTicks = useMemo(() => {
    const count = 8;
    const span = Math.max(0.5, viewEnd - viewStart);
    return Array.from({ length: count + 1 }, (_, i) => viewStart + (span * i) / count);
  }, [viewStart, viewEnd]);

  // Keyboard shortcuts for quick timeline editing
  useEffect(() => {
    if (!isOpen || loading || saving || reverting || renderingSingle || uploadingRoll || uploadingMusic || uploadingThumb || polishingHinglish) return;
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if ((e.metaKey || e.ctrlKey) && ['z', 'y'].includes(e.key.toLowerCase())) {
        e.preventDefault();
        if (e.shiftKey || e.key.toLowerCase() === 'y') handleRedo();
        else handleUndo();
        return;
      }
      if (tag === 'BUTTON' || (e.target as Element)?.closest('.cs-effects')) return;
      if (e.code === 'Space') {
        e.preventDefault();
        togglePlay();
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        seekVideoTo(sourceTime - (e.shiftKey ? 2 : 0.5));
      } else if (e.key === 'ArrowRight') {
        e.preventDefault();
        seekVideoTo(sourceTime + (e.shiftKey ? 2 : 0.5));
      } else if (e.key.toLowerCase() === 's') {
        e.preventDefault();
        handleSplitAtPlayhead();
      } else if (e.key === 'Delete' || e.key === 'Backspace') {
        if (keepSegments.length > 1) {
          e.preventDefault();
          handleDeleteSegment(selectedSegIdx);
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [
    isOpen, loading, togglePlay, seekVideoTo, sourceTime, handleUndo, handleRedo,
    saving, reverting, renderingSingle, uploadingRoll, uploadingMusic, uploadingThumb, polishingHinglish,
    handleSplitAtPlayhead, handleDeleteSegment, keepSegments.length, selectedSegIdx,
  ]);

  const timeToPct = useCallback(
    (t: number) => {
      const span = Math.max(0.1, viewEnd - viewStart);
      return Math.max(0, Math.min(100, ((t - viewStart) / span) * 100));
    },
    [viewStart, viewEnd]
  );

  const clientXToTime = useCallback(
    (clientX: number) => {
      if (!timelineRef.current) return viewStart;
      const rect = timelineRef.current.getBoundingClientRect();
      const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / Math.max(1, rect.width)));
      return Number((viewStart + ratio * (viewEnd - viewStart)).toFixed(2));
    },
    [viewStart, viewEnd]
  );

  // Pointer drag handler for timeline playhead and segment trim handles
  useEffect(() => {
    if (!dragState) return;

    const handleMove = (e: PointerEvent) => {
      const t = clientXToTime(e.clientX);
      if (dragState.type === 'playhead') {
        seekVideoTo(t);
      } else if (dragState.type === 'seg-start') {
        if (!dragState.snapshotTaken) {
          pushUndo();
          dragState.snapshotTaken = true;
        }
        const i = dragState.segIdx;
        setKeepSegments(prev => {
          const minB = i > 0 ? prev[i - 1][1] + 0.05 : 0;
          return prev.map((seg, idx) =>
            idx === i ? [Number(Math.max(minB, Math.min(seg[1] - 0.4, t)).toFixed(2)), seg[1]] : seg
          );
        });
        seekVideoTo(t);
      } else if (dragState.type === 'seg-end') {
        if (!dragState.snapshotTaken) {
          pushUndo();
          dragState.snapshotTaken = true;
        }
        const i = dragState.segIdx;
        setKeepSegments(prev => {
          const maxB = i < prev.length - 1 ? prev[i + 1][0] - 0.05 : sourceDuration;
          return prev.map((seg, idx) =>
            idx === i ? [seg[0], Number(Math.min(maxB, Math.max(seg[0] + 0.4, t)).toFixed(2))] : seg
          );
        });
        seekVideoTo(t);
      }
    };

    const handleUp = () => {
      setDragState(null);
      setLockedView(null);
    };
    window.addEventListener('pointermove', handleMove);
    window.addEventListener('pointerup', handleUp);
    return () => {
      window.removeEventListener('pointermove', handleMove);
      window.removeEventListener('pointerup', handleUp);
    };
  }, [dragState, clientXToTime, seekVideoTo, pushUndo, sourceDuration]);

  // Active caption & hook for live preview overlay
  const editedTime = useMemo(
    () => sourceToEditedTime(sourceTime, keepSegments),
    [sourceTime, keepSegments]
  );
  const totalRawDuration = useMemo(() => getTotalRawDuration(keepSegments), [keepSegments]);
  const finalDuration = useMemo(() => totalRawDuration / speed, [totalRawDuration, speed]);

  const activePreviewCaption = useMemo(() => {
    if (!applyCaptions) return null;
    return captions.find(
      c => c.enabled && sourceTime >= c.start - 0.05 && sourceTime <= c.end + 0.05
    );
  }, [applyCaptions, captions, sourceTime]);

  // ── Music Upload ─────────────────────────────────────────────────────────

  const handleMusicUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingMusic(true);
    try {
      const res = await uploadMusic(file);
      pushUndo();
      setCustomMusicPath(res.music_path);
      setUploadedMusicName(res.filename);
      selectMusic('custom', res.filename);
    } catch (err: unknown) {
      setSaveError(err instanceof Error ? err.message : 'Music upload failed');
    } finally {
      setUploadingMusic(false);
    }
  };

  const handleThumbUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingThumb(true);
    try {
      const res = await uploadThumbnail(file);
      pushUndo();
      setEndCardThumbnail(res.thumbnail_path);
      setEndCardThumbUrl(`${API_BASE_URL}${res.thumbnail_url}`);
    } catch (err: unknown) {
      setSaveError(err instanceof Error ? err.message : 'Thumbnail upload failed');
    } finally {
      setUploadingThumb(false);
    }
  };

  // ── Save / Render & Revert ───────────────────────────────────────────────

  const handleSaveAndRender = async (renderCandidateNow = false) => {
    if (!target || keepSegments.length === 0) return;
    if(effectivePlan.layers.titles!==false&&effectivePlan.title_fx?.some(t=>t.start>=finalDuration)){
      setSaveError('Move the title into the finished clip or disable Titles in Layers.');return;
    }
    if (renderCandidateNow) {
      setRenderingSingle(true);
    } else {
      setSaving(true);
    }
    setSaveError(null);
    try {
      const firstS = keepSegments[0][0];
      const lastE = keepSegments[keepSegments.length - 1][1];

      if (target.kind === 'candidate') {
        const updated: ReviewCandidate = {
          ...target.candidate,
          start: firstS,
          end: lastE,
          keep_segments: keepSegments,
          duration: Number(finalDuration.toFixed(1)),
          hook_text: hookText,
          title: title.trim() || target.candidate.title,
          subtitle_style: subtitleStyle,
          custom_subtitle_style: customStyle,
          custom_captions: captions,
          color_filter: colorFilter,
          music_preset: musicPreset,
          music_volume: musicVolume,
          speed,
          aspect_ratio:ratio, split_left_x:split.left, split_right_x:split.right,
          reframe_mode: reframeMode,
          crop_offset_x: cropOffsetX,
          end_card_thumbnail: endCardThumbnail || "",
          end_card_duration: endCardDuration,
          rendered_clip_url: undefined,
          custom_music_path: customMusicPath || "",
          edit_plan: effectivePlan,
        };
        if (renderCandidateNow) {
          const renderedClip = await renderSingleCandidate(target.jobId, target.clipIndex, updated);
          const withRender: ReviewCandidate = {
            ...updated,
            ...renderedClip,
            clip_index:updated.clip_index,
            rendered_clip_url: renderedClip.download_url,
            rendered_updated_at: renderedClip.updated_at || Date.now(),
          };
          target.onSaveCandidate(withRender);
          onSaved?.(withRender);
        } else {
          target.onSaveCandidate(updated);
          onSaved?.(updated);
        }
        clearDraft();
        onClose();
        return;
      }

      if (target.kind === 'clip') {
        const updatedClip = await reRenderClip(target.jobId, target.clipIndex, {
          keep_segments: keepSegments,
          start: firstS,
          end: lastE,
          hook_text: hookText,
          title: title.trim() || undefined,
          subtitle_style: subtitleStyle,
          custom_subtitle_style: customStyle,
          custom_captions: captions,
          color_filter: colorFilter,
          music_preset: musicPreset,
          music_volume: musicVolume,
          custom_music_path: customMusicPath || "",
          speed,
          aspect_ratio:ratio, split_left_x:split.left, split_right_x:split.right,
          reframe_mode: reframeMode,
          crop_offset_x: cropOffsetX,
          end_card_thumbnail: endCardThumbnail ?? '',
          end_card_duration: endCardDuration,
          edit_plan: effectivePlan,
        });
        onSaved?.({ ...updatedClip, updated_at: Date.now() });
        clearDraft();
        onClose();
        return;
      }

      if (target.kind === 'video') {
        const res = await editAndReRenderVideo(target.videoId, {
          keep_segments: keepSegments,
          start: firstS,
          end: lastE,
          title: title.trim() || undefined,
          hook_text: hookText,
          subtitle_style: subtitleStyle,
          custom_subtitle_style: customStyle,
          custom_captions: captions,
          apply_captions: applyCaptions,
          color_filter: colorFilter,
          music_preset: musicPreset,
          music_volume: musicVolume,
          custom_music_path: customMusicPath || "",
          speed,
          end_card_thumbnail: endCardThumbnail ?? '',
          end_card_duration: endCardDuration,
          edit_plan: effectivePlan,
        });
        onSaved?.(res);
        clearDraft();
        onClose();
      }
    } catch (err: unknown) {
      setSaveError(err instanceof Error ? err.message : 'Render failed');
    } finally {
      setSaving(false);
      setRenderingSingle(false);
    }
  };

  const handleRevertToOriginal = async () => {
    if (!target || target.kind === 'candidate') return;
    setReverting(true);
    setSaveError(null);
    try {
      if (target.kind === 'clip') {
        const restored = await reRenderClip(target.jobId, target.clipIndex, {
          reset_to_original: true,
        });
        onSaved?.({ ...restored, updated_at: Date.now() });
        clearDraft();
        onClose();
      } else if (target.kind === 'video') {
        const restored = await editAndReRenderVideo(target.videoId, {
          reset_to_original: true,
        });
        onSaved?.(restored);
        clearDraft();
        onClose();
      }
    } catch (err: unknown) {
      setSaveError(err instanceof Error ? err.message : 'Failed to revert to original');
    } finally {
      setReverting(false);
    }
  };

  if (!isOpen || !target) return null;
  const pending = saving || renderingSingle || reverting || uploadingThumb || uploadingMusic || uploadingRoll || polishingHinglish;
  const match = (cap: EditableCaption) => cap.text.toLocaleLowerCase().includes(search.toLocaleLowerCase());
  const matches = search ? captions.filter(match) : [];

  return (
    <dialog ref={dialog} className="cs-dialog cs-themed" aria-label="Clip editor"
      onCancel={e => { e.preventDefault(); if (!pending) onClose(); }}>
      <div className="bg-zinc-950 border border-zinc-800 rounded-2xl w-full max-w-6xl h-[94vh] flex flex-col shadow-2xl overflow-hidden">
        {/* ── Top Bar ── */}
        <div className="px-4 py-3 border-b border-zinc-800 bg-zinc-900/70 flex flex-wrap items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-xl bg-gradient-to-tr from-purple-600 to-pink-500 flex items-center justify-center">
              <Scissors className="w-4 h-4 text-white" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                Clip editor
                <span className="text-[11px] font-mono bg-zinc-800 text-purple-300 px-2 py-0.5 rounded-md border border-zinc-700">
                  {finalDuration.toFixed(1)}s ({keepSegments.length} seg{keepSegments.length > 1 ? 's' : ''})
                </span>
              </h3>
              <p className="text-[11px] text-zinc-400">
                {draft.status||'Ready'} · {fmtSec(sourceTime)} in source
              </p>
              {draft.controls}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleUndo}
              disabled={!undoStack.length || pending}
              className="flex items-center gap-1.5 text-xs font-medium bg-zinc-800 hover:bg-zinc-700 text-zinc-200 px-3 py-1.5 rounded-lg disabled:opacity-40 transition-colors"
              title="Undo last edit"
            >
              <Undo2 className="w-3.5 h-3.5" /> Undo {undoStack.length > 0 ? `(${undoStack.length})` : ''}
            </button>

            <button type="button" className="cs-btn" onClick={handleRedo} disabled={!redoStack.length || pending}
              title="Redo last edit"><Redo2 size={14}/> Redo</button>

            {target.kind !== 'candidate' && hasOriginalBackup && (
              <button
                type="button"
                onClick={handleRevertToOriginal}
                disabled={pending}
                className="flex items-center gap-1.5 text-xs font-medium bg-amber-950/50 hover:bg-amber-900/60 text-amber-300 border border-amber-700/50 px-3 py-1.5 rounded-lg disabled:opacity-40 transition-colors"
                title="Restore original unedited version"
              >
                {reverting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <History className="w-3.5 h-3.5" />}
                Revert Original
              </button>
            )}

            {target.kind === 'candidate' ? (
              <>
                <button
                  type="button"
                  onClick={() => handleSaveAndRender(false)}
                  disabled={!ready || pending}
                  className="flex items-center gap-1.5 text-xs font-semibold bg-zinc-800 hover:bg-zinc-700 text-white px-3.5 py-2 rounded-lg border border-zinc-700 disabled:opacity-50 transition-all"
                >
                  {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}
                  Save edits
                </button>
                <button
                  type="button"
                  onClick={() => handleSaveAndRender(true)}
                  disabled={!ready || pending}
                  className="flex items-center gap-1.5 text-xs font-bold bg-gradient-to-r from-purple-600 to-pink-600 hover:from-purple-500 hover:to-pink-500 text-white px-4 py-2 rounded-lg shadow-lg shadow-purple-500/20 disabled:opacity-50 transition-all"
                >
                  {renderingSingle ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" /> Rendering Clip...
                    </>
                  ) : (
                    <>
                      <Sparkles className="w-3.5 h-3.5" /> Save & preview
                    </>
                  )}
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={() => handleSaveAndRender(false)}
                disabled={!ready || pending}
                className="flex items-center gap-1.5 text-xs font-bold bg-gradient-to-r from-purple-600 to-pink-600 hover:from-purple-500 hover:to-pink-500 text-white px-4 py-2 rounded-lg shadow-lg shadow-purple-500/20 disabled:opacity-50 transition-all"
              >
                {saving ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" /> Rendering...
                  </>
                ) : (
                  <>
                    <Check className="w-3.5 h-3.5" /> Render changes
                  </>
                )}
              </button>
            )}

            <button
              type="button"
              onClick={onClose}
              aria-label="Close editor"
              disabled={pending}
              className="p-1.5 text-zinc-400 hover:text-white rounded-lg hover:bg-zinc-800 transition-colors"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {!!ready&&effectivePlan.layers.titles!==false&&(editPlan?.title_fx?.length??0)>(effectivePlan.title_fx?.length??0)&&(
          <div className="flex flex-wrap justify-between gap-2 bg-zinc-900 text-xs text-amber-300 p-3">
            A cut removed one or more titles. They will be skipped unless restored.
            <button type="button" className="underline" onClick={()=>{
              pushUndo();
              commitPlan({...effectivePlan,title_fx:editPlan?.title_fx?.map(t=>({...t,start:Math.min(t.start,Math.max(0,finalDuration-t.seconds))}))});
            }}>Move inside clip</button>
          </div>
        )}
        {saveError && (
          <div className="px-4 py-2 bg-red-950/60 border-b border-red-800/60 text-red-200 text-xs flex items-center justify-between">
            <span>{saveError}</span>
            <button onClick={() => setSaveError(null)} className="text-red-300 hover:text-white">
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {/* ── Main Content: Preview + Right Sidebar ── */}
        {loading ? (
          <div className="flex-1 flex flex-col items-center justify-center gap-3 text-zinc-400">
            <Loader2 className="w-8 h-8 animate-spin text-purple-400" />
            <p className="text-sm">Loading timeline & transcript captions...</p>
          </div>
        ) : loadError ? (
          <div className="flex-1 flex flex-col items-center justify-center gap-3 text-red-400 p-6 text-center">
            <p className="text-sm font-semibold">{loadError}</p>
            <button
              onClick={onClose}
              className="px-4 py-2 rounded-xl bg-zinc-800 text-zinc-200 text-xs font-semibold hover:bg-zinc-700"
            >
              Close
            </button>
          </div>
        ) : (
          <>
            <div inert={pending} className="cs-edit-grid flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-12 overflow-hidden">
              {/* ── Center/Left: 9:16 Live Preview ── */}
              <div className="lg:col-span-6 bg-zinc-950 flex flex-col items-center justify-center p-3 relative border-b lg:border-b-0 lg:border-r border-zinc-800 min-h-0">
                <div style={{aspectRatio:ratio.replace(':','/')}} className="relative h-full max-w-full max-h-[420px] bg-black rounded-2xl overflow-hidden border border-zinc-800 shadow-2xl flex items-center justify-center">
                  {sourceUrl && (
                    <video
                      ref={videoRef}
                      src={sourceUrl}
                      onTimeUpdate={handleTimeUpdate}
                      onLoadedMetadata={() => {
                        if (videoRef.current) {
                          videoRef.current.currentTime = keepSegments[0]?.[0] || 0;
                          videoRef.current.playbackRate = speed;
                        }
                      }}
                      playsInline
                      className="w-full h-full object-cover transition-all duration-300"
                      style={{
                        filter: `${getCssFilter(colorFilter) === 'none' ? '' : getCssFilter(colorFilter)} ${
                          endCardThumbUrl && editedTime >= Math.max(0, totalRawDuration - endCardDuration * speed)
                            ? 'blur(1.2px) brightness(0.92)'
                            : ''
                        }`.trim() || 'none',
                        objectFit: ['screen','fit','split'].includes(reframeMode)?'contain':'cover',
                        objectPosition:
                          reframeMode === 'manual' ? `${cropOffsetX * 100}% center` : '50% center',
                      }}
                    />
                  )}

                  {/* Subtle ~10% Black Background Dim during End-Card */}
                  {endCardThumbUrl && editedTime >= Math.max(0, totalRawDuration - endCardDuration * speed) && (
                    <div className="absolute inset-0 bg-black/10 pointer-events-none transition-opacity duration-300" />
                  )}

                  {/* Live End-Card Promo Thumbnail Preview (Lower ~65% position, Last N seconds) */}
                  {endCardThumbUrl && editedTime >= Math.max(0, totalRawDuration - endCardDuration * speed) && (
                    <div className="absolute top-[65%] -translate-y-1/2 inset-x-0 flex justify-center pointer-events-none animate-in fade-in zoom-in-95 duration-300">
                      <img
                        src={endCardThumbUrl}
                        alt="End-card promo thumbnail"
                        className="w-[82%] rounded-2xl border border-white/60 shadow-[0_22px_50px_rgba(0,0,0,0.9)] object-cover"
                      />
                    </div>
                  )}

                  {/* Live Caption Overlay */}
                  {activePreviewCaption && (
                    <div
                      className={`absolute inset-x-3 flex justify-center pointer-events-none ${
                        customStyle.position === 'top'
                          ? 'top-16'
                          : customStyle.position === 'center'
                          ? 'top-1/2 -translate-y-1/2'
                          : 'bottom-10'
                      }`}
                    >
                      <span
                        className="px-2.5 py-1 rounded-lg font-black text-center leading-tight uppercase"
                        style={{
                          color: customStyle.glow_enabled ? '#FFFFFF' : (customStyle.primary_color || '#FFE600'),
                          fontSize: `${Math.max(12, Math.round((customStyle.font_size || 72) * 0.24))}px`,
                          backgroundColor: customStyle.box_enabled
                            ? `rgba(0,0,0,${customStyle.box_opacity ?? 0.7})`
                            : 'transparent',
                          textShadow: customStyle.glow_enabled
                            ? `0 0 8px ${customStyle.glow_color || '#00F0FF'}, 0 0 18px ${customStyle.glow_color || '#00F0FF'}, 0 2px 4px rgba(0,0,0,0.95)`
                            : '0 2px 4px rgba(0,0,0,0.95)',
                        }}
                      >
                        {activePreviewCaption.text}
                      </span>
                    </div>
                  )}

                  {/* Playhead Badge */}
                  <div className="absolute top-2.5 left-2.5 bg-black/70 px-2 py-0.5 rounded-md text-[10px] font-mono text-zinc-200 border border-white/10">
                    Src {fmtSec(sourceTime)} • Clip {fmtSec(editedTime)}
                  </div>
                </div>

                {/* Edited Clip Duration Scrubber Bar (Play with Full Duration) */}
                <div className="mt-2.5 w-full max-w-[360px] space-y-1">
                  <div className="flex items-center justify-between text-[10px] font-mono text-zinc-400 px-0.5">
                    <span className="text-purple-300 font-bold">{fmtSec(editedTime / speed)}</span>
                    {endCardThumbUrl && (
                      <button
                        type="button"
                        onClick={() =>
                          seekVideoTo(
                            editedToSourceTime(
                              Math.max(0, totalRawDuration - endCardDuration + 0.2),
                              keepSegments
                            )
                          )
                        }
                        className="text-[10px] text-amber-300 hover:text-amber-200 underline"
                        title="Jump to End-Card preview"
                      >
                        Jump to Last {endCardDuration}s
                      </button>
                    )}
                    <span>{fmtSec(finalDuration)}</span>
                  </div>
                  <div className="relative h-4 flex items-center">
                    <div className="w-full h-1.5 bg-zinc-800 rounded-full overflow-hidden relative">
                      <div
                        className="h-full bg-gradient-to-r from-purple-500 to-pink-500"
                        style={{
                          width: `${Math.min(100, (editedTime / Math.max(0.1, totalRawDuration)) * 100)}%`,
                        }}
                      />
                      {endCardThumbUrl && totalRawDuration > 0 && (
                        <div
                          className="absolute inset-y-0 right-0 bg-amber-400/50"
                          style={{
                            width: `${Math.min(100, (endCardDuration * speed / totalRawDuration) * 100)}%`,
                          }}
                          title={`End-Card Promo (${endCardDuration}s)`}
                        />
                      )}
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={Math.max(0.1, totalRawDuration)}
                      step={0.05}
                      value={Math.min(totalRawDuration, editedTime)}
                      onChange={e => {
                        const targetEdited = parseFloat(e.target.value);
                        seekVideoTo(editedToSourceTime(targetEdited, keepSegments));
                      }}
                      className="absolute inset-0 w-full opacity-0 cursor-pointer"
                      aria-label="Scrub edited clip duration"
                    />
                  </div>
                </div>

                {/* Transport & Quick Cut Bar */}
                <div className="mt-1.5 flex flex-wrap items-center justify-center gap-1.5 bg-zinc-900 border border-zinc-800 rounded-xl px-2.5 py-1.5">
                  <button
                    type="button"
                    onClick={() => seekVideoTo(sourceTime - 1)}
                    className="text-[11px] font-mono text-zinc-400 hover:text-white px-1.5 py-1 rounded hover:bg-zinc-800"
                    title="Back 1s (Left Arrow = -0.5s)"
                  >
                    -1s
                  </button>
                  <button
                    type="button"
                    onClick={togglePlay}
                    className="w-8 h-8 rounded-lg bg-purple-600 hover:bg-purple-500 text-white flex items-center justify-center transition-colors"
                    title="Play / Pause (Space)"
                  >
                    {playing ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4 ml-0.5" />}
                  </button>
                  <button
                    type="button"
                    onClick={() => seekVideoTo(sourceTime + 1)}
                    className="text-[11px] font-mono text-zinc-400 hover:text-white px-1.5 py-1 rounded hover:bg-zinc-800"
                    title="Forward 1s (Right Arrow = +0.5s)"
                  >
                    +1s
                  </button>
                  <div className="h-4 w-px bg-zinc-800 mx-0.5" />
                  <button
                    type="button"
                    onClick={handleTrimLeftToPlayhead}
                    className="text-[11px] font-semibold text-zinc-200 hover:text-white bg-zinc-800 hover:bg-zinc-700 px-2 py-1 rounded-lg transition-colors"
                    title="Cut everything before playhead in current segment"
                  >
                    ⇤ Trim Left
                  </button>
                  <button
                    type="button"
                    onClick={handleSplitAtPlayhead}
                    className="flex items-center gap-1 text-[11px] font-semibold text-amber-300 hover:text-amber-200 bg-amber-950/40 hover:bg-amber-900/50 border border-amber-800/40 px-2.5 py-1 rounded-lg transition-colors"
                    title="Split segment at current playhead (Shortcut: S)"
                  >
                    <Scissors className="w-3.5 h-3.5" /> Split (S)
                  </button>
                  <button
                    type="button"
                    onClick={handleTrimRightToPlayhead}
                    className="text-[11px] font-semibold text-zinc-200 hover:text-white bg-zinc-800 hover:bg-zinc-700 px-2 py-1 rounded-lg transition-colors"
                    title="Cut everything after playhead in current segment"
                  >
                    Trim Right ⇥
                  </button>
                  <button
                    type="button"
                    onClick={() => setMuted(m => !m)}
                    className="p-1.5 text-zinc-400 hover:text-white rounded-lg hover:bg-zinc-800"
                  >
                    {muted ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              {/* ── Right Panel: Tabbed Customizer ── */}
              <div className="lg:col-span-6 flex flex-col min-h-0 bg-zinc-900/40">
                <div className="flex border-b border-zinc-800 px-3 pt-2 gap-1 shrink-0">
                  {[
                    { id: 'captions' as const, label: 'Transcript', icon: Type },
                    { id: 'layers' as const, label: 'Effects', icon: Layers },
                    { id: 'style' as const, label: 'Style', icon: Sparkles },
                    { id: 'audio' as const, label: 'Audio & crop', icon: Sliders },
                  ].map(tab => {
                    const Icon = tab.icon;
                    return (
                      <button
                        key={tab.id}
                        type="button"
                        disabled={pending}
                        onClick={() => {
                          if (tab.id === 'layers') { videoRef.current?.pause(); setPlaying(false); }
                          setRightTab(tab.id);
                        }}
                        className={`flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-t-xl border-b-2 transition-colors ${
                          rightTab === tab.id
                            ? 'border-purple-500 text-white bg-zinc-900'
                            : 'border-transparent text-zinc-400 hover:text-zinc-200'
                        }`}
                      >
                        <Icon className="w-3.5 h-3.5" />
                        {tab.label}
                      </button>
                    );
                  })}
                </div>

                <div className="flex-1 overflow-y-auto p-4 space-y-4">
                  {/* TAB 1: CAPTIONS */}
                  {rightTab === 'layers' && (
                    <Remotion7TrackPanel
                      sourceUrl={sourceUrl}
                      keepSegments={keepSegments}
                      captions={captions}
                      editPlan={effectivePlan}
                      customStyle={customStyle}
                      reframeMode={reframeMode}
                      cropOffsetX={cropOffsetX}
                      ratio={ratio}
                      split={split}
                      onUploadState={setUploadingRoll}
                      onChangeEditPlan={(nextPlan) => {
                        pushUndo();
                        commitPlan(nextPlan);
                        setApplyCaptions(nextPlan.layers.captions);
                      }}
                      subtitleStyle={subtitleStyle}
                      colorFilter={colorFilter}
                      speed={speed}
                    />
                  )}

                  {rightTab === 'captions' && (
                    <div className="space-y-3">
                      <label className="flex items-center justify-between bg-zinc-900 border border-zinc-800 rounded-xl p-3 cursor-pointer">
                          <div>
                            <p className="text-xs font-bold text-white">Show captions on video</p>
                            <p className="text-[11px] text-zinc-400">
                              Switch off if your source already includes subtitles.
                            </p>
                          </div>
                          <input
                            type="checkbox"
                            checked={applyCaptions}
                            onChange={e => {
                              pushUndo();
                              setApplyCaptions(e.target.checked);
                            }}
                            className="w-4 h-4 accent-purple-500"
                          />
                        </label>

                      {/* Caption Action Toolbar: Add at Playhead + AI Hinglish Polish */}
                      <div className="flex flex-wrap items-center justify-between gap-2 bg-zinc-900 border border-zinc-800 rounded-xl p-2.5">
                        <button
                          type="button"
                          onClick={handleAddCaptionAtPlayhead}
                          className="flex items-center gap-1.5 text-xs font-bold bg-purple-600 hover:bg-purple-500 text-white px-3 py-1.5 rounded-lg transition-colors"
                        >
                          <Plus className="w-3.5 h-3.5" /> Add Caption at {fmtSec(sourceTime)}
                        </button>

                        <button
                          type="button"
                          onClick={handlePolishHinglish}
                          disabled={polishingHinglish || captions.length === 0}
                          className="flex items-center gap-1.5 text-xs font-bold bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 border border-amber-500/40 px-3 py-1.5 rounded-lg transition-colors disabled:opacity-40"
                          title="Convert Hindi / rough speech into clean Romanized Hinglish captions"
                        >
                          {polishingHinglish ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Wand2 className="w-3.5 h-3.5" />}
                          {polishingHinglish ? 'Fixing...' : 'Convert to Hinglish'}
                        </button>
                      </div>

                      {captions.length === 0 ? (
                        <div className="text-center py-8 text-xs text-zinc-500 bg-zinc-900/50 rounded-xl border border-zinc-800 space-y-2">
                          <p>No transcript captions found for this range.</p>
                          <p className="text-[11px] text-zinc-400">Click &quot;Add Caption&quot; above to insert custom captions at any timestamp.</p>
                        </div>
                      ) : (
                        <div className="space-y-2">
                          <p className="text-[11px] text-zinc-400">
                            Jump, edit text, adjust start/end timing, or click scissors to cut that sentence out of the video.
                          </p>
                          <div className="cs-row cs-search">
                            <input type="search" aria-label="Find transcript text" placeholder="Find in transcript"
                              value={search} onChange={e => setSearch(e.target.value)}/>
                            <input aria-label="Replacement text" placeholder="Replace with"
                              value={replace} onChange={e => setReplace(e.target.value)}/>
                            <button className="cs-btn" disabled={!matches.length} onClick={() => {
                              pushUndo();
                              const pattern = new RegExp(search.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi');
                              setCaptions(prev => prev.map(cap => match(cap) ?
                                {...cap, words: undefined, text: cap.text.replace(pattern, () => replace)} : cap));
                              setSearch('');
                            }}>Replace all{search && ' (' + matches.length + ')'}</button>
                          </div>
                          {captions.map((cap, idx) => {
                            if (search && !match(cap)) return null;
                            const inKeep = isInsideSegments((cap.start + cap.end) / 2, keepSegments) !== -1;
                            const isCurrent = sourceTime >= cap.start && sourceTime <= cap.end;
                            return (
                              <div
                                key={cap.id || idx}
                                className={`space-y-1.5 p-2.5 rounded-xl border transition-all ${
                                  isCurrent
                                    ? 'border-purple-500 bg-purple-950/30'
                                    : inKeep
                                    ? 'border-zinc-800 bg-zinc-900/80'
                                    : 'border-zinc-800/50 bg-zinc-950/60 opacity-45'
                                }`}
                              >
                                <div className="flex items-center gap-2">
                                  <button
                                    type="button"
                                    onClick={() => seekVideoTo(cap.start)}
                                    className="text-[10px] font-mono bg-zinc-800 hover:bg-purple-600 text-zinc-300 hover:text-white px-2 py-1 rounded-md shrink-0 transition-colors"
                                    title="Jump playhead here"
                                  >
                                    {fmtSec(cap.start)}–{fmtSec(cap.end)}
                                  </button>
                                  <input
                                    type="text"
                                    aria-label={'Caption at ' + fmtSec(cap.start)}
                                    value={cap.text}
                                    onChange={e => {
                                      const val = e.target.value;
                                      setCaptions(prev =>
                                        prev.map((item, cIdx) =>
                                          cIdx === idx ? { ...item, words: undefined, text: val } : item
                                        )
                                      );
                                    }}
                                    onFocus={() => pushUndo()}
                                    disabled={!cap.enabled}
                                    className="flex-1 bg-zinc-950 border border-zinc-800 focus:border-purple-500 rounded-lg px-2.5 py-1.5 text-xs text-zinc-100 focus:outline-none disabled:opacity-40"
                                  />
                                  <button
                                    type="button"
                                    onClick={() => handleCutAtCaption(cap)}
                                    className="p-1.5 rounded-lg text-zinc-400 hover:text-rose-300 hover:bg-rose-950/40 transition-colors shrink-0"
                                    title="Cut this caption's time range out of video"
                                  >
                                    <Scissors className="w-3.5 h-3.5" />
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      pushUndo();
                                      setCaptions(prev =>
                                        prev.map((item, cIdx) =>
                                          cIdx === idx ? { ...item, enabled: !item.enabled } : item
                                        )
                                      );
                                    }}
                                    className={`p-1.5 rounded-lg transition-colors shrink-0 ${
                                      cap.enabled
                                        ? 'text-zinc-400 hover:text-white hover:bg-zinc-800'
                                        : 'text-red-400 bg-red-950/40'
                                    }`}
                                    title={cap.enabled ? 'Hide this caption line' : 'Show this caption line'}
                                  >
                                    {cap.enabled ? <Eye className="w-3.5 h-3.5" /> : <EyeOff className="w-3.5 h-3.5" />}
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      pushUndo();
                                      setCaptions(prev => prev.filter((_, cIdx) => cIdx !== idx));
                                    }}
                                    className="p-1.5 rounded-lg text-zinc-500 hover:text-rose-400 hover:bg-zinc-800 transition-colors shrink-0"
                                    title="Delete caption block"
                                  >
                                    <Trash2 className="w-3.5 h-3.5" />
                                  </button>
                                </div>

                                {/* Timing Fine-Tune Steppers */}
                                <div className="flex items-center justify-between text-[10px] text-zinc-500 font-mono px-0.5">
                                  <div className="flex items-center gap-1">
                                    <span>Start:</span>
                                    <button
                                      type="button"
                                      onClick={() => {
                                        pushUndo();
                                        setCaptions(prev => prev.map((it, cIdx) =>
                                          cIdx === idx ? { ...it, words: undefined, start: Number(Math.max(0, it.start - 0.2).toFixed(2)) } : it
                                        ));
                                      }}
                                      className="px-1.5 bg-zinc-800 hover:bg-zinc-700 text-zinc-300 rounded"
                                    >
                                      -0.2s
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => {
                                        pushUndo();
                                        setCaptions(prev => prev.map((it, cIdx) =>
                                          cIdx === idx ? { ...it, words: undefined, start: Number(Math.min(it.end - 0.2, it.start + 0.2).toFixed(2)) } : it
                                        ));
                                      }}
                                      className="px-1.5 bg-zinc-800 hover:bg-zinc-700 text-zinc-300 rounded"
                                    >
                                      +0.2s
                                    </button>
                                  </div>
                                  <div className="flex items-center gap-1">
                                    <span>End:</span>
                                    <button
                                      type="button"
                                      onClick={() => {
                                        pushUndo();
                                        setCaptions(prev => prev.map((it, cIdx) =>
                                          cIdx === idx ? { ...it, words: undefined, end: Number(Math.max(it.start + 0.2, it.end - 0.2).toFixed(2)) } : it
                                        ));
                                      }}
                                      className="px-1.5 bg-zinc-800 hover:bg-zinc-700 text-zinc-300 rounded"
                                    >
                                      -0.2s
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => {
                                        pushUndo();
                                        setCaptions(prev => prev.map((it, cIdx) =>
                                          cIdx === idx ? { ...it, words: undefined, end: Number(Math.min(sourceDuration || it.end + 1, it.end + 0.2).toFixed(2)) } : it
                                        ));
                                      }}
                                      className="px-1.5 bg-zinc-800 hover:bg-zinc-700 text-zinc-300 rounded"
                                    >
                                      +0.2s
                                    </button>
                                  </div>
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  )}

                  {/* TAB 2: STYLE & HOOK */}
                  {rightTab === 'style' && (
                    <div className="space-y-4">
                      <div className="space-y-1.5">
                        <label className="text-xs font-semibold text-zinc-300">Clip Title</label>
                        <input
                          type="text"
                          value={title}
                          onFocus={pushUndo} onChange={e => setTitle(e.target.value)}
                          className="w-full bg-zinc-950 border border-zinc-800 focus:border-purple-500 rounded-xl px-3 py-2 text-xs text-white focus:outline-none"
                        />
                      </div>

                      <div className="space-y-1.5">
                        <label className="text-xs font-semibold text-zinc-300">
                          Opening Hook Banner (first 2.5s)
                        </label>
                        <input
                          type="text"
                          value={hookText}
                          onFocus={pushUndo} onChange={e => setHookText(e.target.value)}
                          placeholder="Leave empty for no top hook banner"
                          className="w-full bg-zinc-950 border border-zinc-800 focus:border-purple-500 rounded-xl px-3 py-2 text-xs text-white focus:outline-none"
                        />
                      </div>

                      <div className="space-y-2">
                        <label className="text-xs font-semibold text-zinc-300">Subtitle Preset</label>
                        <div className="grid grid-cols-2 gap-2">
                          {SUBTITLE_STYLES.map(s => (
                            <button
                              key={s.id}
                              type="button"
                              onClick={() => {
                                pushUndo();
                                setSubtitleStyle(s.id);
                                setCustomStyle(prev => ({
                                  ...prev,
                                  primary_color: s.highlightColor,
                                  box_enabled: s.id === 'boxed_highlight',
                                  glow_enabled: s.id === 'neon_glow',
                                  glow_color: s.id === 'neon_glow' ? '#00F0FF' : prev.glow_color,
                                  position:
                                    s.id === 'boxed_highlight' || s.id === 'big_center_word'
                                      ? 'center'
                                      : 'bottom',
                                  font_size: s.id === 'big_center_word' ? 105 : 72,
                                  chunk_size: s.id === 'big_center_word' ? 1 : 4,
                                }));
                              }}
                              className={`p-2.5 rounded-xl border text-left transition-all ${
                                subtitleStyle === s.id
                                  ? 'border-purple-500 bg-purple-500/10'
                                  : 'border-zinc-800 bg-zinc-900 hover:border-zinc-700'
                              }`}
                            >
                              <p
                                className="text-xs font-bold"
                                style={{
                                  color: s.id === 'neon_glow' ? '#FFFFFF' : s.highlightColor,
                                  textShadow: s.id === 'neon_glow' ? `0 0 8px ${s.highlightColor}` : undefined,
                                }}
                              >
                                {s.sampleText}
                              </p>
                              <p className="text-[11px] text-zinc-400 mt-0.5">{s.name}</p>
                            </button>
                          ))}
                        </div>
                      </div>

                      <div className="grid grid-cols-2 gap-3 bg-zinc-900 border border-zinc-800 rounded-xl p-3">
                        <div className="space-y-1">
                          <label className="text-[11px] text-zinc-400">Position</label>
                          <div className="flex gap-1">
                            {(['bottom', 'center', 'top'] as const).map(pos => (
                              <button
                                key={pos}
                                type="button"
                                onClick={() => { pushUndo(); setCustomStyle(p => ({ ...p, position: pos })); }}
                                className={`flex-1 py-1.5 rounded-lg text-[11px] font-semibold capitalize ${
                                  customStyle.position === pos
                                    ? 'bg-purple-600 text-white'
                                    : 'bg-zinc-800 text-zinc-400 hover:text-white'
                                }`}
                              >
                                {pos}
                              </button>
                            ))}
                          </div>
                        </div>

                        <div className="space-y-1">
                          <label className="text-[11px] text-zinc-400 flex justify-between">
                            <span>Font Size</span>
                            <span className="font-mono text-purple-300">{customStyle.font_size || 72}</span>
                          </label>
                          <input
                            type="range"
                            min={36}
                            max={115}
                            value={customStyle.font_size || 72}
                            onFocus={pushUndo} onChange={e =>
                              setCustomStyle(p => ({ ...p, font_size: Number(e.target.value) }))
                            }
                            className="w-full accent-purple-500"
                          />
                        </div>

                        <div className="space-y-1">
                          <label className="text-[11px] text-zinc-400">Highlight Color</label>
                          <div className="flex items-center gap-2">
                            <input
                              type="color"
                              value={customStyle.primary_color || '#FFE600'}
                              onFocus={pushUndo} onChange={e =>
                                setCustomStyle(p => ({ ...p, primary_color: e.target.value }))
                              }
                              className="w-8 h-7 rounded bg-transparent cursor-pointer"
                            />
                            <span className="text-[11px] font-mono text-zinc-300">
                              {customStyle.primary_color}
                            </span>
                          </div>
                        </div>

                        <div className="space-y-1">
                          <label className="text-[11px] text-zinc-400 flex justify-between">
                            <span>Words / Line</span>
                            <span className="font-mono text-purple-300">{customStyle.chunk_size || 4}</span>
                          </label>
                          <input
                            type="range"
                            min={1}
                            max={6}
                            value={customStyle.chunk_size || 4}
                            onFocus={pushUndo} onChange={e =>
                              setCustomStyle(p => ({ ...p, chunk_size: Number(e.target.value) }))
                            }
                            className="w-full accent-purple-500"
                          />
                        </div>

                        <label className="col-span-2 flex items-center justify-between pt-1 border-t border-zinc-800 cursor-pointer">
                          <span className="text-xs text-zinc-300">Dark Box Behind Captions</span>
                          <input
                            type="checkbox"
                            checked={Boolean(customStyle.box_enabled)}
                            onFocus={pushUndo} onChange={e =>
                              setCustomStyle(p => ({ ...p, box_enabled: e.target.checked }))
                            }
                            className="w-4 h-4 accent-purple-500"
                          />
                        </label>

                        {/* Neon Glow Toggle + Color */}
                        <div className="col-span-2 pt-2 border-t border-zinc-800 space-y-2">
                          <label className="flex items-center justify-between cursor-pointer">
                            <span className="text-xs font-semibold text-cyan-300 flex items-center gap-1.5">
                              <Sparkles className="w-3.5 h-3.5" /> Glow Text Effect (Neon Aura)
                            </span>
                            <input
                              type="checkbox"
                              checked={Boolean(customStyle.glow_enabled)}
                              onFocus={pushUndo} onChange={e =>
                                setCustomStyle(p => ({ ...p, glow_enabled: e.target.checked }))
                              }
                              className="w-4 h-4 accent-cyan-400"
                            />
                          </label>

                          {customStyle.glow_enabled && (
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-[11px] text-zinc-400">Glow Color</span>
                              <div className="flex items-center gap-1.5">
                                {['#00F0FF', '#FFE600', '#FF2E93', '#39FF14', '#A855F7'].map(col => (
                                  <button
                                    key={col}
                                    type="button"
                                    onClick={() => { pushUndo(); setCustomStyle(p => ({ ...p, glow_color: col })); }}
                                    style={{ backgroundColor: col }}
                                    className={`w-5 h-5 rounded-full border-2 ${
                                      customStyle.glow_color === col ? 'border-white scale-110' : 'border-transparent opacity-70'
                                    }`}
                                    title={col}
                                  />
                                ))}
                                <input
                                  type="color"
                                  value={customStyle.glow_color || '#00F0FF'}
                                  onFocus={pushUndo} onChange={e => setCustomStyle(p => ({ ...p, glow_color: e.target.value }))}
                                  className="w-6 h-6 rounded bg-transparent cursor-pointer"
                                />
                              </div>
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  )}

                  {/* TAB 3: AUDIO, FILTER & CROP */}
                  {rightTab === 'audio' && (
                    <div className="space-y-4">
                      {/* Color Filter */}
                      <div className="space-y-2">
                        <label className="text-xs font-semibold text-zinc-300 flex items-center gap-1.5">
                          <Palette className="w-3.5 h-3.5 text-purple-400" /> Color Filter
                        </label>
                        <div className="grid grid-cols-3 gap-2">
                          {COLOR_FILTERS.map(f => (
                            <button
                              key={f.id}
                              type="button"
                              onClick={() => { pushUndo(); setColorFilter(f.id); }}
                              className={`p-2 rounded-xl border text-center transition-all ${
                                colorFilter === f.id
                                  ? 'border-purple-500 bg-purple-500/10 text-white'
                                  : 'border-zinc-800 bg-zinc-900 text-zinc-400 hover:border-zinc-700'
                              }`}
                            >
                              <div className={`w-full h-5 rounded bg-gradient-to-br ${f.gradient} mb-1`} />
                              <span className="text-[11px] font-semibold">{f.name}</span>
                            </button>
                          ))}
                        </div>
                      </div>

                      {/* Render Speed */}
                      <div className="space-y-2">
                        <label className="text-xs font-semibold text-zinc-300 flex items-center justify-between">
                          <span className="flex items-center gap-1.5">
                            <Gauge className="w-3.5 h-3.5 text-pink-400" /> Speed
                          </span>
                          <span className="font-mono text-pink-400">{speed}×</span>
                        </label>
                        <div className="grid grid-cols-6 gap-1.5">
                          {PLAYBACK_SPEEDS.map(s => (
                            <button
                              key={s}
                              type="button"
                              onClick={() => { pushUndo(); setSpeed(s); }}
                              className={`py-1.5 rounded-lg text-xs font-bold border ${
                                speed === s
                                  ? 'border-pink-500 bg-pink-500/20 text-pink-300'
                                  : 'border-zinc-800 bg-zinc-900 text-zinc-400'
                              }`}
                            >
                              {s}×
                            </button>
                          ))}
                        </div>
                      </div>

                      {/* Framing / Crop */}
                      {target.kind !== 'video' && (
                        <div className="space-y-2 bg-zinc-900 border border-zinc-800 rounded-xl p-3">
                          <label className="text-xs font-semibold text-zinc-300 flex items-center gap-1.5">
                            <Crop className="w-3.5 h-3.5 text-cyan-400" /> Output & framing
                            <select aria-label="Clip aspect ratio" className="ml-auto bg-zinc-800 p-1 rounded-lg" value={ratio}
                              onChange={e=>{pushUndo();setRatio(e.target.value as Ratio);}}>
                              {ratios.map(item=><option key={item}>{item}</option>)}
                            </select>
                          </label>
                          <div className="grid grid-cols-3 gap-1.5">
                            {(['auto', 'speaker', 'split', 'center', 'manual', 'screen', 'fit'] as const).map(mode => (
                              <button
                                key={mode}
                                type="button"
                                onClick={() => { pushUndo(); setReframeMode(mode); }}
                                className={`py-1.5 rounded-lg text-xs font-semibold capitalize border ${
                                  reframeMode === mode
                                    ? 'border-cyan-500 bg-cyan-500/15 text-cyan-300'
                                    : 'border-zinc-800 bg-zinc-950 text-zinc-400'
                                }`}
                              >
                                {mode === 'speaker' ? 'Active speaker' : mode === 'split' ? 'Two speakers' : mode==='screen'?'Screen + speaker':mode}
                              </button>
                            ))}
                          </div>
                          <CropPins mode={reframeMode} positions={{...split,center:cropOffsetX}} onFocus={pushUndo}
                            change={({left,right,center})=>{setCropOffsetX(center);setSplit({left,right});}}/>
                          <SceneFraming duration={finalDuration} time={editedTime/speed} speed={speed}
                            items={effectivePlan.framing_scenes||[]}
                            onChange={framing_scenes=>{pushUndo();commitPlan({...effectivePlan,framing_scenes});}}/>
                        </div>
                      )}

                      {/* End-Card Promo Thumbnail (Last N seconds pop-up) */}
                      <div className="space-y-2.5 bg-zinc-900 border border-zinc-800 rounded-xl p-3">
                        <div className="flex items-center justify-between">
                          <label className="text-xs font-semibold text-zinc-300 flex items-center gap-1.5">
                            <ImageIcon className="w-3.5 h-3.5 text-amber-400" /> End-Card Promo Thumbnail
                          </label>
                          {endCardThumbUrl && (
                            <button
                              type="button"
                              onClick={() => {
                                pushUndo();
                                setEndCardThumbnail(null);
                                setEndCardThumbUrl(null);
                              }}
                              className="text-[11px] text-rose-400 hover:text-rose-300 font-semibold"
                            >
                              Remove
                            </button>
                          )}
                        </div>
                        <p className="text-[11px] text-zinc-400">
                          Pops up smoothly with drop shadow &amp; blurred background in the last {endCardDuration}s.
                        </p>

                        {endCardThumbUrl ? (
                          <div className="space-y-2">
                            <div className="relative rounded-xl overflow-hidden border border-zinc-700 bg-black/50 p-2 flex items-center gap-3">
                              <img
                                src={endCardThumbUrl}
                                alt="Promo thumbnail"
                                className="w-24 aspect-video rounded-lg object-cover shadow-lg border border-white/30"
                              />
                              <div className="flex-1 min-w-0 space-y-1">
                                <p className="text-[11px] font-semibold text-emerald-400">Thumbnail Active</p>
                                <label className="inline-flex items-center gap-1 text-[11px] text-purple-300 hover:text-purple-200 cursor-pointer underline">
                                  Change Image
                                  <input
                                    type="file"
                                    accept=".jpg,.jpeg,.png,.webp"
                                    className="hidden"
                                    onChange={handleThumbUpload}
                                  />
                                </label>
                              </div>
                            </div>

                            <div className="space-y-1">
                              <div className="flex justify-between text-[11px] text-zinc-400">
                                <span>End-Card Duration</span>
                                <span className="font-mono text-amber-300">Last {endCardDuration}s</span>
                              </div>
                              <input
                                type="range"
                                min={2}
                                max={10}
                                step={0.5}
                                value={endCardDuration}
                                onFocus={pushUndo} onChange={e => setEndCardDuration(parseFloat(e.target.value))}
                                className="w-full accent-amber-500"
                              />
                            </div>
                          </div>
                        ) : (
                          <label className="flex items-center justify-center gap-2 cursor-pointer text-xs text-zinc-300 hover:text-white border border-dashed border-zinc-700 hover:border-amber-500 rounded-xl py-2.5 transition-colors">
                            {uploadingThumb ? (
                              <Loader2 className="w-3.5 h-3.5 animate-spin text-amber-400" />
                            ) : (
                              <Upload className="w-3.5 h-3.5 text-amber-400" />
                            )}
                            {uploadingThumb ? 'Uploading Thumbnail...' : 'Upload Long Video Thumbnail (JPG/PNG)'}
                            <input
                              type="file"
                              accept=".jpg,.jpeg,.png,.webp"
                              className="hidden"
                              onChange={handleThumbUpload}
                              disabled={uploadingThumb}
                            />
                          </label>
                        )}
                      </div>

                      {/* Background Music */}
                      <div className="space-y-2 bg-zinc-900 border border-zinc-800 rounded-xl p-3">
                        <label className="text-xs font-semibold text-zinc-300 flex items-center gap-1.5">
                          <Music className="w-3.5 h-3.5 text-emerald-400" /> Background Music
                        </label>
                        {uploadedMusicName ? (
                          <div className="flex items-center justify-between bg-zinc-950 rounded-lg px-3 py-2 text-xs text-zinc-200">
                            <span className="truncate">{uploadedMusicName}</span>
                            <button
                              type="button"
                              onClick={() => {
                                pushUndo();
                                selectMusic("none");
                                setCustomMusicPath(null);
                                setUploadedMusicName(null);
                              }}
                              className="text-zinc-400 hover:text-red-400"
                            >
                              <X className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        ) : (
                          <>
                            <div className="grid grid-cols-2 gap-1.5">
                              {musicPresets.map(p => (
                                <button
                                  key={p.id}
                                  type="button"
                                  onClick={() => { pushUndo(); selectMusic(p.id); }}
                                  className={`flex items-center gap-1.5 px-2.5 py-2 rounded-lg border text-xs ${
                                    musicPreset === p.id
                                      ? 'border-purple-500 bg-purple-500/15 text-white'
                                      : 'border-zinc-800 bg-zinc-950 text-zinc-400'
                                  }`}
                                >
                                  <span>{p.emoji}</span>
                                  <span className="truncate">{p.name}</span>
                                </button>
                              ))}
                            </div>
                            <label className="flex items-center justify-center gap-2 cursor-pointer text-xs text-zinc-400 hover:text-white border border-dashed border-zinc-700 rounded-lg py-2">
                              {uploadingMusic ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
                              Upload Custom Track
                              <input
                                type="file"
                                accept=".mp3,.wav,.m4a,.ogg,.aac"
                                className="hidden"
                                onChange={handleMusicUpload}
                              />
                            </label>
                          </>
                        )}
                        {(musicPreset !== 'none' || uploadedMusicName) && (
                          <div className="space-y-1 pt-1">
                            <div className="flex justify-between text-[11px] text-zinc-400">
                              <span>Music Volume</span>
                              <span className="font-mono text-purple-300">{Math.round(musicVolume * 100)}%</span>
                            </div>
                            <input
                              type="range"
                              min={0}
                              max={0.5}
                              step={0.01}
                              value={musicVolume}
                              onFocus={pushUndo} onChange={e => setMusicVolume(parseFloat(e.target.value))}
                              className="w-full accent-purple-500"
                            />
                          </div>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* ── Bottom: CapCut Multi-Track Timeline ── */}
            <div inert={pending} className="border-t border-zinc-800 bg-zinc-900/90 p-3 space-y-2 shrink-0 select-none">
              {/* Timeline Toolbar: Mark In/Out Cut Range + Fine Nudge + Zoom */}
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] font-bold text-zinc-400 uppercase tracking-wider flex items-center gap-1 mr-1">
                    <Film className="w-3.5 h-3.5 text-purple-400" /> Timeline
                  </span>

                  {/* Easy 1-click Middle Cut Range */}
                  <div className="flex items-center gap-1 bg-zinc-950 border border-zinc-800 rounded-lg px-1.5 py-1 text-[11px]">
                    <button
                      type="button"
                      onClick={() => setMarkIn(Number(sourceTime.toFixed(2)))}
                      className={`px-2 py-0.5 rounded font-semibold transition-colors ${
                        markIn !== null ? 'bg-rose-500/20 text-rose-300 border border-rose-500/40' : 'bg-zinc-800 text-zinc-300 hover:text-white'
                      }`}
                      title="Mark start of middle section to cut out"
                    >
                      [ Cut Start {markIn !== null ? fmtSec(markIn) : ''}
                    </button>
                    <button
                      type="button"
                      onClick={() => setMarkOut(Number(sourceTime.toFixed(2)))}
                      className={`px-2 py-0.5 rounded font-semibold transition-colors ${
                        markOut !== null ? 'bg-rose-500/20 text-rose-300 border border-rose-500/40' : 'bg-zinc-800 text-zinc-300 hover:text-white'
                      }`}
                      title="Mark end of middle section to cut out"
                    >
                      Cut End {markOut !== null ? fmtSec(markOut) : ''} ]
                    </button>
                    {markIn !== null && markOut !== null && (
                      <button
                        type="button"
                        onClick={handleCutMarkedRange}
                        className="px-2 py-0.5 rounded bg-rose-600 hover:bg-rose-500 text-white font-bold flex items-center gap-1"
                      >
                        <Trash2 className="w-3 h-3" /> Cut Out ({Math.abs(markOut - markIn).toFixed(1)}s)
                      </button>
                    )}
                    {(markIn !== null || markOut !== null) && (
                      <button
                        type="button"
                        onClick={() => {
                          setMarkIn(null);
                          setMarkOut(null);
                        }}
                        className="text-zinc-500 hover:text-zinc-200 px-1"
                        title="Clear cut markers"
                      >
                        ×
                      </button>
                    )}
                  </div>

                  {keepSegments[selectedSegIdx] && (
                    <div className="flex items-center gap-1 bg-zinc-950 border border-zinc-800 rounded-lg px-2 py-1 text-[11px]">
                      <span className="text-zinc-400">Seg #{selectedSegIdx + 1}:</span>
                      <button
                        type="button"
                        onClick={() => nudgeSelectedEdge('start', -0.5)}
                        className="px-1.5 py-0.5 bg-zinc-800 hover:bg-zinc-700 rounded text-zinc-200 font-mono"
                      >
                        -0.5s
                      </button>
                      <span className="font-mono text-purple-300">
                        {fmtSec(keepSegments[selectedSegIdx][0])}
                      </span>
                      <button
                        type="button"
                        onClick={() => nudgeSelectedEdge('start', 0.5)}
                        className="px-1.5 py-0.5 bg-zinc-800 hover:bg-zinc-700 rounded text-zinc-200 font-mono"
                      >
                        +0.5s
                      </button>
                      <span className="text-zinc-600">→</span>
                      <button
                        type="button"
                        onClick={() => nudgeSelectedEdge('end', -0.5)}
                        className="px-1.5 py-0.5 bg-zinc-800 hover:bg-zinc-700 rounded text-zinc-200 font-mono"
                      >
                        -0.5s
                      </button>
                      <span className="font-mono text-purple-300">
                        {fmtSec(keepSegments[selectedSegIdx][1])}
                      </span>
                      <button
                        type="button"
                        onClick={() => nudgeSelectedEdge('end', 0.5)}
                        className="px-1.5 py-0.5 bg-zinc-800 hover:bg-zinc-700 rounded text-zinc-200 font-mono"
                      >
                        +0.5s
                      </button>
                    </div>
                  )}
                </div>

                {/* Zoom Level Pills + Auto Cut Silences */}
                <div className="flex flex-wrap items-center gap-1.5">
                  {silences.length > 0 && (
                    <button
                      type="button"
                      onClick={handleAutoCutSilences}
                      className="flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-bold bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 border border-emerald-500/40 transition-colors"
                      title="Automatically cut dead pauses (>0.7s) out of the clip"
                    >
                      <Wand2 className="w-3 h-3" /> Auto Cut Pauses ({silences.length})
                    </button>
                  )}

                  <div className="flex items-center gap-1 bg-zinc-950 border border-zinc-800 rounded-lg p-0.5">
                  {[
                    { id: 'clip' as const, label: 'Fit Clip' },
                    { id: '2x' as const, label: '2×' },
                    { id: '4x' as const, label: '4×' },
                    { id: 'full' as const, label: `Full (${fmtSec(sourceDuration)})` },
                  ].map(z => (
                    <button
                      key={z.id}
                      type="button"
                      onClick={() => setZoomMode(z.id)}
                      className={`px-2 py-1 rounded text-[11px] font-semibold transition-colors ${
                        zoomMode === z.id
                          ? 'bg-purple-600 text-white'
                          : 'text-zinc-400 hover:text-white'
                      }`}
                    >
                      {z.label}
                    </button>
                  ))}
                  </div>
                </div>
              </div>

              {/* Segment Pills Strip (Quick jump or 1-click delete) */}
              {keepSegments.length > 1 && (
                <div className="flex flex-wrap items-center gap-1.5">
                  {keepSegments.map(([segS, segE], idx) => (
                    <div
                      key={`chip-${idx}`}
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-mono border transition-colors ${
                        idx === selectedSegIdx
                          ? 'bg-purple-600/25 border-purple-400 text-white'
                          : 'bg-zinc-950 border-zinc-800 text-zinc-400 hover:text-zinc-200'
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedSegIdx(idx);
                          seekVideoTo(segS);
                        }}
                      >
                        #{idx + 1}: {fmtSec(segS)}–{fmtSec(segE)} ({(segE - segS).toFixed(1)}s)
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteSegment(idx)}
                        className="text-rose-400 hover:text-rose-200 font-bold pl-1 border-l border-zinc-700"
                        title={`Delete Segment #${idx + 1}`}
                      >
                        ×
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {/* Track Area */}
              <div
                ref={timelineRef}
                onPointerDown={e => {
                  setLockedView({ viewStart, viewEnd });
                  const t = clientXToTime(e.clientX);
                  seekVideoTo(t);
                  setDragState({ type: 'playhead' });
                }}
                className="relative bg-zinc-950 border border-zinc-800 rounded-xl p-2 space-y-1.5 cursor-pointer overflow-hidden"
              >
                {/* Detailed Time Ruler Ticks */}
                <div className="flex justify-between text-[10px] font-mono text-zinc-500 px-0.5">
                  {rulerTicks.map((tick, tIdx) => (
                    <span key={tIdx} className={tIdx % 2 === 1 ? 'hidden sm:inline opacity-70' : ''}>
                      {fmtSec(tick)}
                    </span>
                  ))}
                </div>

                {/* Track 1: Video Segments + Real Audio Waveform */}
                <div className="relative h-12 bg-zinc-900/80 rounded-lg border border-zinc-800/80 overflow-hidden">
                  {/* Audio Waveform Bars */}
                  {waveform.length > 0 && (
                    <div className="absolute inset-0 pointer-events-none opacity-45">
                      {waveform
                        .filter(pt => pt.t >= viewStart && pt.t <= viewEnd)
                        .map((pt, wIdx) => (
                          <div
                            key={wIdx}
                            style={{
                              left: `${timeToPct(pt.t)}%`,
                              height: `${Math.max(8, Math.round(pt.amp * 88))}%`,
                            }}
                            className="absolute bottom-0 w-[2px] bg-cyan-400/70 rounded-t"
                          />
                        ))}
                    </div>
                  )}

                  {/* Marked Cut Range Highlight */}
                  {markIn !== null && markOut !== null && (
                    <div
                      style={{
                        left: `${timeToPct(Math.min(markIn, markOut))}%`,
                        width: `${Math.max(0.5, timeToPct(Math.max(markIn, markOut)) - timeToPct(Math.min(markIn, markOut)))}%`,
                      }}
                      className="absolute inset-y-0 bg-rose-500/35 border-x-2 border-rose-400 z-10 pointer-events-none"
                    />
                  )}

                  {keepSegments.map(([segS, segE], idx) => {
                    const leftPct = timeToPct(segS);
                    const rightPct = timeToPct(segE);
                    const widthPct = Math.max(1.8, rightPct - leftPct);
                    const isSel = idx === selectedSegIdx;

                    // Gap restore button between this segment and next
                    const nextSeg = keepSegments[idx + 1];
                    const gapLeftPct = nextSeg ? rightPct : 0;
                    const gapWidthPct = nextSeg ? Math.max(0, timeToPct(nextSeg[0]) - rightPct) : 0;

                    return (
                      <React.Fragment key={`seg-${idx}`}>
                        <div
                          onPointerDown={e => {
                            e.stopPropagation();
                            setLockedView({ viewStart, viewEnd });
                            setSelectedSegIdx(idx);
                            seekVideoTo(clientXToTime(e.clientX));
                            setDragState({ type: 'playhead' });
                          }}
                          style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                          className={`group/seg absolute inset-y-0.5 rounded-md border flex items-center justify-center transition-colors ${
                            isSel
                              ? 'bg-purple-600/45 border-purple-400 ring-1 ring-purple-400/50'
                              : 'bg-indigo-600/30 border-indigo-500/50 hover:bg-indigo-600/40'
                          }`}
                        >
                          {/* Left Trim Handle */}
                          <div
                            onPointerDown={e => {
                              e.stopPropagation();
                              setLockedView({ viewStart, viewEnd });
                              setSelectedSegIdx(idx);
                              setDragState({ type: 'seg-start', segIdx: idx, snapshotTaken: false });
                            }}
                            className="absolute left-0 inset-y-0 w-3 bg-purple-400/90 hover:bg-white rounded-l cursor-ew-resize flex items-center justify-center"
                            title="Drag to trim start"
                          >
                            <div className="w-0.5 h-4 bg-zinc-950 rounded-full" />
                          </div>

                          <span className="text-[10px] font-bold text-white truncate px-3.5 pointer-events-none">
                            #{idx + 1} ({(segE - segS).toFixed(1)}s)
                          </span>

                          {keepSegments.length > 1 && widthPct > 6 && (
                            <button
                              type="button"
                              onPointerDown={e => e.stopPropagation()}
                              onClick={e => {
                                e.stopPropagation();
                                handleDeleteSegment(idx);
                              }}
                              className="opacity-0 group-hover/seg:opacity-100 absolute top-0.5 right-3.5 w-4 h-4 rounded bg-rose-600 hover:bg-rose-500 text-white text-[10px] font-bold flex items-center justify-center transition-opacity"
                              title={`Delete Segment #${idx + 1}`}
                            >
                              ×
                            </button>
                          )}

                          {/* Right Trim Handle */}
                          <div
                            onPointerDown={e => {
                              e.stopPropagation();
                              setLockedView({ viewStart, viewEnd });
                              setSelectedSegIdx(idx);
                              setDragState({ type: 'seg-end', segIdx: idx, snapshotTaken: false });
                            }}
                            className="absolute right-0 inset-y-0 w-3 bg-purple-400/90 hover:bg-white rounded-r cursor-ew-resize flex items-center justify-center"
                            title="Drag to trim end"
                          >
                            <div className="w-0.5 h-4 bg-zinc-950 rounded-full" />
                          </div>
                        </div>

                        {nextSeg && gapWidthPct > 1.5 && (
                          <button
                            type="button"
                            onPointerDown={e => e.stopPropagation()}
                            onClick={e => {
                              e.stopPropagation();
                              handleRestoreGap(idx);
                            }}
                            style={{ left: `${gapLeftPct}%`, width: `${gapWidthPct}%` }}
                            className="absolute inset-y-1 bg-zinc-950/80 border border-dashed border-zinc-700 hover:border-emerald-400 text-[9px] text-zinc-500 hover:text-emerald-300 flex items-center justify-center rounded truncate"
                            title="Click to restore removed middle cut"
                          >
                            + Restore
                          </button>
                        )}
                      </React.Fragment>
                    );
                  })}
                </div>

                {/* Track 2: Caption Blocks */}
                <div className="relative h-6 bg-zinc-900/50 rounded-md border border-zinc-800/60 overflow-hidden">
                  {captions
                    .filter(c => c.enabled && c.end >= viewStart && c.start <= viewEnd)
                    .map((cap, idx) => {
                      const l = timeToPct(Math.max(viewStart, cap.start));
                      const r = timeToPct(Math.min(viewEnd, cap.end));
                      const w = Math.max(0.8, r - l);
                      return (
                        <button
                          key={cap.id || idx}
                          type="button"
                          onPointerDown={e => e.stopPropagation()}
                          onClick={e => {
                            e.stopPropagation();
                            setRightTab('captions');
                            seekVideoTo(cap.start);
                          }}
                          style={{ left: `${l}%`, width: `${w}%` }}
                          className="absolute inset-y-0.5 bg-amber-500/25 hover:bg-amber-500/45 border border-amber-500/40 rounded text-[9px] text-amber-200 px-1 truncate text-left"
                          title={cap.text}
                        >
                          {cap.text}
                        </button>
                      );
                    })}
                  <button
                    type="button"
                    onPointerDown={e => e.stopPropagation()}
                    onClick={e => {
                      e.stopPropagation();
                      handleAddCaptionAtPlayhead();
                    }}
                    className="absolute right-1 top-0.5 bottom-0.5 px-2 rounded bg-purple-600/80 hover:bg-purple-500 text-white text-[9px] font-bold flex items-center gap-0.5 z-10 shadow"
                    title="Add custom caption at current playhead"
                  >
                    + Caption
                  </button>
                </div>

                {/* Playhead Needle */}
                <div
                  style={{ left: `${timeToPct(sourceTime)}%` }}
                  className="absolute top-0 bottom-0 w-0.5 bg-white shadow-[0_0_8px_rgba(255,255,255,0.9)] pointer-events-none"
                >
                  <div className="w-2.5 h-2.5 bg-white rounded-full -translate-x-1 -translate-y-0.5" />
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </dialog>
  );
}
