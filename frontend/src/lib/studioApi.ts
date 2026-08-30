import { API_BASE_URL, ClipMeta, MusicPreset } from './constants';

// ── Types ──────────────────────────────────────────────────────────────────

export interface ReRenderPayload {
  subtitle_style?: string;
  color_filter?: string;
  music_preset?: string;
  music_volume?: number;
  custom_music_path?: string;
  speed?: number;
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
