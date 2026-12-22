'use client';

import vectors from './vectors.json';
import React, { useMemo } from 'react';
import {
  AbsoluteFill,
  Audio,
  Sequence,
  Series,
  Video,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import type { Framing } from '../editorTimeline';
import { API_BASE_URL, EditPlan, EditableCaption, CustomSubtitleStyleConfig } from '@/lib/constants';

const paletteColors:Record<string,string>={cherry:'#cf2048',ocean:'#07567c',forest:'#11634e',indigo:'#4431a4',amber:'#af460b'};
const mainInks:Record<string,string>={travel:'#154582',finance:'#35644c',career:'#4328a6'};

export interface MoonshotCompositionProps {
  sourceUrl: string;
  reframeMode?: Framing;
  split?:{left:number;right:number};
  cropOffsetX?: number;
  customStyle?: CustomSubtitleStyleConfig;
  keepSegments: [number, number][];
  captions: EditableCaption[];
  editPlan: EditPlan;
  subtitleStyle: string;
  colorFilter?: string;
  speed?: number;
}

interface MappedWord {
  word: string;
  start: number;
  end: number;
}

function mapCaptionsToEditedTimeline(
  captions: EditableCaption[],
  keepSegments: [number, number][],
): MappedWord[] {
  const out: MappedWord[] = [];
  const segs = keepSegments.length ? keepSegments : [[0, 30] as [number, number]];

  for (const cap of captions) {
    if (!cap.enabled) continue;
    const rawWords =
      cap.words && cap.words.length > 0
        ? cap.words
        : cap.text
            .trim()
            .split(/\s+/)
            .filter(Boolean)
            .map((w, i, arr) => {
              const dur = Math.max(0.1, cap.end - cap.start);
              const step = dur / arr.length;
              return {
                word: w,
                start: cap.start + i * step,
                end: cap.start + (i + 1) * step,
              };
            });

    let acc = 0;
    for (const [segS, segE] of segs) {
      for (const w of rawWords) {
        if (w.end > segS + 0.01 && w.start < segE - 0.01) {
          const cs = Math.max(w.start, segS);
          const ce = Math.min(w.end, segE);
          if (ce > cs) {
            out.push({
              word: w.word,
              start: acc + (cs - segS),
              end: acc + (ce - segS),
            });
          }
        }
      }
      acc += Math.max(0.05, segE - segS);
    }
  }
  return out;
}

function getCssFilter(colorFilter?: string): string {
  switch (colorFilter) {
    case 'vibrant':
      return 'saturate(1.35) contrast(1.08)';
    case 'warm':
      return 'sepia(0.18) saturate(1.2) brightness(1.04)';
    case 'cool':
      return 'hue-rotate(10deg) saturate(1.1) contrast(1.05)';
    case 'moody_bw':
      return 'grayscale(1) contrast(1.2)';
    case 'cinematic_vignette':
      return 'contrast(1.12) saturate(0.92)';
    default:
      return 'none';
  }
}

export const MoonshotComposition: React.FC<MoonshotCompositionProps> = ({
  sourceUrl, reframeMode, cropOffsetX = .5, customStyle, split,
  keepSegments,
  captions,
  editPlan,
  subtitleStyle,
  colorFilter = 'none',
  speed = 1,
}) => {
  const frame = useCurrentFrame();
  const design=editPlan.layers?.titles!==false?editPlan.design:undefined;
  const { fps,durationInFrames } = useVideoConfig();
  const now=frame/fps;
  const cardStart=design?.at??4;
  const card=design?.cards&&now>=cardStart&&now<cardStart+Math.min(2.6,Math.max(1.2,durationInFrames/fps*.21));
  const portrait=editPlan.layers?.titles===false?undefined:editPlan.title_fx?.find(t=>t.motif&&t.start<=now&&now<t.start+t.seconds);
  const artKey = (portrait?.paper?'ref_':'')+(portrait?.motif??'');
  const paper = portrait?.paper || '#fff5eb';
  const darkPaper = [0.299,0.587,0.114].reduce((n,k,i)=>n+k*parseInt(paper.slice(1+i*2,3+i*2),16),0)<128;
  const safeSpeed = Math.max(0.25, Math.min(4, speed || 1));
  const editedTimeSec = (frame / fps) * safeSpeed;
  const scene=editPlan.framing_scenes?.find(s=>s.start<=editedTimeSec&&editedTimeSec<s.end);
  const framing=scene?.mode||reframeMode;
  const topPin=scene?.split_left_x??split?.left??.25;
  const bottomPin=scene?.split_right_x??split?.right??.75;
  const pin=scene?.crop_offset_x??cropOffsetX;

  const layers = editPlan?.layers ?? {
    clean_audio: true,
    captions: true,
    zooms: true,
    broll: false,
    transitions: true,
    sfx: true,
    music: false,
  };

  // Layer 3: Active zoom scale
  let zoomScale = 1;
  if (layers.zooms && editPlan?.zooms?.length) {
    for (const z of editPlan.zooms) {
      if (z.end > z.start && editedTimeSec >= z.start && editedTimeSec <= z.end) {
        const ease = Math.min((z.end - z.start) / 3, z.style === 'punch' ? .08 : .22);
        const progress = interpolate(
          editedTimeSec,
          [z.start, z.start + ease, z.end - ease, z.end],
          [1, z.scale || 1.12, z.scale || 1.12, 1],
          { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' },
        );
        zoomScale = Math.max(zoomScale, progress);
      }
    }
  }

  // Layer 5: Transition flash opacity
  let flashOpacity = 0;
  let transitionColor = "#fff";
  if (layers.transitions && editPlan?.transitions?.length) {
    for (const tr of editPlan.transitions) {
      const half = (tr.duration || .24) * safeSpeed / 2;
      if (['flash','dip'].includes(tr.type) && Math.abs(editedTimeSec - tr.at) <= half) {
        transitionColor = tr.type === 'dip' ? '#000' : '#fff';
        flashOpacity = interpolate(
          Math.abs(editedTimeSec - tr.at),
          [0, half],
          [tr.type === 'dip' ? 1 : .42, 0],
          { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' },
        );
      }
    }
  }

  // Layer 2: Mapped captions
  const mappedWords = useMemo(
    () => mapCaptionsToEditedTimeline(captions, keepSegments),
    [captions, keepSegments],
  );

  const chunkSize = customStyle?.chunk_size || (
    subtitleStyle === 'impact_1word' || subtitleStyle === 'big_center_word'
      ? 1
      : subtitleStyle === 'hormozi_pop' || subtitleStyle === 'neon_cyber'
      ? 3
      : 4);

  let activeChunk: MappedWord[] = [];
  let activeWordIdx = -1;
  for (let i = 0; i < mappedWords.length; i += chunkSize) {
    const chunk = mappedWords.slice(i, i + chunkSize);
    const cStart = chunk[0].start;
    const cEnd = chunk[chunk.length - 1].end;
    if (editedTimeSec >= cStart - 0.04 && editedTimeSec <= cEnd + 0.08) {
      activeChunk = chunk;
      activeWordIdx = chunk.findIndex(
        (w) => editedTimeSec >= w.start - 0.02 && editedTimeSec <= w.end + 0.05,
      );
      if (activeWordIdx === -1) activeWordIdx = chunk.length - 1;
      break;
    }
  }

  const isCenter =
    subtitleStyle === 'impact_1word' ||
    subtitleStyle === 'big_center_word' ||
    subtitleStyle === 'boxed_highlight' ||
    subtitleStyle === 'hormozi_pop';

  const activeColor = customStyle?.primary_color || (
    subtitleStyle === 'hormozi_pop'
      ? '#A3FF00'
      : subtitleStyle === 'neon_cyber'
      ? '#FF2EF5'
      : subtitleStyle === 'neon_glow' || subtitleStyle === 'boxed_highlight'
      ? '#00F0FF'
      : subtitleStyle === 'active_box'
      ? '#FFFFFF'
      : '#FACC15');

  const wordPopScale = spring({
    frame: Math.max(0, frame % 12),
    fps,
    config: { damping: 14, stiffness: 220 },
  });

  const activeBroll =
    layers.broll &&
    editPlan?.broll?.find(
      (b) => editedTimeSec >= b.start && editedTimeSec <= b.end,
    );

  return (
    <AbsoluteFill style={{ backgroundColor: '#09090b', overflow: 'hidden' }}>
      {(card||portrait)&&<AbsoluteFill style={{background:portrait?paper:design?.id==='lagoon'?'#06404a':'#631d13',
        alignItems:'center',paddingTop:200,fontWeight:900,fontSize:86,color:'#fff'}}>
        {portrait && <svg aria-hidden="true" viewBox="0 0 1080 1920" style={{position:'absolute',inset:0,width:'100%',height:'100%'}}>
          {(Object.hasOwn(vectors,artKey)?vectors[artKey as keyof typeof vectors]:[])?.map((item,i)=>{
            const t=now-portrait.start-item.delay;
            if(t<0)return null;
            const delta=1-Math.min(1,t/.34);
            const tilt=item.angle-(item.shift?12*Math.pow(1-Math.min(1,t/.42),.6):0);
            const main=mainInks[portrait.motif||'']||'#d51f43';
            const fill=portrait.paper
              ? (item.color==='#CC2044'?portrait.color:item.color==='#F7F5EF'?paper:darkPaper?'#F8FAFB':item.color)
              : item.color.toLowerCase()===main&&Object.hasOwn(paletteColors,portrait.palette||'')
              ?paletteColors[portrait.palette!]:item.color;
            return <path key={i} d={item.d} fill={fill}
              opacity={item.opacity*Math.min(1,t/.085,(portrait.start+portrait.seconds-now)/.12)}
              transform={`translate(${item.x+item.shift*delta} ${item.y+Math.abs(item.shift)*delta/2}) rotate(${-tilt})`}/>;
          })}
        </svg>}
        {card&&<div>{design?.headline||design?.text}</div>}
      </AbsoluteFill>}
      {/* Layer 1 + Layer 3: Base Video Segments with Punch-In Zoom & Filter */}
      <AbsoluteFill
        style={{
          transform: card?`scale(${.5+(design?.reduced?0:.03*Math.min(1,(now-cardStart)*3))}) rotate(-2deg)`:portrait?.paper?`translate(${portrait.layout==='right'?13:portrait.layout==='left'?-13:0}%,13%) scale(.74)`:portrait?'translateY(14%) scale(.72)':`scale(${zoomScale})`,
          border:card?'16px solid white':undefined,overflow:'hidden',
          filter: getCssFilter(colorFilter),
        }}
      >
        <Series>
          {(keepSegments.length ? keepSegments : [[0, 15] as [number, number]]).map(
            ([segS, segE], idx) => {
              const segDurSec = Math.max(0.1, (segE - segS) / safeSpeed);
              const durFrames = Math.max(1, Math.round(segDurSec * fps));
              return (
                <Series.Sequence key={`${idx}-${segS}-${segE}`} durationInFrames={durFrames}>
                  <Video
                    src={sourceUrl}
                    trimBefore={Math.max(0, Math.floor(segS * fps))}

                    playbackRate={safeSpeed}
                    style={{
                      width: '100%',
                      height: framing==='split'?'50%':framing==='screen'?'60%':'100%',
                      objectFit: framing==='fit'||framing==='screen'?'contain':'cover',
                      objectPosition: framing==='manual'?pin*100+'% center':framing==='split'?topPin*100+'% center':'center',
                    }}
                  />
                  {(framing==='split'||framing==='screen') && <Video muted src={sourceUrl}
                    trimBefore={Math.max(0, Math.floor(segS * fps))}
                    playbackRate={safeSpeed}
                    style={{position: 'absolute', bottom: 0, width: '100%', height:framing==='screen'?'40%':'50%',objectFit:'cover',objectPosition:(framing==='screen'?pin:bottomPin)*100+'% center'}}/>}
                </Series.Sequence>
              );
            },
          )}
        </Series>
      </AbsoluteFill>

      {/* Layer 4: B-Roll Cutaway Overlay */}
      {activeBroll && activeBroll.url && (
        <Sequence from={Math.round(activeBroll.start * fps / safeSpeed)} layout="none">
        <AbsoluteFill
          style={
            activeBroll.layout === 'card'
              ? {
                  top: 180,
                  left: 120,
                  right: 120,
                  height: 680,
                  borderRadius: 32,
                  overflow: 'hidden',
                  border: '6px solid rgba(255,255,255,0.2)',
                  boxShadow: '0 24px 60px rgba(0,0,0,0.65)',
                }
              : activeBroll.layout === 'split'
              ? { height: '50%', top: 0, overflow: 'hidden' }
              : {}
          }
        >
          <Video
            muted
            src={activeBroll.url.startsWith('/') ? API_BASE_URL + activeBroll.url : activeBroll.url}
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        </AbsoluteFill>
        </Sequence>
      )}

      {layers.music && editPlan.music?.file && (
        <Audio src={API_BASE_URL+'/api/sound/'+encodeURIComponent(editPlan.music.file)}
          volume={editPlan.music.volume} loop />
      )}
      {layers.sfx && editPlan.sfx.map(event=>(
        <Sequence key={event.id} from={Math.round(event.at*fps/safeSpeed)} durationInFrames={fps*2}>
          <Audio src={API_BASE_URL+'/api/sound/'+(['pop','hit'].includes(event.type)?event.type:'whoosh')}
            volume={event.volume}/>
        </Sequence>
      ))}
      {/* Layer 5: Transition Flash */}
      {flashOpacity > 0 && (
        <AbsoluteFill
          style={{
            backgroundColor: transitionColor,
            opacity: flashOpacity,
            pointerEvents: 'none',
          }}
        />
      )}

      {/* Layer 2: Moonshot Animated Captions */}
      {layers.captions && activeChunk.length > 0 && (
        <AbsoluteFill
          style={{
            justifyContent: customStyle?.position === 'top' ? 'flex-start' :
              (customStyle?.position === 'center' || (!customStyle && isCenter)) ? 'center' : 'flex-end',
            paddingTop: customStyle?.position === 'top' ? 160 : 0,
            alignItems: 'center',
            paddingLeft: 56,
            paddingRight: 56,
            paddingBottom: isCenter ? 0 : 210,
            pointerEvents: 'none',
          }}
        >
          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              justifyContent: 'center',
              gap: '14px 18px',
              backgroundColor:
                subtitleStyle === 'boxed_highlight'
                  ? 'rgba(0,0,0,0.72)'
                  : 'transparent',
              padding: subtitleStyle === 'boxed_highlight' ? '18px 28px' : '0px',
              borderRadius: 20,
            }}
          >
            {activeChunk.map((w, idx) => {
              const isActive = idx === activeWordIdx;
              const isRevealed =
                subtitleStyle !== 'word_reveal' || idx <= activeWordIdx;
              if (!isRevealed) return null;

              const scale =
                isActive &&
                (subtitleStyle === 'hormozi_pop' ||
                  subtitleStyle === 'impact_1word' ||
                  subtitleStyle === 'neon_cyber')
                  ? 1 + 0.14 * wordPopScale
                  : 1;

              const upper =
                subtitleStyle === 'hormozi_pop' ||
                subtitleStyle === 'impact_1word' ||
                subtitleStyle === 'bold_karaoke_yellow';

              return (
                <span
                  key={`${w.word}-${idx}`}
                  style={{
                    fontFamily:
                      subtitleStyle === 'bebas_impact'
                        ? 'var(--font-bebas), sans-serif'
                        : subtitleStyle === 'impact_1word'
                        ? 'var(--font-anton), sans-serif'
                        : subtitleStyle === 'space_tech'
                        ? 'var(--font-space), sans-serif'
                        : subtitleStyle === 'word_reveal'
                        ? 'var(--font-poppins), sans-serif'
                        : subtitleStyle === 'editorial_bold' || subtitleStyle === 'clean_creator'
                        ? 'var(--font-jakarta), sans-serif'
                        : 'var(--font-montserrat), var(--font-inter), sans-serif',
                    fontWeight: 900,
                    fontSize: customStyle?.font_size || (
                      subtitleStyle === 'impact_1word' ||
                      subtitleStyle === 'big_center_word'
                        ? 108
                        : subtitleStyle === 'hormozi_pop'
                        ? 78
                        : subtitleStyle === 'editorial_bold' ? 88 : subtitleStyle === 'clean_creator' ? 80 : 68),
                    lineHeight: 1.12,
                    color: isActive ? activeColor : customStyle?.secondary_color || '#FFFFFF',
                    backgroundColor:
                      isActive && subtitleStyle === 'active_box'
                        ? '#4F46E5'
                        : 'transparent',
                    padding:
                      isActive && subtitleStyle === 'active_box'
                        ? '4px 14px'
                        : '0px',
                    borderRadius: 12,
                    transform: `scale(${scale})`,
                    textShadow:
                      subtitleStyle === 'neon_cyber' ||
                      subtitleStyle === 'neon_glow'
                        ? `0 0 22px ${activeColor}, 0 4px 10px rgba(0,0,0,0.95)`
                        : '0 6px 14px rgba(0,0,0,0.95), -3px -3px 0 #000, 3px -3px 0 #000, -3px 3px 0 #000, 3px 3px 0 #000',
                    textTransform: upper ? 'uppercase' : 'none',
                  }}
                >
                  {w.word}
                </span>
              );
            })}
          </div>
        </AbsoluteFill>
      )}

      {design&&design.emphasis!==false&&design.beats_fx?.map(cue=>now>=cue.start&&now<cue.start+1.37&&
        <div key={cue.start} style={{position:'absolute',top:design.accent_position==='upper'?'13%':'58%',width:'100%',textAlign:'center',fontSize:100,fontWeight:900,color:'#fff',textShadow:'0 3px 8px #000'}}>{design.phrases?.[cue.source||cue.text]??cue.text}</div>)}
      {editPlan.layers.titles!==false && editPlan.title_fx?.map((title, index) => {
        if(now<title.start||now>=title.start+title.seconds)return null;
        const progress=design?.reduced?1:Math.min(1,(now-title.start)*4,(title.start+title.seconds-now)*7);
        return (
        <div key={index} style={{position: 'absolute', top: title.position + '%', width: '100%', textAlign: 'center',
          color: title.color, fontSize: title.size, fontWeight: 900, fontFamily: title.font,
          opacity:progress,transform:`translateY(-50%) rotate(${title.tilt||0}deg) scale(${.82+.18*progress})`, textShadow: title.motif?'none':'0 4px 12px #101010'}}>{title.text}</div>
      )})}
    </AbsoluteFill>
  );
};

