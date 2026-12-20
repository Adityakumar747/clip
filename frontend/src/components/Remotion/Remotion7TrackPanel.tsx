'use client';

import React, { useMemo, useRef, useState } from 'react';
import { Player, PlayerRef } from '@remotion/player';
import {
  Headphones, LockKeyhole, LockKeyholeOpen, RotateCcw,
  Sparkles,
  ZoomIn,
  Volume2,
  Music,
  Film,
  Layers,
  Type,
  Mic,
  Trash2,
} from 'lucide-react';
import EffectsEditor from './EffectsEditor';
import looks from '@/lib/titleLooks.json';
import { dimensions, type Ratio } from '../OutputOptions';
import type { Framing } from '../editorTimeline';
import { EditPlan, EditableCaption, CustomSubtitleStyleConfig } from '@/lib/constants';
import { MoonshotComposition } from './MoonshotComposition';

interface Remotion7TrackPanelProps {
  sourceUrl: string;
  onUploadState: (busy: boolean) => void;
  reframeMode: Framing;
  ratio?:Ratio;
  split?:{left:number;right:number};
  cropOffsetX: number;
  customStyle: CustomSubtitleStyleConfig;
  keepSegments: [number, number][];
  captions: EditableCaption[];
  editPlan: EditPlan;
  onChangeEditPlan: (next: EditPlan) => void;
  subtitleStyle: string;
  colorFilter?: string;
  speed?: number;
}

