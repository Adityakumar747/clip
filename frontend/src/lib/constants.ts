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

export interface JobParams {
  url: string;
  clip_count: number;
  min_len: number;
  max_len: number;
  subtitle_style: string;
  color_filter: string;
  auto_reframe: boolean;
  language: string;
  ai_provider?: string;
  video_quality?: string;
  speed?: number;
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
  speed?: number;
  video_quality?: string;
  is_master_reel?: boolean;
  subtitle_style?: string;
  color_filter?: string;
  music_preset?: string;
  download_url: string;
  filepath?: string;
  updated_at?: number;
}

export interface ChunkInfo {
  current: number;
  total: number;
  message?: string;
}

export interface JobStatusResponse {
  job_id: string;
  status: 'pending' | 'downloading' | 'transcribing' | 'selecting_clips' | 'rendering' | 'done' | 'error' | 'cancelled';
  progress: string;
  requested_count: number;
  actual_count: number;
  notice?: string;
  error?: string;
  can_resume?: boolean;
  is_cancelled?: boolean;
  checkpoint_stage?: string;
  chunk_info?: ChunkInfo;
  clips: ClipMeta[];
  zip_download_url?: string;
}

export const SUBTITLE_STYLES = [
  {
    id: 'bold_karaoke_yellow',
    name: 'Bold Karaoke',
    desc: 'Yellow active word highlight, high contrast black outline',
    bg: 'bg-zinc-900',
    sampleText: 'VIRAL MOMENT',
    highlightColor: '#FACC15',
  },
  {
    id: 'minimal_white',
    name: 'Minimal White',
    desc: 'Clean Helvetica, elegant line-by-line subtle animation',
    bg: 'bg-zinc-900',
    sampleText: 'Clean Subtitles',
    highlightColor: '#FFFFFF',
  },
  {
    id: 'boxed_highlight',
    name: 'Boxed Cyan',
    desc: 'Cyan highlight with dark semi-transparent container box',
    bg: 'bg-zinc-900',
    sampleText: 'STANDOUT BOX',
    highlightColor: '#06B6D4',
  },
  {
    id: 'big_center_word',
    name: 'Big Center',
    desc: 'Huge single word centered screen for high impact',
    bg: 'bg-zinc-900',
    sampleText: 'BOOM!',
    highlightColor: '#38BDF8',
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
