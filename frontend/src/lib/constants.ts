export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export interface MusicPreset {
  id: string;
  name: string;
  emoji: string;
  description: string;
}

export const PLAYBACK_SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 2] as const;
export type PlaybackSpeed = typeof PLAYBACK_SPEEDS[number];

export const VIDEO_QUALITIES = [
  {
    id: '1080p',
    name: '1080p Full HD',
    desc: 'Crisp 1080x1920 vertical Reels. Balanced speed & quality.',
    badge: 'Recommended',
    emoji: '🌟',
  },
  {
    id: '4k',
    name: '4K Ultra HD',
    desc: 'Max source resolution up to 4K (2160x3840). Ultra-sharp detail.',
    badge: 'Ultra Quality',
    emoji: '💎',
  },
  {
    id: '720p',
    name: '720p Fast HD',
    desc: 'Fastest download & render time. Ideal for quick batches.',
    badge: 'Fast',
    emoji: '⚡',
  },
  {
    id: 'best',
    name: 'Best Available',
    desc: 'Original source video bitrate & framerate without limits.',
    badge: 'Max Bitrate',
    emoji: '🚀',
  },
] as const;

export interface CustomSubtitleStyleConfig {
  font_family?: string;
  font_size?: number;
  primary_color?: string;
  secondary_color?: string;
  outline_color?: string;
  outline_width?: number;
  box_enabled?: boolean;
  box_color?: string;
  box_opacity?: number;
  position?: 'bottom' | 'center' | 'top';
  chunk_size?: number;
  glow_enabled?: boolean;
  glow_color?: string;
}

export interface EditableCaptionWord {
  word: string;
  start: number;
  end: number;
}

export interface EditableCaption {
  id: string;
  start: number;
  end: number;
  text: string;
  enabled: boolean;
  words?: EditableCaptionWord[];
}

export interface EditPlanZoom {
  id: string;
  start: number;
  end: number;
  scale: number;
  style: 'punch' | 'smooth' | string;
}

export interface EditPlanSfx {
  id: string;
  at: number;
  type: 'whoosh' | 'pop' | 'hit' | 'boom' | 'swoosh' | string;
  volume: number;
}

export interface EditPlanBroll {
  id: string;
  start: number;
  end: number;
  layout: 'fullscreen' | 'card' | 'split' | string;
  query?: string;
  url?: string;
}

export interface EditPlanTransition {
  id: string;
  at: number;
  type: 'flash' | 'cut' | string;
}

export interface EditPlan {
  version: number;
  vibe: string;
  layers: {
    clean_audio: boolean;
    captions: boolean;
    zooms: boolean;
    broll: boolean;
    transitions: boolean;
    sfx: boolean;
    music: boolean;
  };
  controls?: {
    zoom_intensity: string;
    sfx_intensity: string;
    broll_intensity: string;
    auto_clean_audio: boolean;
  };
  keep_segments: [number, number][];
  zooms: EditPlanZoom[];
  broll: EditPlanBroll[];
  transitions: EditPlanTransition[];
  sfx: EditPlanSfx[];
  captions: { style: string };
  music: { preset: string; volume: number };
  clean_audio: { enabled: boolean; loudnorm: boolean };
}

export interface JobParams {
  url: string;
  clip_count: number;
  min_len: number;
  max_len: number;
  subtitle_style: string;
  color_filter: string;
  auto_reframe: boolean;
  language: string;
  caption_prompt?: string;
  ai_provider?: string;
  video_quality?: string;
  speed?: number;
  review_before_render?: boolean;
  end_card_thumbnail?: string | null;
  end_card_duration?: number;
  zoom_intensity?: string;
  sfx_intensity?: string;
  broll_intensity?: string;
  auto_clean_audio?: boolean;
  edit_vibe?: string;
}

export interface SourceQualityResponse {
  source_type: 'url' | 'local';
  title: string;
  width: number;
  height: number;
  duration: number;
  best_quality: string;
  is_true_4k: boolean;
}

export interface ClipMeta {
  clip_id: string;
  clip_index?: number;
  title: string;
  alt_titles?: string[];
  description?: string;
  hashtags?: string[];
  hook_text: string;
  score: number;
  reason: string;
  duration: number;
  start?: number;
  end?: number;
  keep_segments?: [number, number][];
  speed?: number;
  video_quality?: string;
  is_master_reel?: boolean;
  subtitle_style?: string;
  custom_subtitle_style?: CustomSubtitleStyleConfig | null;
  custom_captions?: EditableCaption[] | null;
  color_filter?: string;
  music_preset?: string;
  music_volume?: number;
  reframe_mode?: 'auto' | 'center' | 'manual' | string;
  crop_offset_x?: number | null;
  end_card_thumbnail?: string | null;
  end_card_duration?: number;
  has_original_backup?: boolean;
  download_url: string;
  filepath?: string;
  updated_at?: number;
}

export interface ReviewCandidate {
  clip_index: number;
  title: string;
  alt_titles?: string[];
  description?: string;
  hashtags?: string[];
  hook_text: string;
  score: number;
  reason: string;
  start: number;
  end: number;
  keep_segments: [number, number][];
  duration: number;
  speed?: number;
  subtitle_style?: string;
  custom_subtitle_style?: CustomSubtitleStyleConfig | null;
  custom_captions?: EditableCaption[] | null;
  color_filter?: string;
  music_preset?: string;
  music_volume?: number;
  reframe_mode?: string;
  crop_offset_x?: number | null;
  end_card_thumbnail?: string | null;
  end_card_duration?: number;
  rendered_clip_url?: string;
  rendered_updated_at?: number;
  is_master_reel?: boolean;
  enabled: boolean;
}

