import { API_BASE_URL, JobParams, JobStatusResponse, SourceQualityResponse } from './constants';

export async function inspectSourceQuality(url: string): Promise<SourceQualityResponse> {
  const res = await fetch(`${API_BASE_URL}/api/source-quality`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to inspect source quality' }));
    throw new Error(err.detail || 'Failed to inspect source quality');
  }

  return res.json();
}

export async function submitClippingJob(params: JobParams): Promise<string> {
  const res = await fetch(`${API_BASE_URL}/api/jobs`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to create job' }));
    throw new Error(err.detail || 'Failed to submit clipping job');
  }

  const data = await res.json();
  return data.job_id;
}

export async function fetchJobStatus(jobId: string): Promise<JobStatusResponse> {
  const res = await fetch(`${API_BASE_URL}/api/jobs/${jobId}`);
  if (!res.ok) {
    throw new Error('Failed to fetch job status');
  }
  return res.json();
}

export async function resumeJob(jobId: string): Promise<{ job_id: string; status: string; progress: string }> {
  const res = await fetch(`${API_BASE_URL}/api/jobs/${jobId}/resume`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to resume job' }));
    throw new Error(err.detail || 'Failed to resume job');
  }

  return res.json();
}

export async function cancelJob(jobId: string): Promise<{ job_id: string; status: string; progress: string }> {
  const res = await fetch(`${API_BASE_URL}/api/jobs/${jobId}/cancel`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to cancel job' }));
    throw new Error(err.detail || 'Failed to cancel job');
  }

  return res.json();
}
