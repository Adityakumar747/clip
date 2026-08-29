import os
import sys
from typing import Optional

# Ensure ffmpeg binary directory is included in PATH
try:
    import ffmpeg_downloader as ffdl
    ffmpeg_bin_dir = os.path.dirname(ffdl.ffmpeg_path)
    if ffmpeg_bin_dir not in os.environ.get("PATH", ""):
        os.environ["PATH"] = ffmpeg_bin_dir + os.pathsep + os.environ.get("PATH", "")
except Exception:
    pass

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.queue import create_job, get_job

app = FastAPI(title="AI Clipping Agent API", version="1.1.0")

# Enable CORS for frontend integration
origins = settings.CORS_ORIGINS.split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins if origins != ["*"] else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class JobCreateRequest(BaseModel):
    url: str
    clip_count: int = Field(default=10, ge=1, le=20)
    min_len: int = Field(default=15, ge=5, le=120)
    max_len: int = Field(default=60, ge=15, le=180)
    ai_provider: str = Field(default="groq", description="groq, gemini, or auto")
    ai_model: Optional[str] = Field(default=None, description="Optional model name override")
    subtitle_style: str = "bold_karaoke_yellow"
    color_filter: str = "none"
    auto_reframe: bool = True
    language: str = "auto"

@app.get("/")
def read_root():
    return {
        "message": "AI Clipping Agent API is active",
        "providers": {
            "groq_configured": bool(settings.GROQ_API_KEY),
            "gemini_configured": bool(settings.GEMINI_API_KEY),
            "default_provider": settings.DEFAULT_AI_PROVIDER
        }
    }

@app.get("/api/providers")
def get_providers():
    return {
        "groq": {
            "name": "Groq (Llama 3.3 70B)",
            "available": bool(settings.GROQ_API_KEY),
            "description": "Ultra-fast inference & low latency"
        },
        "gemini": {
            "name": "Google Gemini (Gemini 2.5 Flash)",
            "available": bool(settings.GEMINI_API_KEY),
            "description": "Deep reasoning, high-hook extraction & viral titles"
        }
    }

@app.post("/api/jobs")
def submit_job(payload: JobCreateRequest):
    job_id = create_job(payload.model_dump())
    return {"job_id": job_id, "status": "pending"}

@app.get("/api/jobs/{job_id}")
def check_job_status(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "job_id": job["job_id"],
        "status": job["status"],
        "progress": job["progress"],
        "requested_count": job["requested_count"],
        "actual_count": job["actual_count"],
        "notice": job.get("notice"),
        "error": job.get("error"),
        "clips": job.get("clips", []),
        "zip_download_url": job.get("zip_download_url")
    }

@app.get("/api/clips/{job_id}/{clip_filename}")
def download_clip(job_id: str, clip_filename: str):
    filepath = os.path.join(settings.STORAGE_DIR, job_id, clip_filename)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Clip file not found")
    return FileResponse(filepath, media_type="video/mp4", filename=clip_filename)

@app.get("/api/jobs/{job_id}/download-all")
def download_all_clips(job_id: str):
    filepath = os.path.join(settings.STORAGE_DIR, job_id, f"all_clips_{job_id}.zip")
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Zip file not found")
    return FileResponse(filepath, media_type="application/zip", filename=f"clipping_agent_{job_id}.zip")
