import {
  API_BASE_URL,
  ClipMeta,
  CustomSubtitleStyleConfig,
  EditPlan,
  EditableCaption,
  MusicPreset,
  ReviewCandidate,
} from './constants';

// ── Types ──────────────────────────────────────────────────────────────────

export interface ReRenderPayload {
  batch_fields?: string[];
  aspect_ratio?: '9:16'|'4:5'|'1:1'|'16:9';
  split_left_x?: number;
  split_right_x?: number;
  subtitle_style?: string;
  color_filter?: string;
  music_preset?: string;
  music_volume?: number;
  custom_music_path?: string;
  speed?: number;
  keep_segments?: [number, number][];
  start?: number;
  end?: number;
  hook_text?: string;
  title?: string;
  custom_subtitle_style?: CustomSubtitleStyleConfig | null;
  custom_captions?: EditableCaption[] | null;
  reframe_mode?: string;
  crop_offset_x?: number | null;
  video_quality?: string;
  end_card_thumbnail?: string | null;
  end_card_duration?: number;
  edit_plan?: EditPlan;
  reset_to_original?: boolean;
}

export interface WaveformPoint {
  t: number;
  amp: number;
}

export interface ClipEditorData {
  job_id: string;
  clip_index: number;
  is_candidate: boolean;
  source_url: string;
  source_duration: number;
  clip: ClipMeta;
  keep_segments: [number, number][];
  captions: EditableCaption[];
  waveform?: WaveformPoint[];
  silences?: [number, number][];
  edit_plan?: EditPlan;
  has_original_backup: boolean;
}

export interface VideoEditorData {
  video_id: string;
  source_url: string;
  source_duration: number;
  has_original_backup: boolean;
  keep_segments: [number, number][];
  captions: EditableCaption[];
  waveform?: WaveformPoint[];
  silences?: [number, number][];
  edit_plan?: EditPlan;
  video: {
    id: string;
    title: string;
    hook_text: string;
    duration: number;
    language: string;
    color_filter: string;
    music_preset: string;
    music_volume: number;
    speed: number;
    subtitle_style: string;
    custom_subtitle_style?: CustomSubtitleStyleConfig | null;
    apply_captions: boolean;
    end_card_thumbnail?: string | null;
    end_card_duration?: number;
    video_url: string;
  };
}

export interface VideoEditRenderPayload {
  keep_segments?: [number, number][];
  start?: number;
  end?: number;
  title?: string;
  hook_text?: string;
  subtitle_style?: string;
  custom_subtitle_style?: CustomSubtitleStyleConfig | null;
  custom_captions?: EditableCaption[] | null;
  apply_captions?: boolean;
  color_filter?: string;
  music_preset?: string;
  music_volume?: number;
  custom_music_path?: string;
  speed?: number;
  end_card_thumbnail?: string | null;
  end_card_duration?: number;
  edit_plan?: EditPlan;
  reset_to_original?: boolean;
}

export interface VideoEditRenderResult {
  status: 'edited' | 'restored';
  video_id: string;
  title: string;
  hook_text: string;
  duration: number;
  video_url: string;
  has_original_backup: boolean;
}

export interface ReRenderResult {
  status: 're_rendered';
  clip: ClipMeta;
}

export interface UploadMusicResult {
  filename: string;
  music_path: string;
  size_bytes: number;
}

export async function uploadBroll(file: File): Promise<{
  filepath: string; filename: string; duration: number; url: string;
}> {
  const body = new FormData();
  body.append('file', file);
  const res = await fetch(`${API_BASE_URL}/api/upload-broll`, { method: 'POST', body });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Could not upload this video.');
  }
  return res.json();
}

// ── API Helpers ────────────────────────────────────────────────────────────

/**
 * Fetch all available music presets from the backend.
 */
export async function fetchMusicPresets(): Promise<MusicPreset[]> {
  const res = await fetch(`${API_BASE_URL}/api/music-presets`);
  if (!res.ok) throw new Error('Failed to fetch music presets');
  const data = await res.json();
  return data.presets as MusicPreset[];
}

/**
 * Upload a custom audio file and receive a server-side path to use in re-render.
 */
