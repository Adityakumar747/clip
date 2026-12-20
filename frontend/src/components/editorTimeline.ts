import type { EditPlan } from '@/lib/constants';

type Span = [number, number];
export type Framing = 'auto' | 'center' | 'manual' | 'speaker' | 'split' | 'fit' | 'screen';

// The start of a beat at a cut belongs to the next retained shot.
export function sourceAt(seconds: number, segments: Span[]) {
  let left = Math.max(0, seconds);
  for (const [start, end] of segments) {
    if (left < end - start - .00001) return start + left;
    left = Math.max(0, left - (end - start));
  }
  return segments.at(-1)?.[1] ?? 0;
}

// Effect times refer to the joined, 1x clip. Carry them through source time
// when an earlier passage is shortened, split or removed.
export function rebasePlan(plan: EditPlan, segments: Span[], originalSpeed=1, speed=originalSpeed): EditPlan {
  const before = plan.keep_segments;
  const unchanged = before?.length === segments.length &&
    before.every(([s, e], i) => s === segments[i][0] && e === segments[i][1]);
  // A manually shortened sentence can change its meaning. Discard the old analysis.
  const trimmedDirector = plan.creative_director ? {status:'timeline edited',scenes:[]} : undefined;
  const story = !unchanged && plan.story?.beats ? {...plan.story, beats: undefined} : plan.story;
  if (!before?.length || (speed === originalSpeed && unchanged)) {
    return {...plan, creative_director:unchanged?plan.creative_director:trimmedDirector, story, keep_segments: segments};
  }
  function source(time: number, rightEdge = false) {
    let left = Math.max(0, time);
    for (const [s, e] of before) {
      if (left < e - s || (rightEdge && left <= e - s)) return s + left;
      left -= e - s;
    }
    return before[before.length - 1][1];
  }
  function output(time: number) {
    let sum = 0;
    for (const [s, e] of segments) {
      if (time <= s) break;
      sum += Math.min(e, time) - s;
    }
    return Number(sum.toFixed(4));
  }
  function point<T extends {at: number}>(event: T) {
    const t = source(event.at);
    return segments.some(([s, e]) => t >= s && t < e)
      ? [{...event, at: output(t)}] : [];
  }
  function interval<T extends {start: number; end: number}>(event: T) {
    const start = output(source(event.start));
    const end = output(source(event.end, true));
    return end - start >= .05 ? [{...event, start, end}] : [];
  }
  // A title stores seconds on the final output clock. Other effects use the
  // source-speed edited clock, so translate both ends before applying speed.
  const title_fx=plan.title_fx?.flatMap(title=>{
    const start=output(source(title.start*originalSpeed))/speed;
    const end=output(source((title.start+title.seconds)*originalSpeed,true))/speed;
    if(end-start<.01)return [];
    return [{...title,start:+start.toFixed(4),seconds:Math.min(8,Math.max(1,+(end-start).toFixed(4)))}];
  });
  return {
    ...plan, creative_director:trimmedDirector, story, keep_segments: segments,
    ...(title_fx?{title_fx}:{}),
    ...(plan.framing_scenes?{framing_scenes:plan.framing_scenes.flatMap(interval)}:{}),
    zooms: (plan.zooms || []).flatMap(interval),
    broll: (plan.broll || []).flatMap(interval),
    sfx: (plan.sfx || []).flatMap(point),
    transitions: (plan.transitions || []).flatMap(point)
  };
}

export function emptyPlan(segments: Span[]): EditPlan {
  return {
    version: 1, vibe: 'clean', keep_segments: segments,
    layers: {clean_audio: true, captions: true, zooms: false, broll: false, transitions: false, sfx: false, music: false},
    zooms: [], broll: [], transitions: [], sfx: [],
    captions: {style: 'editorial_bold'}, music: {preset: 'none', volume: .15},
    clean_audio: {enabled: true, loudnorm: true}
  };
}
