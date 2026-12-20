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
  end_card_thumbnail?: string;
  end_card_duration?: number;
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

export interface RenderedVideo {
  id: string;
  project_id: string;
  language: string;
  title: string;
  hook_text: string;
  video_path: string;
  duration: number;
  niche: string;
  tags_json: string;
  custom_settings_json?: string;
  created_at: string;
  url: string;
}

export interface ChannelItem {
  id: string;
  platform: 'youtube' | 'instagram';
  name: string;
  niche: string;
  target_audience: string;
  configured: boolean;
  is_active: number;
  created_at: string;
}

export interface SchedulerStatus {
  worker_stale: boolean;
  last_tick: string | null;
  standalone_online?: boolean;
  standalone_tick?: string | null;
  missed_count: number;
  missed_ids: string[];
  upload_disabled: boolean;
  active: boolean;
  mode: string;
  pending_count: number;
  draft_count: number;
  published_count: number;
  failed_count: number;
  uploading_count: number;
  next_scheduled_time: string | null;
  next_video_title: string | null;
  next_platform: string | null;
  seconds_until_next: number | null;
}

export interface QueueItem {
  id: string;
  video_id: string;
  channel_id?: string;
  platform: 'youtube' | 'instagram';
  privacy: 'unlisted' | 'public' | 'private';
  scheduled_time?: string;
  timezone?: string;
  channel_name?: string;
  approved: number;
  published_at?: string;
  status: 'pending' | 'uploading' | 'published' | 'failed' | 'uncertain';
  external_url?: string;
  log_message?: string;
  video_title?: string;
  post_copy?: string | null;
  language?: string;
  niche?: string;
  created_at: string;
}

export interface VoiceItem {
  id: string;
  name: string;
  language: string;
  gender: string;
  pitch: string;
  rate: string;
  description: string;
}

// ==================
// SCRIPTS & RENDERING
// ==================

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

export async function fetchRenderedVideos(): Promise<RenderedVideo[]> {
  const res = await fetch(`${API_BASE_URL}/api/rendered-videos`);
  if (!res.ok) throw new Error('Cannot load the media library.');
  const data = await res.json();
  return data.videos || [];
}

export async function deleteRenderedVideo(videoId: string): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/rendered-videos/${videoId}`, {
    method: 'DELETE',
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to delete video' }));
    throw new Error(err.detail || 'Delete failed');
  }
}

// ==================
// TTS VOICES
// ==================

export async function fetchAvailableVoices(): Promise<Record<string, VoiceItem>> {
  const res = await fetch(`${API_BASE_URL}/api/tts/voices`);
  if (!res.ok) return {};
  const data = await res.json();
  return data.voices || {};
}

// ==================
// CHANNELS
// ==================

export async function fetchChannels(): Promise<ChannelItem[]> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/channels`);
  if (!res.ok) throw new Error('Cannot load accounts.');
  const data = await res.json();
  return data.channels || [];
}

export async function createChannel(channel: Partial<ChannelItem> & {credentials?: Record<string, string>}): Promise<string> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/channels`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(channel),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || 'Cannot add account.');
  return data.channel_id;
}

export async function deleteChannel(channelId: string): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/channels/${channelId}`, {
    method: 'DELETE',
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to delete channel' }));
    throw new Error(err.detail || 'Delete failed');
  }
}

export async function updateChannel(
  channelId: string,
  updates: Partial<ChannelItem> & { credentials?: Record<string, string> }
): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/channels/${channelId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(updates),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to update channel' }));
    throw new Error(err.detail || 'Update failed');
  }
}

export async function startYouTubeOAuth(channelId?: string, analytics=false): Promise<{ status: string; message: string }> {
  const params=new URLSearchParams();
  if(channelId)params.set('channel_id',channelId);
  if(analytics)params.set('analytics','true');
  const url=API_BASE_URL+'/api/publisher/youtube/start-oauth?'+params;
  const res = await fetch(url, { method: 'POST' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to start OAuth' }));
    throw new Error(err.detail || 'OAuth initiation failed');
  }
  return res.json();
}

// ==================
// PUBLISH QUEUE & SCHEDULER
// ==================

export async function fetchPublishQueue(): Promise<QueueItem[]> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/queue`);
  if (!res.ok) throw new Error('Cannot load the queue.');
  const data = await res.json();
  return data.queue || [];
}

export async function fetchSchedulerStatus(): Promise<SchedulerStatus> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/scheduler-status`);
  if (!res.ok) throw new Error('Cannot load automation status.');
  return res.json();
}