export async function uploadMusic(file: File): Promise<UploadMusicResult> {
  const formData = new FormData();
  formData.append('file', file);

  const res = await fetch(`${API_BASE_URL}/api/upload-music`, {
    method: 'POST',
    body: formData,
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Upload failed' }));
    throw new Error(err.detail || 'Failed to upload music file');
  }
  return res.json();
}

/**
 * Re-render a single clip with new style/music settings. Runs synchronously (~5-15s).
 */
export async function reRenderClip(
  jobId: string,
  clipIndex: number,
  payload: ReRenderPayload
): Promise<ClipMeta> {
  const res = await fetch(`${API_BASE_URL}/api/clips/${jobId}/${clipIndex}/re-render`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Re-render failed' }));
    throw new Error(err.detail || 'Re-render failed');
  }
  const data: ReRenderResult = await res.json();
  return data.clip;
}

/**
 * Trigger a batch re-render of all clips with new style settings.
 * Runs in background — poll /api/jobs/{jobId} for progress.
 */
export async function reRenderAllClips(
  jobId: string,
  payload: ReRenderPayload
): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/jobs/${jobId}/re-render-all`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Batch re-render failed' }));
    throw new Error(err.detail || 'Batch re-render failed');
  }
}

/**
 * Update only the title of a clip (metadata-only, no re-render).
 */
export async function updateClipTitle(
  jobId: string,
  clipIndex: number,
  title: string
): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/jobs/${jobId}/clips/${clipIndex}/title`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Title update failed' }));
    throw new Error(err.detail || 'Failed to update clip title');
  }
}

export async function fetchClipEditorData(
  jobId: string,
  clipIndex: number,
  isCandidate = false
): Promise<ClipEditorData> {
  const res = await fetch(
    `${API_BASE_URL}/api/jobs/${jobId}/clips/${clipIndex}/editor-data?candidate=${isCandidate ? 'true' : 'false'}`
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to load editor data' }));
    throw new Error(err.detail || 'Failed to load editor data');
  }
  return res.json();
}

export async function renderReviewedClips(
  jobId: string,
  candidates: ReviewCandidate[]
): Promise<{ job_id: string; status: string; progress: string }> {
  const res = await fetch(`${API_BASE_URL}/api/jobs/${jobId}/render-reviewed`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ candidates }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to start reviewed render' }));
    throw new Error(err.detail || 'Failed to start reviewed render');
  }
  return res.json();
}

export async function fetchVideoEditorData(videoId: string): Promise<VideoEditorData> {
  const res = await fetch(`${API_BASE_URL}/api/videos/${videoId}/editor-data`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to load video editor data' }));
    throw new Error(err.detail || 'Failed to load video editor data');
  }
  return res.json();
}

export async function editAndReRenderVideo(
  videoId: string,
  payload: VideoEditRenderPayload
): Promise<VideoEditRenderResult> {
  const res = await fetch(`${API_BASE_URL}/api/videos/${videoId}/edit-render`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Video re-render failed' }));
    throw new Error(err.detail || 'Video re-render failed');
  }
  return res.json();
}

export interface UploadThumbnailResult {
  filename: string;
  thumbnail_path: string;
  thumbnail_url: string;
  size_bytes: number;
}

export async function uploadThumbnail(file: File): Promise<UploadThumbnailResult> {
  const formData = new FormData();
  formData.append('file', file);

  const res = await fetch(`${API_BASE_URL}/api/upload-thumbnail`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Thumbnail upload failed' }));
    throw new Error(err.detail || 'Failed to upload thumbnail');
  }
  return res.json();
}

export async function renderSingleCandidate(
  jobId: string,
  clipIndex: number,
  candidate?: ReviewCandidate
): Promise<ClipMeta> {
  const res = await fetch(`${API_BASE_URL}/api/jobs/${jobId}/candidates/${clipIndex}/render`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ candidate }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Single clip render failed' }));
    throw new Error(err.detail || 'Single clip render failed');
  }
  const data = await res.json();
  return data.clip as ClipMeta;
}

export async function polishCaptionsToHinglish(
  captions: EditableCaption[],
  contextHint = ''
): Promise<EditableCaption[]> {
  const res = await fetch(`${API_BASE_URL}/api/captions/hinglish-polish`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ captions, context_hint: contextHint }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Hinglish conversion failed' }));
    throw new Error(err.detail || 'Hinglish conversion failed');
  }
  const data = await res.json();
  return data.captions as EditableCaption[];
}
