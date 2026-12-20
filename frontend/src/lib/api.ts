import { API_BASE_URL, JobParams, JobStatusResponse, SourceQualityResponse } from './constants';

type UploadedVideo = {filename:string;video_path:string;size_bytes:number;duration:number;width:number;height:number;has_audio:boolean};

async function transfer<T>(route:string, options:RequestInit, tries=3):Promise<T> {
  for(let n=0;;n++) {
    const response=await fetch(API_BASE_URL+'/api/'+route,options).catch(()=>null);
    if(response?.ok) return response.json();
    if((response && response.status<500)||n+1===tries) {
      const body=await response?.json().catch(()=>null);
      throw Error(typeof body?.detail==='string'?body.detail:'Transfer interrupted. Reselect the same video to resume.');
    }
    await new Promise(resolve=>setTimeout(resolve,400*(n+1)));
  }
}

export async function uploadVideo(file:File,onProgress?:(percent:number)=>void):Promise<UploadedVideo> {
  const info=await transfer<{free_bytes:number;max_upload_mb:number}>('capabilities',{cache:'no-store'});
  if(!file.size || file.size>info.max_upload_mb*1024*1024) throw Error('Select a non-empty video up to '+info.max_upload_mb+' MB. Split longer videos before uploading.');
  if(!globalThis.crypto?.subtle) {
    const form=new FormData();form.append('file',file);
    return transfer<UploadedVideo>('upload-video',{method:'POST',body:form},1);
  }
  const size=8*1024*1024, hashes:string[]=[];
  for(let offset=0;offset<file.size;offset+=size) {
    const data=await file.slice(offset,offset+size).arrayBuffer();
    const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',data));
    hashes.push(Array.from(hash,b=>b.toString(16).padStart(2,'0')).join(''));
    onProgress?.(Math.round(10*Math.min(file.size,offset+size)/file.size));
  }
  const init=()=>transfer<{id:string;offset:number;result?:UploadedVideo}>('transfers',{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({filename:file.name,size:file.size,hashes})
  });
  let task=await init();
  let failures=0;
  while(task.offset<file.size){
    try {
      const part=await transfer<{offset:number}>('transfers/'+task.id+'?offset='+task.offset,
        {method:'PUT',body:file.slice(task.offset,task.offset+size)},1);
      task.offset=part.offset;
      failures=0;
    } catch(error) {
      if(++failures>2) throw error;
      task=await init();
    }
    onProgress?.(10+Math.round(88*task.offset/file.size));
  }
  const result=task.result??await transfer<UploadedVideo>('transfers/'+task.id+'/finish',{method:'POST'});
  onProgress?.(100);
  return result;
}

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