export async function setAutomation(enabled: boolean): Promise<SchedulerStatus> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/automation`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ enabled }),
  });
  if (!res.ok) throw new Error('Cannot change automation.');
  return res.json();
}

export interface ChannelRules {
  weekdays: number[];
  hours: number[];
  daily_cap: number;
  min_gap: number;
  timezone: string;
  visibility: QueueItem['privacy'];
}

export interface PostingPlan {
  dates: string[];
  timezone: string;
  one_time: boolean;
}

async function calendarRequest<T>(path:string,method = 'GET',body?:object | null): Promise<T> {
  const res=await fetch(API_BASE_URL+'/api/publisher/'+path,{
    method,cache:'no-store',
    ...(method==='GET'?{}:{headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  });
  const result=await res.json();
  if(!res.ok) throw Error(typeof result.detail==='string'? result.detail:'Check the dates, time zone and posting limits.');
  return result;
}

export function readRules(channel:string){
  return calendarRequest<ChannelRules | null>('rules/'+encodeURIComponent(channel));
}

export function saveRules(channel:string,policy:ChannelRules | null){
  return calendarRequest<ChannelRules | null>('rules/'+encodeURIComponent(channel),'PUT',policy);
}

export function planPosts(channel:string,body:{count:number;start?:string;missed?:string[];confirm?:string[]}){
  return calendarRequest<PostingPlan>('rules/'+encodeURIComponent(channel)+'/preview','POST',body);
}

export function setSnapshotSampling(enabled:boolean){
  return calendarRequest<{enabled:boolean}>('snapshots','PUT',{enabled});
}

export async function scheduleBulkUpload(
  videoIds: string[],
  platform: 'youtube' | 'instagram' = 'youtube',
  channelId?: string,
  privacy: 'unlisted' | 'public' | 'private' = 'unlisted',
  timeSlot: string = 'daily_10pm',
  startDateIso?: string,
  customIntervalHours?: number,
  approved = false,
  plan?: PostingPlan,
  copy?: Record<string,string>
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
      start_date_iso: startDateIso,
      custom_interval_hours: customIntervalHours,
      timezone_name: plan?.timezone || Intl.DateTimeFormat().resolvedOptions().timeZone,
      planned_times: plan?.dates,
      post_copy: copy,
      approved,
    }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || 'Cannot add to queue.');
  return data.queue_ids || [];
}

export async function deleteQueueItem(queueId: string): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/queue/${queueId}`, {
    method: 'DELETE',
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to delete queue item' }));
    throw new Error(err.detail || 'Delete failed');
  }
}

export async function runSingleQueueUpload(queueId: string): Promise<{result:{status:string;error?:string}}> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/queue/${queueId}/run`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({confirmed: true}),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || 'Cannot upload this video.');
  return data;
}

export async function runAllDueUploads(): Promise<{executed_count:number;results:unknown[]}> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/run-all-due`, {
    method: 'POST',
  });
  return res.json();
}

// ==================
// MANUAL IMPORT
// ==================


export async function importClipsFromJob(options: {
  job_id: string;
  clip_indices?: number[];
  niche?: string;
  language?: string;
  channel_id?: string;
  platform?: string;
  privacy?: string;
  auto_schedule?: boolean;
  time_slot?: string;
  start_date_iso?: string;
  custom_interval_hours?: number;
}): Promise<{
  status: string;
  imported_count: number;
  videos: { video_id: string; title: string; filename: string; duration: number; score?: number; url: string }[];
  errors: { clip_index?: number; error: string }[];
  scheduled_queue_ids: string[];
}> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/import-from-job`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      job_id: options.job_id,
      clip_indices: options.clip_indices,
      niche: options.niche || 'general',
      language: options.language || 'en',
      channel_id: options.channel_id,
      platform: options.platform || 'youtube',
      privacy: options.privacy || 'unlisted',
      auto_schedule: options.auto_schedule || false,
      time_slot: options.time_slot || 'daily_10pm',
      start_date_iso: options.start_date_iso,
      custom_interval_hours: options.custom_interval_hours,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to import clips' }));
    throw new Error(err.detail || 'Import from job failed');
  }
  return res.json();
}

export async function importVideoToPublisher(payload: {
  video_path: string;
  title: string;
  niche: string;
  language: string;
  channel_id?: string;
  platform: string;
  privacy: string;
  schedule_immediately?: boolean;
}): Promise<{ video_id: string; queue_id?: string; title: string }> {
  const res = await fetch(`${API_BASE_URL}/api/publisher/import-video`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to import video' }));
    throw new Error(err.detail || 'Import failed');
  }
  return res.json();
}

export async function importZipToPublisher(
  file: File,
  options: {
    niche: string;
    language: string;
    channel_id?: string;
    platform: string;
    privacy: string;
  }
): Promise<{ imported_count: number; videos: {video_id:string;title:string}[]; errors: {file:string;error:string}[] }> {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('niche', options.niche);
  formData.append('language', options.language);
  formData.append('channel_id', options.channel_id || '');
  formData.append('platform', options.platform);
  formData.append('privacy', options.privacy);

  const res = await fetch(`${API_BASE_URL}/api/publisher/import-zip`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to import ZIP' }));
    throw new Error(err.detail || 'ZIP import failed');
  }
  return res.json();
}

export async function uploadDirectVideos(
  files: File[],
  options: {
    niche?: string;
    language?: string;
    channel_id?: string;
    platform?: string;
    privacy?: string;
    auto_schedule?: boolean;
    time_slot?: string;
    start_date_iso?: string;
    custom_interval_hours?: number;
  }
): Promise<{
  status: string;
  imported_count: number;
  videos: { video_id: string; title: string; filename: string; duration: number; url: string }[];
  errors: {file:string;error:string}[];
  scheduled_queue_ids: string[];
}> {
  const formData = new FormData();
  files.forEach((file) => {
    formData.append('files', file);
  });
  if (options.niche) formData.append('niche', options.niche);
  if (options.language) formData.append('language', options.language);
  if (options.channel_id) formData.append('channel_id', options.channel_id);
  if (options.platform) formData.append('platform', options.platform);
  if (options.privacy) formData.append('privacy', options.privacy);
  if (options.auto_schedule) formData.append('auto_schedule', 'true');
  if (options.time_slot) formData.append('time_slot', options.time_slot);
  if (options.start_date_iso) formData.append('start_date_iso', options.start_date_iso);
  if (options.custom_interval_hours) formData.append('custom_interval_hours', String(options.custom_interval_hours));

  const res = await fetch(`${API_BASE_URL}/api/publisher/upload-videos`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to upload videos' }));
    throw new Error(err.detail || 'Upload failed');
  }
  return res.json();
}
