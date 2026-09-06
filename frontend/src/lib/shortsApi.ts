import { API_BASE_URL } from './constants';

export interface CustomSubtitleOptions {
  font_family: string;
  font_size: number;
  primary_color: string;
  secondary_color: string;
  outline_color: string;
  outline_width: number;
  box_enabled: boolean;
  box_color: string;
  box_opacity: number;
  position: 'bottom' | 'center' | 'top';
  chunk_size: number;
}

export interface GeneratedScriptResponse {
  project_id: string;
  source_video_path: string;
  visual_summary: string;
  niche: string;
  scripts: {
    hook_text_en: string;
    hook_text_hi: string;
    title_en: string;
    title_hi: string;
    script_en: string;
    script_hi: string;
    tags: string[];
  };
}

export interface RenderShortsPayload {
  project_id?: string;
  source_video_path?: string;
  language: 'en' | 'hi';
  script_text: string;
  hook_text: string;
  title: string;
  niche: string;
  voice_key: string;
  sfx_type: 'whoosh' | 'pop' | 'hit' | 'none';
  fade_transition: boolean;
  music_preset: string;
  music_volume: number;
  color_filter: string;
  subtitle_style: CustomSubtitleOptions;
}

export interface RenderedShortResult {
  video_id: string;
  video_url: string;
  filename: string;
  duration: number;
  title: string;
  language: string;
  hook_text: string;
}

export interface ChannelItem {
  id: string;
  platform: 'youtube' | 'instagram';
  name: string;
  niche: string;
  target_audience: string;
  is_active: number;
  created_at: string;
}

export interface QueueItem {
  id: string;
  video_id: string;
  channel_id?: string;
  platform: 'youtube' | 'instagram';
  privacy: 'unlisted' | 'public' | 'private';
  scheduled_time?: string;
  status: 'pending' | 'uploading' | 'published' | 'failed';
  external_url?: string;
  log_message?: string;
  video_title?: string;
  language?: string;
  niche?: string;
  created_at: string;
}

export async function generateShortsScript(
  urlOrPath: string,
  niche: string = 'story',
  targetDuration: number = 30
): Promise<GeneratedScriptResponse> {
  const res = await fetch(`${API_BASE_URL}/api/shorts/generate-script`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      url_or_path: urlOrPath,
      niche,
      target_duration: targetDuration,
    }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to generate script' }));
    throw new Error(err.detail || 'Script generation failed');
  }

  return res.json();
}

export async function renderShortsVideo(payload: RenderShortsPayload): Promise<RenderedShortResult> {
  const res = await fetch(`${API_BASE_URL}/api/shorts/render`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to render short' }));
    throw new Error(err.detail || 'Rendering short failed');
  }

  return res.json();
}

export async function fetchRenderedVideos(): Promise<any[]> {
  const res = await fetch(`${API_BASE_URL}/api/rendered-videos`);
  if (!res.ok) return [];
  const data = await res.json();
  return data.videos || [];
}

export async function fetchChannels(): Promise<ChannelItem[]> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/channels`);
  if (!res.ok) return [];
  const data = await res.json();
  return data.channels || [];
}

export async function createChannel(channel: Partial<ChannelItem>): Promise<string> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/channels`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(channel),
  });
  const data = await res.json();
  return data.channel_id;
}

export async function fetchPublishQueue(): Promise<QueueItem[]> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/queue`);
  if (!res.ok) return [];
  const data = await res.json();
  return data.queue || [];
}

export async function scheduleBulkUpload(
  videoIds: string[],
  platform: 'youtube' | 'instagram' = 'youtube',
  channelId?: string,
  privacy: 'unlisted' | 'public' | 'private' = 'unlisted',
  timeSlot: string = 'daily_10pm'
): Promise<string[]> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/queue`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      video_ids: videoIds,
      platform,
      channel_id: channelId,
      privacy,
      time_slot: timeSlot,
    }),
  });
  const data = await res.json();
  return data.queue_ids || [];
}

export async function runSingleQueueUpload(queueId: string): Promise<any> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/queue/${queueId}/run`, {
    method: 'POST',
  });
  return res.json();
}

export async function runAllDueUploads(): Promise<any> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/run-all-due`, {
    method: 'POST',
  });
  return res.json();
}