export interface ChunkInfo {
  current: number;
  total: number;
  message?: string;
}

export interface JobStatusResponse {
  job_id: string;
  status: 'pending' | 'downloading' | 'transcribing' | 'selecting_clips' | 'awaiting_review' | 'rendering' | 're_rendering' | 'done' | 'error' | 'cancelled';
  progress: string;
  requested_count: number;
  actual_count: number;
  notice?: string;
  error?: string;
  can_resume?: boolean;
  is_cancelled?: boolean;
  checkpoint_stage?: string;
  chunk_info?: ChunkInfo;
  source_duration?: number;
  source_url?: string | null;
  review_candidates?: ReviewCandidate[];
  clips: ClipMeta[];
  zip_download_url?: string;
}

export const SUBTITLE_STYLES = [
  {
    id: 'editorial_bold',
    name: 'Editorial Gold',
    category: 'Popular',
    badge: 'TOP',
    desc: 'Plus Jakarta Sans with warm gold active word highlight',
    bg: 'bg-stone-900',
    sampleText: 'AAJ MAIN BATAUNGA',
    highlightColor: '#FBBF24',
    fontFamily: 'var(--font-jakarta), sans-serif',
  },
  {
    id: 'hormozi_pop',
    name: 'Hormozi Pop',
    category: 'Popular',
    badge: 'PRO',
    desc: 'Montserrat ExtraBold active word pop-bounce in crisp yellow',
    bg: 'bg-stone-900',
    sampleText: 'SABSE BADI MISTAKE',
    highlightColor: '#FACC15',
    fontFamily: 'var(--font-montserrat), sans-serif',
  },
  {
    id: 'bebas_impact',
    name: 'Bebas Tall',
    category: 'Impact',
    badge: 'NEW',
    desc: 'Tall condensed Bebas Neue caps, 2 punchy words per beat',
    bg: 'bg-stone-900',
    sampleText: 'GAME CHANGER',
    highlightColor: '#FDE047',
    fontFamily: 'var(--font-bebas), sans-serif',
  },
  {
    id: 'space_tech',
    name: 'Founder Tech',
    category: 'Hinglish & Desi',
    badge: 'NEW',
    desc: 'Space Grotesk word-by-word reveal for tech & startup Reels',
    bg: 'bg-stone-900',
    sampleText: 'YE TRICK DEKHO',
    highlightColor: '#38BDF8',
    fontFamily: 'var(--font-space), sans-serif',
  },
  {
    id: 'word_reveal',
    name: 'Word Reveal',
    category: 'Hinglish & Desi',
    badge: '',
    desc: 'Words appear one-by-one synced to speech in Poppins Black',
    bg: 'bg-stone-900',
    sampleText: 'STEP BY STEP',
    highlightColor: '#FBBF24',
    fontFamily: 'var(--font-poppins), sans-serif',
  },
  {
    id: 'active_box',
    name: 'Active Pill',
    category: 'Hinglish & Desi',
    badge: '',
    desc: 'Clean dark ink pill highlight on the active spoken word',
    bg: 'bg-stone-900',
    sampleText: 'SIMPLE HAI BHAI',
    highlightColor: '#FFFFFF',
    fontFamily: 'var(--font-inter), sans-serif',
  },
  {
    id: 'impact_1word',
    name: 'Impact 1-Word',
    category: 'Impact',
    badge: '',
    desc: 'Giant center-screen Anton caps, 1 punchy word per beat',
    bg: 'bg-stone-900',
    sampleText: 'BOOM!',
    highlightColor: '#FACC15',
    fontFamily: 'var(--font-anton), sans-serif',
  },
  {
    id: 'clean_creator',
    name: 'Clean Creator',
    category: 'Minimal',
    badge: '',
    desc: 'Crisp minimal white captions for podcasts & educators',
    bg: 'bg-stone-900',
    sampleText: 'Clean Hinglish',
    highlightColor: '#F4F4F5',
    fontFamily: 'var(--font-jakarta), sans-serif',
  },
  {
    id: 'bold_karaoke_yellow',
    name: 'Bold Karaoke',
    category: 'Popular',
    badge: '',
    desc: 'Yellow active word highlight, high contrast black outline',
    bg: 'bg-stone-900',
    sampleText: 'VIRAL MOMENT',
    highlightColor: '#FACC15',
    fontFamily: 'var(--font-montserrat), sans-serif',
  },
  {
    id: 'minimal_white',
    name: 'Minimal White',
    category: 'Minimal',
    badge: '',
    desc: 'Clean elegant line-by-line subtle animation',
    bg: 'bg-stone-900',
    sampleText: 'Clean Subtitles',
    highlightColor: '#FFFFFF',
    fontFamily: 'var(--font-inter), sans-serif',
  },
];

export const COLOR_FILTERS = [
  { id: 'none', name: 'Original', gradient: 'from-zinc-700 to-zinc-800' },
  { id: 'vibrant', name: 'Vibrant', gradient: 'from-pink-500 via-purple-500 to-indigo-500' },
  { id: 'warm', name: 'Warm', gradient: 'from-amber-500 via-orange-500 to-red-500' },
  { id: 'cool', name: 'Cool', gradient: 'from-cyan-500 via-blue-500 to-indigo-600' },
  { id: 'moody_bw', name: 'Moody B&W', gradient: 'from-zinc-400 via-zinc-700 to-black' },
  { id: 'cinematic_vignette', name: 'Cinematic', gradient: 'from-emerald-600 via-teal-700 to-slate-900' },
];
