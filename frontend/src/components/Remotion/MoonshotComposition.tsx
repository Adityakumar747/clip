'use client';

import React, { useMemo } from 'react';
import {
  AbsoluteFill,
  Series,
  Video,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { EditPlan, EditableCaption } from '@/lib/constants';

export interface MoonshotCompositionProps {
  sourceUrl: string;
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
  sourceUrl,
  keepSegments,
  captions,
  editPlan,
  subtitleStyle,
  colorFilter = 'none',
  speed = 1,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const safeSpeed = Math.max(0.25, Math.min(4, speed || 1));
  const editedTimeSec = (frame / fps) * safeSpeed;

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
      if (editedTimeSec >= z.start && editedTimeSec <= z.end) {
        const progress = interpolate(
          editedTimeSec,
          [z.start, z.start + 0.18, z.end - 0.18, z.end],
          [1, z.scale || 1.12, z.scale || 1.12, 1],
          { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' },
        );
        zoomScale = Math.max(zoomScale, progress);
      }
    }
  }

  // Layer 5: Transition flash opacity
  let flashOpacity = 0;
  if (layers.transitions && editPlan?.transitions?.length) {
    for (const tr of editPlan.transitions) {
      if (tr.type === 'flash' && Math.abs(editedTimeSec - tr.at) <= 0.12) {
        flashOpacity = interpolate(
          Math.abs(editedTimeSec - tr.at),
          [0, 0.12],
          [0.42, 0],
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

  const chunkSize =
    subtitleStyle === 'impact_1word' || subtitleStyle === 'big_center_word'
      ? 1
      : subtitleStyle === 'hormozi_pop' || subtitleStyle === 'neon_cyber'
      ? 3
      : 4;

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

  const activeColor =
    subtitleStyle === 'hormozi_pop'
      ? '#A3FF00'
      : subtitleStyle === 'neon_cyber'
      ? '#FF2EF5'
      : subtitleStyle === 'neon_glow' || subtitleStyle === 'boxed_highlight'
      ? '#00F0FF'
      : subtitleStyle === 'active_box'
      ? '#FFFFFF'
      : '#FACC15';

  const wordPopScale = spring({
    frame: Math.max(0, frame % 12),
    fps,
    config: { damping: 14, stiffness: 220 },
  });

  const activeSfx =
    layers.sfx &&
    editPlan?.sfx?.find((s) => Math.abs(editedTimeSec - s.at) <= 0.25);

  const activeBroll =
    layers.broll &&
    editPlan?.broll?.find(
      (b) => editedTimeSec >= b.start && editedTimeSec <= b.end,
    );

  return (
    <AbsoluteFill style={{ backgroundColor: '#09090b', overflow: 'hidden' }}>
      {/* Layer 1 + Layer 3: Base Video Segments with Punch-In Zoom & Filter */}
      <AbsoluteFill
        style={{
          transform: `scale(${zoomScale})`,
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
                    startFrom={Math.max(0, Math.floor(segS * fps))}
                    endAt={Math.max(1, Math.ceil(segE * fps))}
                    playbackRate={safeSpeed}
                    style={{
                      width: '100%',
                      height: '100%',
                      objectFit: 'cover',
                    }}
                  />
                </Series.Sequence>
              );
            },
          )}
        </Series>
      </AbsoluteFill>

      {/* Layer 4: B-Roll Cutaway Overlay */}
      {activeBroll && activeBroll.url && (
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
            src={activeBroll.url}
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        </AbsoluteFill>
      )}

      {/* Layer 5: Transition Flash */}
      {flashOpacity > 0 && (
        <AbsoluteFill
          style={{
            backgroundColor: '#ffffff',
            opacity: flashOpacity,
            pointerEvents: 'none',
          }}
        />
      )}

      {/* Layer 2: Moonshot Animated Captions */}
      {layers.captions && activeChunk.length > 0 && (
        <AbsoluteFill
          style={{
            justifyContent: isCenter ? 'center' : 'flex-end',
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
                    fontSize:
                      subtitleStyle === 'impact_1word' ||
                      subtitleStyle === 'big_center_word'
                        ? 108
                        : subtitleStyle === 'hormozi_pop'
                        ? 78
                        : 68,
                    lineHeight: 1.12,
                    color: isActive ? activeColor : '#FFFFFF',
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

      {/* Layer 6 HUD Badge when SFX triggers */}
      {activeSfx && (
        <div
          style={{
            position: 'absolute',
            top: 36,
            right: 36,
            background: 'rgba(79,70,229,0.85)',
            color: '#fff',
            fontSize: 24,
            fontWeight: 800,
            padding: '10px 18px',
            borderRadius: 999,
            border: '2px solid rgba(255,255,255,0.25)',
          }}
        >
          SFX: {activeSfx.type.toUpperCase()}
        </div>
      )}
    </AbsoluteFill>
  );
};