const LAYER_META: {
  key: keyof EditPlan['layers'];
  label: string;
  color: string;
  icon: React.ReactNode;
}[] = [
  { key: 'clean_audio', label: 'Clean Audio', color: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40', icon: <Mic className="w-3.5 h-3.5" /> },
  { key: 'captions', label: 'Captions', color: 'bg-amber-500/20 text-amber-300 border-amber-500/40', icon: <Sparkles className="w-3.5 h-3.5" /> },
  { key: 'zooms', label: 'Zooms', color: 'bg-sky-500/20 text-sky-300 border-sky-500/40', icon: <ZoomIn className="w-3.5 h-3.5" /> },
  { key: 'broll', label: 'B-Roll', color: 'bg-fuchsia-500/20 text-fuchsia-300 border-fuchsia-500/40', icon: <Film className="w-3.5 h-3.5" /> },
  { key: 'titles', label: 'Titles', color: 'bg-violet-500/20 text-violet-300 border-violet-500/40', icon: <Type className="w-3.5 h-3.5" /> },
  { key: 'sfx', label: 'SFX', color: 'bg-orange-500/20 text-orange-300 border-orange-500/40', icon: <Volume2 className="w-3.5 h-3.5" /> },
  { key: 'music', label: 'Music Bed', color: 'bg-pink-500/20 text-pink-300 border-pink-500/40', icon: <Music className="w-3.5 h-3.5" /> },
];

export default function Remotion7TrackPanel({
  sourceUrl, onUploadState, reframeMode, cropOffsetX, customStyle, ratio='9:16', split,
  keepSegments,
  captions,
  editPlan,
  onChangeEditPlan,
  subtitleStyle,
  colorFilter = 'none',
  speed = 1,
}: Remotion7TrackPanelProps) {
  const playerRef = useRef<PlayerRef>(null);
  const fps = 30;
  const size=dimensions(ratio,'1080p');
  const [solo,setSolo]=useState<keyof EditPlan['layers']>();
  const [opening]=useState(editPlan);
  const previewPlan=useMemo(()=>solo?{...editPlan,layers:{
    ...editPlan.layers,...Object.fromEntries(LAYER_META.map(row=>[row.key,row.key===solo])),transitions:false
  }}:editPlan,[editPlan,solo]);
  function reset(key:keyof EditPlan['layers']){
    const resetPlan={...editPlan,layers:{...editPlan.layers,[key]:opening.layers[key]}};
    if(key==='titles')resetPlan.title_fx=opening.title_fx;
    if(key==='zooms')resetPlan.zooms=opening.zooms;
    if(key==='broll')resetPlan.broll=opening.broll;
    if(key==='sfx')resetPlan.sfx=opening.sfx;
    if(key==='clean_audio')resetPlan.clean_audio=opening.clean_audio;
    if(key==='music')resetPlan.music=opening.music;
    if(key==='captions')resetPlan.captions=opening.captions;
    onChangeEditPlan(resetPlan);
  }
  const safeSpeed = Math.max(0.25, Math.min(4, speed || 1));

  const totalRawDur = useMemo(() => {
    const sum = keepSegments.reduce((acc, [s, e]) => acc + Math.max(0.1, e - s), 0);
    return Math.max(.05, sum);
  }, [keepSegments]);

  const durationInFrames = Math.max(1, Math.round((totalRawDur / safeSpeed) * fps));

  const titles=editPlan.title_fx||[];
  const enabled=(key:keyof EditPlan['layers'])=>key==='titles'?titles.length>0&&editPlan.layers.titles!==false:!!editPlan.layers[key];
  const toggleLayer = (key: keyof EditPlan['layers']) => {
    onChangeEditPlan({
      ...editPlan,
      ...(key==='titles'&&!titles.length?{title_fx:[{
        ...looks.find(item=>item.id==='takeaway')!.fx, face_safe:true,auto_text:false,
        text:(captions.find(c=>c.enabled)?.text || 'Your title').slice(0,48)
      }]}:{}),
      layers: {
        ...editPlan.layers,
        [key]: !enabled(key),
      },
    });
  };

  const seekToEditedTime = (sec: number) => {
    const targetFrame = Math.max(0, Math.min(durationInFrames - 1, Math.round((sec / safeSpeed) * fps)));
    playerRef.current?.seekTo(targetFrame);
  };

  const removeZoom = (id: string) => {
    onChangeEditPlan({
      ...editPlan,
      zooms: editPlan.zooms.filter((z) => z.id !== id),
    });
  };

  const removeSfx = (id: string) => {
    onChangeEditPlan({
      ...editPlan,
      sfx: editPlan.sfx.filter((s) => s.id !== id),
    });
  };

  return (
    <div className="cs-effects space-y-4">
      {/* Top Grid: Layer Toggles + Remotion 9:16 Player */}
      <div className="grid grid-cols-2 gap-2 items-start">
        {/* Layer Switches (Moonshot #how-it-works style) */}
        <div className="bg-zinc-950/90 border border-zinc-800 rounded-2xl p-4 space-y-2.5">
          <div className="flex items-center justify-between mb-1">
            <span className="text-xs font-bold uppercase tracking-wider text-zinc-300 flex items-center gap-1.5">
              <Layers className="w-3.5 h-3.5 text-indigo-400" />
              7 Editing Layers
            </span>
            <span className="text-[11px] text-zinc-500">Toggle live</span>
          </div>
          {LAYER_META.map((layer) => {
            const active = enabled(layer.key);
            return (
              <div key={layer.key} className="space-y-1">
              <button
                type="button"
                aria-pressed={active} onClick={() => toggleLayer(layer.key)}
                className={`w-full flex items-center justify-between px-3 py-2 rounded-xl border text-xs font-semibold transition-all ${
                  active
                    ? layer.color
                    : 'bg-zinc-900/50 text-zinc-500 border-zinc-800/80 hover:text-zinc-300'
                }`}
              >
                <span className="flex items-center gap-2">
                  {layer.icon}
                  {layer.label}
                </span>
                <span
                  className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                    active ? 'bg-white/15 text-white' : 'bg-zinc-800 text-zinc-500'
                  }`}
                >
                  {active ? 'ON' : 'OFF'}
                </span>
              </button>
              <div className="flex justify-end gap-1">
                <button type="button" className="p-1 rounded-md text-zinc-400 aria-pressed:text-amber-300 aria-pressed:bg-amber-300/15"
                  title="Protect this layer during batch changes" aria-label={'Lock '+layer.label} aria-pressed={!!editPlan.locks?.[layer.key]}
                  onClick={()=>onChangeEditPlan({...editPlan,locks:{...editPlan.locks,[layer.key]:!editPlan.locks?.[layer.key]}})}>
                  {editPlan.locks?.[layer.key]?<LockKeyhole size={14}/>:<LockKeyholeOpen size={14}/>}
                </button>
                <button type="button" className="p-1 rounded-md text-zinc-400 aria-pressed:text-amber-300 aria-pressed:bg-amber-300/15"
                  title="Preview only this layer" aria-label={'Solo '+layer.label} aria-pressed={solo===layer.key}
                  onClick={()=>setSolo(solo===layer.key?undefined:layer.key)}><Headphones size={14}/></button>
                <button type="button" className="p-1 text-zinc-400" title="Restore this layer to panel opening" aria-label={'Reset '+layer.label}
                  onClick={()=>reset(layer.key)}><RotateCcw size={14}/></button>
              </div>
              </div>
            );
          })}
        </div>

        {/* Remotion Live 9:16 Player */}
        <div className="flex flex-col items-center justify-center bg-zinc-950 border border-zinc-800 rounded-2xl p-3">
          <div style={{aspectRatio:ratio.replace(':','/')}} className="w-full max-w-[280px] rounded-xl overflow-hidden border border-zinc-800 shadow-2xl">
            <Player
              ref={playerRef}
              component={MoonshotComposition}
              inputProps={{
                sourceUrl, reframeMode, cropOffsetX, customStyle, split,
                keepSegments,
                captions,
                editPlan:previewPlan,
                subtitleStyle,
                colorFilter,
                speed: safeSpeed,
              }}
              durationInFrames={durationInFrames}
              fps={fps}
              compositionWidth={size.width}
              compositionHeight={size.height}
              style={{ width: '100%', height: '100%' }}
              controls
              loop
            />
          </div>
          <p className="text-[11px] text-zinc-400 mt-2">
            {solo&&<button type="button" className="underline block text-amber-300" onClick={()=>setSolo(undefined)}>Exit solo preview</button>}
            {ratio} draft · 30 fps. Render to check face tracking, title masking and the final mix.
          </p>
        </div>
      </div>

      <EffectsEditor plan={editPlan} change={onChangeEditPlan} speed={safeSpeed}
        onUploadState={onUploadState} seek={seekToEditedTime} duration={totalRawDur}
        playhead={() => (playerRef.current?.getCurrentFrame() || 0) / fps * safeSpeed} />
      {/* 7-Track Interactive Timeline */}
      <div className="bg-zinc-950 border border-zinc-800 rounded-2xl p-3.5 space-y-2">
        <div className="flex items-center justify-between text-xs text-zinc-400 pb-1 border-b border-zinc-800/80">
          <span className="font-semibold text-zinc-200">7-Track Layer Timeline</span>
          <span>Total: {(totalRawDur/safeSpeed).toFixed(1)}s</span>
        </div>

        {/* Track 1: Base Video Segments */}
        <div className="flex items-center gap-2">
          <span className="w-24 shrink-0 text-[11px] font-semibold text-emerald-400">1. Base Cuts</span>
          <div className="relative flex-1 h-6 bg-zinc-900 rounded-md overflow-hidden flex gap-0.5 p-0.5">
            {keepSegments.map(([s, e], i) => {
              const wPct = ((e - s) / totalRawDur) * 100;
              return (
                <div
                  key={i}
                  style={{ width: `${Math.max(2, wPct)}%` }}
                  className="h-full bg-emerald-600/50 border border-emerald-400/40 rounded text-[9px] text-emerald-100 flex items-center justify-center truncate px-1"
                  title={`Keep ${s.toFixed(1)}s - ${e.toFixed(1)}s`}
                >
                  {(e - s).toFixed(1)}s
                </div>
              );
            })}
          </div>
        </div>

        {/* Track 2: Captions */}
        <div className="flex items-center gap-2">
          <span className="w-24 shrink-0 text-[11px] font-semibold text-amber-400">2. Captions</span>
          <div
            className={`relative flex-1 h-6 bg-zinc-900 rounded-md overflow-hidden ${
              editPlan.layers.captions ? 'opacity-100' : 'opacity-35'
            }`}
          >
            <div className="h-full w-full bg-amber-500/20 border border-amber-500/30 rounded flex items-center px-2 text-[10px] text-amber-200 truncate">
              {captions.filter((c) => c.enabled).length} active blocks ({subtitleStyle})
            </div>
          </div>
        </div>

        {/* Track 3: Zooms */}
        <div className="flex items-center gap-2">
          <span className="w-24 shrink-0 text-[11px] font-semibold text-sky-400">3. Zooms</span>
          <div
            className={`relative flex-1 h-6 bg-zinc-900 rounded-md overflow-hidden ${
              editPlan.layers.zooms ? 'opacity-100' : 'opacity-35'
            }`}
          >
            {editPlan.zooms.map((z) => {
              const leftPct = (z.start / totalRawDur) * 100;
              const widthPct = ((z.end - z.start) / totalRawDur) * 100;
              return (
                <div
                  key={z.id}
                  onClick={() => seekToEditedTime(z.start)}
                  style={{ left: `${Math.min(95, leftPct)}%`, width: `${Math.max(4, widthPct)}%` }}
                  className="group absolute top-0.5 bottom-0.5 bg-sky-500/40 border border-sky-400/60 rounded cursor-pointer flex items-center justify-between px-1 text-[9px] text-sky-100 hover:bg-sky-500/60"
                  title={`Zoom ${z.scale}x (${z.start}s - ${z.end}s)`}
                >
                  <span className="truncate">{z.trigger && z.trigger + " · "}{z.scale}x</span>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      removeZoom(z.id);
                    }}
                    className="hidden group-hover:inline text-red-300 hover:text-white"
                    title="Remove zoom"
                  >
                    <Trash2 className="w-2.5 h-2.5" />
                  </button>
                </div>
              );
            })}
          </div>
        </div>

        {/* Track 4: B-Roll */}
        <div className="flex items-center gap-2">
          <span className="w-24 shrink-0 text-[11px] font-semibold text-fuchsia-400">4. B-Roll</span>
          <div
            className={`relative flex-1 h-6 bg-zinc-900 rounded-md overflow-hidden flex items-center px-2 text-[10px] text-zinc-500 ${
              editPlan.layers.broll ? 'opacity-100' : 'opacity-35'
            }`}
          >
            {editPlan.broll.length > 0
              ? `${editPlan.broll.length} B-roll cutaways`
              : 'No cutaways added'}
          </div>
        </div>

        {/* Track 5: Titles use playback seconds. */}
        <div className="flex items-center gap-2">
          <span className="w-24 shrink-0 text-[11px] font-semibold text-violet-400">5. Titles</span>
          <div className={'relative flex-1 h-6 bg-zinc-900 rounded-md overflow-hidden '+(enabled('titles')?'':'opacity-35')}>
            {titles.map((cue,i)=><button key={i} type="button" title={cue.text} onClick={()=>seekToEditedTime(cue.start*safeSpeed)}
              style={{left:cue.start*safeSpeed/totalRawDur*100+'%',width:cue.seconds*safeSpeed/totalRawDur*100+'%'}}
              className="absolute inset-y-0 bg-violet-500/50 truncate rounded text-[10px] text-white">{cue.text}</button>)}
          </div>
        </div>
        {titles.map((cue,i)=><label key={i} className="flex items-center gap-2 text-xs text-zinc-400">
          <span className="w-24 shrink-0">Title {i+1} · {cue.start.toFixed(1)}s</span>
          <input className="min-w-0 flex-1 rounded-md bg-zinc-800 p-2 text-white" maxLength={48} value={cue.text} disabled={!enabled('titles')}
            onChange={e=>onChangeEditPlan({...editPlan,title_fx:titles.map((item,n)=>n===i?{...item,text:e.target.value,auto_text:false}:item)})}
            onBlur={e=>{if(!e.target.value.replace(/[{}\\]/g,'').trim())onChangeEditPlan({...editPlan,title_fx:titles.map((item,n)=>n===i?{...item,text:'Your title'}:item)});}}/>
        </label>)}
        {/* Transitions are attached to cuts and have a separate switch. */}
        <div className="flex items-center gap-2">
          <label className="w-24 shrink-0 text-[11px] text-violet-300"><input type="checkbox" checked={!!editPlan.layers.transitions} onChange={()=>toggleLayer('transitions')}/> Transitions</label>
          <div
            className={`relative flex-1 h-5 bg-zinc-900 rounded-md overflow-hidden ${
              editPlan.layers.transitions ? 'opacity-100' : 'opacity-35'
            }`}
          >
            {editPlan.transitions.map((tr) => {
              const leftPct = (tr.at / totalRawDur) * 100;
              return (
                <div
                  key={tr.id}
                  onClick={() => seekToEditedTime(tr.at)}
                  style={{ left: `${Math.min(97, leftPct)}%` }}
                  className="absolute top-0.5 bottom-0.5 w-2 bg-violet-400 rounded-sm cursor-pointer"
                  title={`Transition (${tr.type}) at ${tr.at}s`}
                />
              );
            })}
          </div>
        </div>

        {/* Track 6: SFX */}
        <div className="flex items-center gap-2">
          <span className="w-24 shrink-0 text-[11px] font-semibold text-orange-400">6. SFX</span>
          <div
            className={`relative flex-1 h-6 bg-zinc-900 rounded-md overflow-hidden ${
              editPlan.layers.sfx ? 'opacity-100' : 'opacity-35'
            }`}
          >
            {editPlan.sfx.map((s) => {
              const leftPct = (s.at / totalRawDur) * 100;
              return (
                <div
                  key={s.id}
                  onClick={() => seekToEditedTime(s.at)}
                  style={{ left: `${Math.min(93, leftPct)}%` }}
                  className="group absolute top-0.5 bottom-0.5 min-w-[36px] bg-orange-500/40 border border-orange-400/60 rounded cursor-pointer flex items-center gap-1 px-1 text-[9px] text-orange-100"
                  title={`SFX: ${s.type} at ${s.at}s`}
                >
                  <span className="truncate">{s.trigger && s.trigger + " · "}{s.type}</span>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      removeSfx(s.id);
                    }}
                    className="hidden group-hover:inline text-red-300 hover:text-white"
                    title="Remove SFX"
                  >
                    <Trash2 className="w-2.5 h-2.5" />
                  </button>
                </div>
              );
            })}
          </div>
        </div>

        {/* Track 7: Music Bed */}
        <div className="flex items-center gap-2">
          <span className="w-24 shrink-0 text-[11px] font-semibold text-pink-400">7. Music</span>
          <div
            className={`relative flex-1 h-5 bg-zinc-900 rounded-md overflow-hidden flex items-center px-2 text-[10px] ${
              editPlan.layers.music ? 'text-pink-200 bg-pink-500/15 border border-pink-500/30' : 'text-zinc-500 opacity-40'
            }`}
          >
            {editPlan.music?.preset && editPlan.music.preset !== 'none'
              ? `${editPlan.music.preset} (vol ${Math.round((editPlan.music.volume || 0.15) * 100)}%)`
              : 'No background music'}
          </div>
        </div>
      </div>
    </div>
  );
}

