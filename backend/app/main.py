import os
import sys
import uuid
import asyncio
import logging
from typing import Optional, List, Dict, Any

# Ensure ffmpeg binary directory is included in PATH
try:
    import ffmpeg_downloader as ffdl
    ffmpeg_bin_dir = os.path.dirname(ffdl.ffmpeg_path)
    if ffmpeg_bin_dir not in os.environ.get("PATH", ""):
        os.environ["PATH"] = ffmpeg_bin_dir + os.pathsep + os.environ.get("PATH", "")
except Exception:
    pass

from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.queue import (
    create_job, get_job, resume_job, cancel_job, re_render_clip, re_render_all_clips,
    get_job_source_path, get_job_source_duration, get_clip_editor_data, start_reviewed_render,
    render_single_candidate, jobs_db,
)
from app.pipeline.downloader import inspect_source_quality

logger = logging.getLogger(__name__)

app = FastAPI(title="AI Clipping Agent API", version="2.0.0")

# Enable CORS for frontend integration
origins = settings.CORS_ORIGINS.split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins if origins != ["*"] else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def start_autonomous_publisher_scheduler():
    """
    Autonomous Daily Publisher Background Worker.
    Continuously checks the database every 30 seconds for pending videos
    whose scheduled_time has arrived and publishes them automatically.
    """
    async def scheduler_loop():
        await asyncio.sleep(5)  # Wait initial boot
        while True:
            try:
                from app.pipeline.publisher.scheduler import run_due_scheduled_uploads
                due_res = run_due_scheduled_uploads()
                if due_res:
                    logger.info(f"[Auto-Scheduler] Successfully executed {len(due_res)} scheduled uploads.")
            except Exception as e:
                logger.error(f"[Auto-Scheduler] Error checking due uploads: {e}")
            await asyncio.sleep(30)

    asyncio.create_task(scheduler_loop())


class JobCreateRequest(BaseModel):
    url: str
    clip_count: int = Field(default=10, ge=1, le=80)
    min_len: int = Field(default=15, ge=5, le=120)
    max_len: int = Field(default=60, ge=15, le=180)
    ai_provider: str = Field(default="groq", description="groq, gemini, or auto")
    ai_model: Optional[str] = Field(default=None, description="Optional model name override")
    subtitle_style: str = "hormozi_pop"
    color_filter: str = "none"
    auto_reframe: bool = True
    language: str = "hinglish"
    caption_prompt: str = Field(default="", description="Optional names/glossary hint for accurate Hinglish/English captions")
    video_quality: str = Field(default="1080p", description="4k, 1080p, 720p, or best")
    speed: float = Field(default=1.0, ge=0.5, le=2.0, description="Video playback/render speed")
    music_preset: str = Field(default="none", description="Background music preset ID")
    music_volume: float = Field(default=0.15, ge=0.0, le=0.5)
    review_before_render: bool = Field(default=False, description="Pause after clip selection for timeline review")
    end_card_thumbnail: Optional[str] = Field(default=None, description="Optional promo thumbnail image path for last 5s")
    end_card_duration: float = Field(default=5.0, ge=1.0, le=15.0)
    zoom_intensity: str = Field(default="subtle", description="off, subtle, or dynamic")
    sfx_intensity: str = Field(default="light", description="off, light, or viral")
    broll_intensity: str = Field(default="off", description="off, balanced, or frequent")
    auto_clean_audio: bool = Field(default=True, description="Auto-trim silences & filler words + normalize voice")
    edit_vibe: str = Field(default="viral", description="viral, educate, podcast, or story")


class ReRenderRequest(BaseModel):
    subtitle_style: Optional[str] = None
    color_filter: Optional[str] = None
    music_preset: Optional[str] = None
    music_volume: Optional[float] = Field(default=None, ge=0.0, le=0.5)
    custom_music_path: Optional[str] = None
    speed: Optional[float] = Field(default=None, ge=0.5, le=2.0)
    keep_segments: Optional[List[List[float]]] = None
    start: Optional[float] = None
    end: Optional[float] = None
    hook_text: Optional[str] = None
    title: Optional[str] = None
    custom_subtitle_style: Optional[Dict[str, Any]] = None
    custom_captions: Optional[List[Dict[str, Any]]] = None
    reframe_mode: Optional[str] = None
    crop_offset_x: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    video_quality: Optional[str] = None
    end_card_thumbnail: Optional[str] = None
    end_card_duration: Optional[float] = Field(default=None, ge=1.0, le=15.0)
    edit_plan: Optional[Dict[str, Any]] = None
    reset_to_original: bool = False


class ReviewedRenderRequest(BaseModel):
    candidates: List[Dict[str, Any]]


class CandidateRenderRequest(BaseModel):
    candidate: Optional[Dict[str, Any]] = None


class HinglishPolishRequest(BaseModel):
    captions: List[Dict[str, Any]]
    context_hint: str = ""


class VideoEditRenderRequest(BaseModel):
    keep_segments: Optional[List[List[float]]] = None
    start: Optional[float] = None
    end: Optional[float] = None
    title: Optional[str] = None
    hook_text: Optional[str] = None
    subtitle_style: str = "bold_karaoke_yellow"
    custom_subtitle_style: Optional[Dict[str, Any]] = None
    custom_captions: Optional[List[Dict[str, Any]]] = None
    apply_captions: bool = False
    color_filter: str = "none"
    music_preset: str = "none"
    music_volume: float = Field(default=0.15, ge=0.0, le=0.5)
    custom_music_path: Optional[str] = None
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    end_card_thumbnail: Optional[str] = None
    end_card_duration: float = Field(default=5.0, ge=1.0, le=15.0)
    reset_to_original: bool = False


class SourceQualityRequest(BaseModel):
    url: str


@app.get("/")
def read_root():
    return {
        "message": "AI Clipping Agent API v2.0 is active",
        "providers": {
            "groq_configured": bool(settings.GROQ_API_KEY),
            "gemini_configured": bool(settings.GEMINI_API_KEY),
            "default_provider": settings.DEFAULT_AI_PROVIDER,
        }
    }


@app.post("/api/source-quality")
def check_source_quality(payload: SourceQualityRequest):
    if not payload.url.strip():
        raise HTTPException(status_code=400, detail="Source URL or file path is required.")
    try:
        return inspect_source_quality(payload.url.strip())
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not inspect source quality: {str(e)}")


@app.get("/api/providers")
def get_providers():
    return {
        "groq": {
            "name": "Groq (Qwen 27B / Llama 70B)",
            "available": bool(settings.GROQ_API_KEY),
            "description": "Ultra-fast inference & low latency"
        },
        "gemini": {
            "name": "Google Gemini (Gemini 2.5 Flash)",
            "available": bool(settings.GEMINI_API_KEY),
            "description": "Deep reasoning, high-hook extraction & viral titles"
        }
    }


@app.get("/api/music-presets")
def list_music_presets():
    """Returns all available background music presets."""
    from app.pipeline.music import get_preset_list
    return {"presets": get_preset_list()}


@app.post("/api/upload-music")
async def upload_music(file: UploadFile = File(...)):
    """
    Accepts a user-uploaded audio file (MP3/WAV/M4A) and returns a
    temporary server-side path to use as custom_music_path in re-render requests.
    """
    allowed_types = {"audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav", "audio/mp4", "audio/m4a", "audio/ogg"}
    content_type = file.content_type or ""
    filename = file.filename or "upload"

    # Loose extension check as a fallback
    ext = os.path.splitext(filename)[-1].lower()
    if content_type not in allowed_types and ext not in (".mp3", ".wav", ".m4a", ".ogg", ".aac"):
        raise HTTPException(status_code=400, detail="Unsupported audio format. Please upload MP3, WAV, M4A, OGG, or AAC.")

    music_dir = os.path.join(settings.STORAGE_DIR, "uploaded_music")
    os.makedirs(music_dir, exist_ok=True)

    unique_name = f"{uuid.uuid4().hex[:8]}_{filename}"
    save_path = os.path.join(music_dir, unique_name)

    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    return {
        "filename": unique_name,
        "music_path": save_path,
        "size_bytes": len(content),
    }


@app.post("/api/upload-video")
async def upload_video(file: UploadFile = File(...)):
    """
    Accepts a user-uploaded video file (MP4/MKV/MOV/WEBM) and saves it to storage.
    Returns the absolute path to supply to /api/jobs.
    """
    filename = file.filename or "uploaded_video.mp4"
    ext = os.path.splitext(filename)[-1].lower()
    if ext not in (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"):
        raise HTTPException(status_code=400, detail="Unsupported video format. Please upload MP4, MOV, MKV, or WEBM.")

    video_dir = os.path.join(settings.STORAGE_DIR, "uploaded_videos")
    os.makedirs(video_dir, exist_ok=True)

    unique_name = f"{uuid.uuid4().hex[:8]}_{filename}"
    save_path = os.path.join(video_dir, unique_name)

    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    return {
        "filename": unique_name,
        "video_path": os.path.abspath(save_path),
        "size_bytes": len(content),
    }


@app.post("/api/upload-thumbnail")
async def upload_thumbnail(file: UploadFile = File(...)):
    """
    Accepts an image file (JPG/PNG/WEBP) for the end-card promo overlay
    and returns the server path + preview URL.
    """
    filename = os.path.basename(file.filename or "promo_thumb.jpg")
    ext = os.path.splitext(filename)[-1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp"):
        raise HTTPException(status_code=400, detail="Unsupported image format. Please upload JPG, PNG, or WEBP.")

    thumb_dir = os.path.join(settings.STORAGE_DIR, "thumbnails")
    os.makedirs(thumb_dir, exist_ok=True)

    unique_name = f"{uuid.uuid4().hex[:8]}_{filename}"
    save_path = os.path.join(thumb_dir, unique_name)

    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    return {
        "filename": unique_name,
        "thumbnail_path": os.path.abspath(save_path),
        "thumbnail_url": f"/api/thumbnails/{unique_name}",
        "size_bytes": len(content),
    }


@app.get("/api/thumbnails/{filename}")
def serve_thumbnail(filename: str):
    safe_name = os.path.basename(filename)
    filepath = os.path.join(settings.STORAGE_DIR, "thumbnails", safe_name)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    return FileResponse(filepath)


@app.post("/api/jobs")
def submit_job(payload: JobCreateRequest):
    job_id = create_job(payload.model_dump())
    return {"job_id": job_id, "status": "pending"}


@app.post("/api/jobs/{job_id}/resume")
def resume_clipping_job(job_id: str):
    """
    Resumes an interrupted or failed clipping job from its exact saved checkpoint.
    """
    try:
        updated_job = resume_job(job_id)
        return {"job_id": job_id, "status": updated_job["status"], "progress": updated_job["progress"]}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to resume job: {str(e)}")


@app.post("/api/jobs/{job_id}/cancel")
def cancel_clipping_job(job_id: str):
    """
    Immediately cancels/stops an active clipping job.
    The background pipeline will detect the flag and exit cleanly at the next safe checkpoint.
    """
    try:
        updated_job = cancel_job(job_id)
        return {"job_id": job_id, "status": updated_job.get("status", "cancelled"), "progress": updated_job.get("progress", "Process stopped by user.")}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to cancel job: {str(e)}")


@app.get("/api/jobs/{job_id}")
def check_job_status(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Strip private cache keys before returning to client
    clips = [
        {k: v for k, v in clip.items() if not k.startswith("_")}
        for clip in job.get("clips", [])
    ]
    source_path = get_job_source_path(job_id)
    source_duration = get_job_source_duration(job) if source_path else 0.0

    return {
        "job_id": job["job_id"],
        "status": job["status"],
        "progress": job["progress"],
        "requested_count": job.get("requested_count", 0),
        "actual_count": job.get("actual_count", 0),
        "notice": job.get("notice"),
        "error": job.get("error"),
        "can_resume": job.get("can_resume", False),
        "is_cancelled": job.get("is_cancelled", False),
        "checkpoint_stage": job.get("checkpoint_stage", "pending"),
        "chunk_info": job.get("chunk_info"),
        "source_duration": source_duration,
        "source_url": f"/api/jobs/{job_id}/source" if source_path else None,
        "review_candidates": job.get("review_candidates", []),
        "clips": clips,
        "zip_download_url": job.get("zip_download_url")
    }


@app.get("/api/jobs/{job_id}/source")
def stream_job_source(job_id: str):
    """Streams the cached source video with byte-range support for timeline scrubbing."""
    source_path = get_job_source_path(job_id)
    if not source_path or not os.path.exists(source_path):
        raise HTTPException(status_code=404, detail="Source video not found")
    return FileResponse(
        source_path,
        media_type="video/mp4",
        filename=f"{job_id}_source.mp4",
        headers={
            "Accept-Ranges": "bytes",
            "Cache-Control": "no-cache",
        }
    )


@app.get("/api/jobs/{job_id}/clips/{clip_index}/editor-data")
def fetch_clip_editor_data(job_id: str, clip_index: int, candidate: bool = False):
    """Returns source metadata, timeline segments, and editable captions for the timeline editor."""
    try:
        return get_clip_editor_data(job_id, clip_index, is_candidate=candidate)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load editor data: {str(e)}")


@app.get("/api/broll/{filename}")
def serve_broll_clip(filename: str):
    """Serves cached Pexels B-roll clips for Remotion Player live preview."""
    safe_name = os.path.basename(filename)
    broll_path = os.path.join(settings.STORAGE_DIR, "broll_cache", safe_name)
    if not os.path.exists(broll_path):
        raise HTTPException(status_code=404, detail="B-roll clip not found")
    return FileResponse(broll_path, media_type="video/mp4")


@app.post("/api/captions/hinglish-polish")
def polish_captions_to_hinglish(payload: HinglishPolishRequest):
    """
    Converts Devanagari Hindi or rough ASR caption blocks into crisp, natural Romanized Hinglish
    while preserving timestamps and alignment.
    """
    from app.pipeline.transcriber import convert_segments_to_hinglish
    try:
        polished = convert_segments_to_hinglish(
            payload.captions,
            context_hint=payload.context_hint,
            force=True,
        )
        return {"captions": polished}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Hinglish polish failed: {str(e)}")


@app.post("/api/jobs/{job_id}/render-reviewed")
def render_reviewed_clips(job_id: str, payload: ReviewedRenderRequest):
    """Starts FFmpeg rendering for clips customized during pre-render timeline review."""
    try:
        updated_job = start_reviewed_render(job_id, payload.candidates)
        return {"job_id": job_id, "status": updated_job["status"], "progress": updated_job["progress"]}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start reviewed render: {str(e)}")


@app.post("/api/jobs/{job_id}/candidates/{clip_index}/render")
def render_single_reviewed_candidate(job_id: str, clip_index: int, payload: CandidateRenderRequest = CandidateRenderRequest()):
    """
    Immediately renders ONLY a single clip from the pre-render review list
    so the user can edit & render one clip at a time right away.
    """
    try:
        clip_meta = render_single_candidate(job_id, clip_index, candidate_override=payload.candidate)
        public_clip = {k: v for k, v in clip_meta.items() if not k.startswith("_")}
        return {"status": "rendered", "clip": public_clip}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Single candidate render failed: {str(e)}")


@app.get("/api/clips/{job_id}/{clip_filename}")
def download_clip(job_id: str, clip_filename: str):
    filepath = os.path.join(settings.STORAGE_DIR, job_id, clip_filename)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Clip file not found")
    return FileResponse(
        filepath,
        media_type="video/mp4",
        filename=clip_filename,
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
            "Accept-Ranges": "bytes"
        }
    )


@app.get("/api/jobs/{job_id}/download-all")
def download_all_clips(job_id: str):
    filepath = os.path.join(settings.STORAGE_DIR, job_id, f"all_clips_{job_id}.zip")
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Zip file not found")
    return FileResponse(filepath, media_type="application/zip", filename=f"clipping_agent_{job_id}.zip")


@app.post("/api/clips/{job_id}/{clip_index}/re-render")
def re_render_single_clip(job_id: str, clip_index: int, payload: ReRenderRequest):
    """
    Re-renders a single clip with new subtitle style, color filter, music, and/or speed settings.
    Returns updated clip metadata. Runs synchronously (fast, ~5-15s).
    """
    try:
        updated_clip = re_render_clip(
            job_id=job_id,
            clip_index=clip_index,
            subtitle_style=payload.subtitle_style,
            color_filter=payload.color_filter,
            music_preset=payload.music_preset,
            music_volume=payload.music_volume,
            custom_music_path=payload.custom_music_path,
            speed=payload.speed,
            keep_segments=payload.keep_segments,
            start=payload.start,
            end=payload.end,
            hook_text=payload.hook_text,
            title=payload.title,
            custom_subtitle_style=payload.custom_subtitle_style,
            custom_captions=payload.custom_captions,
            reframe_mode=payload.reframe_mode,
            crop_offset_x=payload.crop_offset_x,
            video_quality=payload.video_quality,
            end_card_thumbnail=payload.end_card_thumbnail,
            end_card_duration=payload.end_card_duration,
            edit_plan=payload.edit_plan,
            reset_to_original=payload.reset_to_original,
        )
        # Strip private keys
        public_clip = {k: v for k, v in updated_clip.items() if not k.startswith("_")}
        return {"status": "re_rendered", "clip": public_clip}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Re-render failed: {str(e)}")


@app.post("/api/jobs/{job_id}/re-render-all")
def re_render_all(job_id: str, payload: ReRenderRequest, background_tasks: BackgroundTasks):
    """
    Batch re-renders ALL clips in a job with the same new style/speed settings.
    Runs in background. Poll /api/jobs/{job_id} status for updates.
    """
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job["status"] not in ("done",):
        raise HTTPException(status_code=400, detail=f"Job must be in 'done' state. Currently: {job['status']}")

    def _run():
        try:
            re_render_all_clips(
                job_id=job_id,
                subtitle_style=payload.subtitle_style,
                color_filter=payload.color_filter,
                music_preset=payload.music_preset,
                music_volume=payload.music_volume,
                custom_music_path=payload.custom_music_path,
                speed=payload.speed,
                end_card_thumbnail=payload.end_card_thumbnail,
                end_card_duration=payload.end_card_duration,
            )
        except Exception as e:
            logger_local = __import__("logging").getLogger(__name__)
            logger_local.error(f"Background re-render-all failed: {e}")

    background_tasks.add_task(_run)
    return {"status": "re_rendering", "message": "Batch re-render started. Poll /api/jobs/{job_id} for progress."}


class TitleUpdateRequest(BaseModel):
    title: str


@app.patch("/api/jobs/{job_id}/clips/{clip_index}/title")
def update_clip_title(job_id: str, clip_index: int, payload: TitleUpdateRequest):
    """Metadata-only title update — no ffmpeg re-render needed."""
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    clips = job.get("clips", [])
    if clip_index < 1 or clip_index > len(clips):
        raise HTTPException(status_code=400, detail=f"Clip index {clip_index} out of range (Total clips: {len(clips)})")
    clips[clip_index - 1]["title"] = payload.title.strip()
    from app.queue import _save_job_to_disk
    _save_job_to_disk(job)
    return {"status": "updated", "title": clips[clip_index - 1]["title"]}


# ==========================================
# VIRAL SHORTS & REELS STUDIO ENDPOINTS
# ==========================================

class ShortsScriptRequest(BaseModel):
    url_or_path: str
    niche: str = Field(default="story", description="gaming, story, motivation, money, cartoon, general")
    target_duration: int = Field(default=30, ge=15, le=90)


class CustomSubtitleStyle(BaseModel):
    font_family: str = "Arial Black"
    font_size: int = 72
    primary_color: str = "#FFE600"
    secondary_color: str = "#FFFFFF"
    outline_color: str = "#000000"
    outline_width: int = 5
    box_enabled: bool = False
    box_color: str = "#000000"
    box_opacity: float = 0.7
    position: str = "bottom"
    chunk_size: int = 3


class ShortsRenderRequest(BaseModel):
    project_id: Optional[str] = None
    source_video_path: Optional[str] = None
    language: str = "en"  # "en" or "hi"
    script_text: str
    hook_text: str = ""
    title: str = ""
    niche: str = "story"
    voice_key: str = "en_us_christopher"
    sfx_type: str = "whoosh"  # "whoosh", "pop", "hit", "none"
    fade_transition: bool = True
    music_preset: str = "suspense"
    music_volume: float = 0.12
    color_filter: str = "none"
    subtitle_style: CustomSubtitleStyle = CustomSubtitleStyle()
    end_card_thumbnail: Optional[str] = None
    end_card_duration: float = Field(default=5.0, ge=1.0, le=15.0)


class ChannelCreateRequest(BaseModel):
    platform: str  # "youtube" or "instagram"
    name: str
    niche: str = "general"
    target_audience: str = "US"
    credentials: dict = {}


class ChannelUpdateRequest(BaseModel):
    name: Optional[str] = None
    niche: Optional[str] = None
    target_audience: Optional[str] = None
    credentials: Optional[dict] = None


class BulkScheduleRequest(BaseModel):
    video_ids: list[str]
    platform: str = "youtube"
    channel_id: Optional[str] = None
    privacy: str = "unlisted"
    time_slot: str = "daily_10pm"
    start_date_iso: Optional[str] = None
    custom_interval_hours: Optional[float] = None


class FeedbackLogRequest(BaseModel):
    hook_text: str
    niche: str
    language: str
    score: int = 8
    notes: Optional[str] = None


@app.get("/api/tts/voices")
def get_tts_voices():
    from app.pipeline.tts_engine import get_available_voices
    return {"voices": get_available_voices()}


@app.post("/api/shorts/generate-script")
def generate_shorts_script(payload: ShortsScriptRequest):
    """
    1. Downloads or resolves the input video.
    2. Analyzes actual video content accurately (no random stories).
    3. Generates synchronized Dual-Language (US English + Hindi) scripts starting with hooks.
    """
    raw_input = payload.url_or_path.strip()
    if not raw_input:
        raise HTTPException(status_code=400, detail="Video URL or file path is required.")

    # Check if input is a URL or local file
    video_path = raw_input
    source_url = None
    if raw_input.startswith("http://") or raw_input.startswith("https://"):
        source_url = raw_input
        from app.pipeline.downloader import download_video
        try:
            download_dir = os.path.join(settings.STORAGE_DIR, f"shorts_src_{uuid.uuid4().hex[:8]}")
            dl_info = download_video(raw_input, output_dir=download_dir, job_id="shorts_src", quality="1080p")
            video_path = dl_info["filepath"]
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to download source video: {str(e)}")
    elif not os.path.exists(video_path):
        raise HTTPException(status_code=404, detail=f"Source video path does not exist: {video_path}")

    # 1. Analyze video content accurately
    from app.pipeline.story_analyzer import analyze_video_content
    from app.pipeline.story_script import generate_dual_language_scripts
    from app.db import save_shorts_project

    visual_summary = analyze_video_content(video_path, niche=payload.niche)

    # 2. Generate dual-language scripts
    script_data = generate_dual_language_scripts(visual_summary, niche=payload.niche, target_duration=payload.target_duration)

    # 3. Save project to SQLite
    project_id = save_shorts_project(
        title=script_data.get("title_en", "Viral Short"),
        niche=payload.niche,
        source_url=source_url,
        source_path=video_path,
        visual_summary=visual_summary,
        english_script=script_data.get("script_en", ""),
        hindi_script=script_data.get("script_hi", "")
    )

    return {
        "project_id": project_id,
        "source_video_path": video_path,
        "visual_summary": visual_summary,
        "niche": payload.niche,
        "scripts": script_data
    }


@app.post("/api/shorts/render")
def render_shorts_video(payload: ShortsRenderRequest):
    """
    Renders the customized 9:16 Short:
    - Synthesizes neural voiceover (Edge-TTS)
    - Generates millisecond word timestamps
    - Assembles video with 9:16 crop, fade-in/out, Whoosh/Pop SFX, ducked music & ASS subtitles
    """
    source_path = payload.source_video_path
    if not source_path and payload.project_id:
        from app.db import get_db_connection
        conn = get_db_connection()
        proj = conn.execute("SELECT source_path FROM shorts_projects WHERE id = ?", (payload.project_id,)).fetchone()
        conn.close()
        if proj and proj["source_path"]:
            source_path = proj["source_path"]

    if not source_path or not os.path.exists(source_path):
        raise HTTPException(status_code=400, detail="Valid source video path is required.")

    if not payload.script_text.strip():
        raise HTTPException(status_code=400, detail="Script narration text cannot be empty.")

    from app.pipeline.tts_engine import synthesize_and_timestamp
    from app.pipeline.render_shorts import render_story_short
    from app.db import save_rendered_video

    # 1. Synthesize audio + timestamps
    tts_result = synthesize_and_timestamp(payload.script_text, voice_key=payload.voice_key)

    # 2. Render 9:16 video
    unique_filename = f"short_{payload.language}_{payload.niche}_{uuid.uuid4().hex[:6]}.mp4"
    render_res = render_story_short(
        source_video_path=source_path,
        speech_audio_path=tts_result["audio_path"],
        word_timestamps=tts_result["words"],
        hook_text=payload.hook_text,
        output_filename=unique_filename,
        sfx_type=payload.sfx_type,
        fade_transition=payload.fade_transition,
        music_preset=payload.music_preset,
        music_volume=payload.music_volume,
        custom_subtitle_style=payload.subtitle_style.model_dump(),
        color_filter=payload.color_filter,
        end_card_thumbnail=payload.end_card_thumbnail,
        end_card_duration=payload.end_card_duration,
    )

    # 3. Save to database
    vid_id = save_rendered_video(
        project_id=payload.project_id or "custom",
        language=payload.language,
        title=payload.title or f"Viral {payload.niche.title()} Short",
        hook_text=payload.hook_text,
        video_path=render_res["video_path"],
        duration=render_res["duration"],
        niche=payload.niche,
        tags=["shorts", "viral", payload.niche],
        settings=payload.model_dump()
    )

    return {
        "video_id": vid_id,
        "video_url": f"/api/rendered-shorts/{unique_filename}",
        "filename": unique_filename,
        "duration": render_res["duration"],
        "title": payload.title,
        "language": payload.language,
        "hook_text": payload.hook_text
    }


@app.get("/api/rendered-shorts/{filename}")
def stream_rendered_short(filename: str):
    shorts_dir = os.path.join(settings.STORAGE_DIR, "rendered_shorts")
    filepath = os.path.join(shorts_dir, filename)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Rendered short not found.")
    return FileResponse(
        filepath,
        media_type="video/mp4",
        filename=filename,
        headers={"Accept-Ranges": "bytes", "Cache-Control": "no-cache"}
    )


@app.get("/api/rendered-videos")
def get_rendered_videos():
    from app.db import list_rendered_videos
    videos = list_rendered_videos()
    for v in videos:
        v["url"] = f"/api/rendered-shorts/{os.path.basename(v['video_path'])}"
    return {"videos": videos}


@app.get("/api/publisher/channels")
def get_channels():
    from app.db import list_channels
    return {"channels": list_channels()}


@app.post("/api/publisher/channels")
def create_channel(payload: ChannelCreateRequest):
    from app.db import save_channel
    ch_id = save_channel(
        platform=payload.platform,
        name=payload.name,
        niche=payload.niche,
        target_audience=payload.target_audience,
        credentials=payload.credentials
    )
    return {"channel_id": ch_id, "status": "created"}


@app.get("/api/publisher/queue")
def get_publish_queue():
    from app.db import list_publish_queue
    return {"queue": list_publish_queue()}


@app.put("/api/publisher/channels/{channel_id}")
def update_channel_endpoint(channel_id: str, payload: ChannelUpdateRequest):
    from app.db import get_db_connection, update_channel
    conn = get_db_connection()
    row = conn.execute("SELECT id FROM channels WHERE id = ?", (channel_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Channel not found")
    update_channel(
        channel_id=channel_id,
        name=payload.name,
        niche=payload.niche,
        target_audience=payload.target_audience,
        credentials=payload.credentials
    )
    return {"status": "updated", "channel_id": channel_id}


@app.get("/api/publisher/scheduler-status")
def get_scheduler_status():
    from app.db import list_publish_queue
    import datetime
    queue = list_publish_queue()
    pending = [q for q in queue if q.get("status") == "pending"]
    published = [q for q in queue if q.get("status") == "published"]
    failed = [q for q in queue if q.get("status") == "failed"]
    uploading = [q for q in queue if q.get("status") == "uploading"]

    # Find next due video
    next_item = None
    min_time = None
    now = datetime.datetime.now()
    for item in pending:
        sched_str = item.get("scheduled_time")
        if not sched_str:
            next_item = item
            min_time = now
            break
        try:
            sched_dt = datetime.datetime.fromisoformat(sched_str)
            if min_time is None or sched_dt < min_time:
                min_time = sched_dt
                next_item = item
        except Exception:
            pass

    seconds_remaining = None
    if min_time:
        seconds_remaining = max(0, int((min_time - now).total_seconds()))

    return {
        "active": True,
        "mode": "autonomous_daily",
        "pending_count": len(pending),
        "published_count": len(published),
        "failed_count": len(failed),
        "uploading_count": len(uploading),
        "next_scheduled_time": min_time.isoformat() if min_time else None,
        "next_video_title": next_item.get("video_title") if next_item else None,
        "next_platform": next_item.get("platform") if next_item else None,
        "seconds_until_next": seconds_remaining
    }


@app.post("/api/publisher/youtube/start-oauth")
def start_youtube_oauth(channel_id: Optional[str] = None):
    """
    Triggers YouTube OAuth 2.0 flow with saved client_secret.json.
    Launches browser for Google Sign-In and saves long-lived token into SQLite.
    """
    secrets_path = os.path.join(os.path.dirname(__file__), "..", "client_secret.json")
    if not os.path.exists(secrets_path):
        secrets_path = os.path.join(settings.STORAGE_DIR, "client_secret.json")
    if not os.path.exists(secrets_path):
        raise HTTPException(status_code=400, detail="client_secret.json not found. Please place client_secret.json in backend directory.")

    import threading
    from app.pipeline.publisher.auth_youtube import authenticate_youtube_with_client_secrets

    def run_flow():
        try:
            logger.info(f"Starting YouTube OAuth on port 8088 for channel {channel_id}...")
            res = authenticate_youtube_with_client_secrets(
                client_secrets_path=secrets_path,
                channel_id=channel_id,
                port=8088
            )
            logger.info(f"YouTube OAuth completed: {res}")
        except Exception as e:
            logger.error(f"YouTube OAuth flow error: {e}")

    threading.Thread(target=run_flow, daemon=True).start()

    return {
        "status": "started",
        "message": "Google Sign-In opened in your browser! Please log in and approve permissions to connect your YouTube channel."
    }


@app.post("/api/publisher/queue")
def queue_bulk_videos(payload: BulkScheduleRequest):
    from app.pipeline.publisher.scheduler import schedule_bulk_videos
    q_ids = schedule_bulk_videos(
        video_ids=payload.video_ids,
        platform=payload.platform,
        channel_id=payload.channel_id,
        privacy=payload.privacy,
        time_slot=payload.time_slot,
        start_date_iso=payload.start_date_iso,
        custom_interval_hours=payload.custom_interval_hours
    )
    return {"scheduled_count": len(q_ids), "queue_ids": q_ids}


@app.post("/api/publisher/queue/{queue_id}/run")
def run_single_queue_upload(queue_id: str):
    from app.db import list_publish_queue
    from app.pipeline.publisher.scheduler import process_queue_item
    queue = list_publish_queue()
    item = next((q for q in queue if q["id"] == queue_id), None)
    if not item:
        raise HTTPException(status_code=404, detail="Queue item not found")
    res = process_queue_item(item)
    return {"status": "processed", "result": res}


@app.post("/api/publisher/run-all-due")
def trigger_due_uploads():
    from app.pipeline.publisher.scheduler import run_due_scheduled_uploads
    results = run_due_scheduled_uploads()
    return {"executed_count": len(results), "results": results}


@app.post("/api/analytics/feedback")
def log_hook_feedback(payload: FeedbackLogRequest):
    from app.db import get_db_connection
    import uuid
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO hook_analytics (id, hook_text, niche, language, score, notes) VALUES (?, ?, ?, ?, ?, ?)",
        (f"ana_{uuid.uuid4().hex[:8]}", payload.hook_text, payload.niche, payload.language, payload.score, payload.notes)
    )
    conn.commit()
    conn.close()
    return {"status": "logged", "score": payload.score}


# ==========================================
# DELETE / MANAGEMENT ENDPOINTS
# ==========================================

@app.delete("/api/rendered-videos/{video_id}")
def delete_rendered_video(video_id: str):
    """
    Deletes a rendered short from the database and disk.
    Also removes it from the publish queue.
    """
    from app.db import get_db_connection
    conn = get_db_connection()
    row = conn.execute("SELECT video_path FROM rendered_videos WHERE id = ?", (video_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Video not found")

    video_path = row["video_path"]

    # Remove from publish queue
    conn.execute("DELETE FROM publish_queue WHERE video_id = ?", (video_id,))
    # Remove from DB
    conn.execute("DELETE FROM rendered_videos WHERE id = ?", (video_id,))
    conn.commit()
    conn.close()

    # Remove file from disk
    if video_path and os.path.exists(video_path):
        try:
            os.remove(video_path)
        except Exception as e:
            pass  # File already gone or permission issue — not critical

    return {"status": "deleted", "video_id": video_id}


@app.delete("/api/publisher/queue/{queue_id}")
def delete_queue_item(queue_id: str):
    """Removes a scheduled item from the publish queue."""
    from app.db import get_db_connection
    conn = get_db_connection()
    row = conn.execute("SELECT id FROM publish_queue WHERE id = ?", (queue_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Queue item not found")
    conn.execute("DELETE FROM publish_queue WHERE id = ?", (queue_id,))
    conn.commit()
    conn.close()
    return {"status": "deleted", "queue_id": queue_id}


@app.delete("/api/publisher/channels/{channel_id}")
def delete_channel(channel_id: str):
    """Removes a channel/account from the system."""
    from app.db import get_db_connection
    conn = get_db_connection()
    row = conn.execute("SELECT id FROM channels WHERE id = ?", (channel_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Channel not found")
    conn.execute("DELETE FROM channels WHERE id = ?", (channel_id,))
    conn.commit()
    conn.close()
    return {"status": "deleted", "channel_id": channel_id}


# ==========================================
# MANUAL UPLOAD TO PUBLISHER
# ==========================================

class ManualVideoImportRequest(BaseModel):
    video_path: str
    title: str = "Imported Video"
    niche: str = "general"
    language: str = "en"
    hook_text: str = ""
    channel_id: Optional[str] = None
    platform: str = "youtube"
    privacy: str = "unlisted"
    schedule_immediately: bool = False


@app.post("/api/publisher/upload-videos")
async def upload_direct_videos(
    files: List[UploadFile] = File(...),
    niche: str = Form(default="general"),
    language: str = Form(default="en"),
    channel_id: Optional[str] = Form(default=None),
    platform: str = Form(default="youtube"),
    privacy: str = Form(default="unlisted"),
    auto_schedule: bool = Form(default=False),
    time_slot: str = Form(default="daily_10pm"),
    start_date_iso: Optional[str] = Form(default=None),
    custom_interval_hours: Optional[float] = Form(default=None),
):
    """
    Direct multi-file video upload from user's PC.
    Saves videos to storage, accurately detects duration with OpenCV,
    registers them into rendered_videos, and optionally schedules them.
    """
    import cv2
    from app.db import save_rendered_video
    from app.pipeline.publisher.scheduler import schedule_bulk_videos

    shorts_dir = os.path.join(settings.STORAGE_DIR, "rendered_shorts")
    os.makedirs(shorts_dir, exist_ok=True)

    imported = []
    errors = []
    channel_param = channel_id if channel_id and channel_id.strip() else None

    for file in files:
        try:
            raw_filename = file.filename or "video.mp4"
            base, ext = os.path.splitext(os.path.basename(raw_filename))
            if not ext:
                ext = ".mp4"
            unique_name = f"pc_{uuid.uuid4().hex[:8]}_{base[:40]}{ext}"
            dest_path = os.path.join(shorts_dir, unique_name)

            content = await file.read()
            with open(dest_path, "wb") as f:
                f.write(content)

            # Detect duration accurately using OpenCV
            duration = 0.0
            try:
                cap = cv2.VideoCapture(dest_path)
                if cap.isOpened():
                    fps = cap.get(cv2.CAP_PROP_FPS)
                    frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
                    if fps > 0:
                        duration = round(frames / fps, 1)
                    cap.release()
            except Exception as e:
                logger.warning(f"Could not probe duration for {unique_name}: {e}")

            clean_title = base.replace("_", " ").replace("-", " ").strip().title()
            if not clean_title:
                clean_title = "Uploaded Video"

            vid_id = save_rendered_video(
                project_id="pc_upload",
                language=language,
                title=clean_title,
                hook_text="",
                video_path=os.path.abspath(dest_path),
                duration=duration,
                niche=niche,
                tags=["#shorts", "#viral", f"#{niche}"],
                settings={"source": "pc_upload", "original_name": raw_filename, "filename": unique_name}
            )

            imported.append({
                "video_id": vid_id,
                "title": clean_title,
                "filename": unique_name,
                "duration": duration,
                "url": f"/api/rendered-shorts/{unique_name}"
            })
        except Exception as err:
            errors.append({"file": getattr(file, "filename", "unknown"), "error": str(err)})

    queue_ids = []
    if auto_schedule and imported:
        vid_ids = [v["video_id"] for v in imported]
        queue_ids = schedule_bulk_videos(
            video_ids=vid_ids,
            platform=platform,
            channel_id=channel_param,
            privacy=privacy,
            time_slot=time_slot,
            start_date_iso=start_date_iso,
            custom_interval_hours=custom_interval_hours
        )

    return {
        "status": "success",
        "imported_count": len(imported),
        "videos": imported,
        "errors": errors,
        "scheduled_queue_ids": queue_ids
    }


@app.post("/api/publisher/import-video")
def import_video_to_publisher(payload: ManualVideoImportRequest):
    """
    Manually imports a local video file into the publisher system.
    Registers it as a rendered video and optionally queues it for upload.
    """
    if not os.path.exists(payload.video_path):
        raise HTTPException(status_code=404, detail=f"Video file not found: {payload.video_path}")

    from app.db import save_rendered_video, add_to_publish_queue
    import datetime

    vid_id = save_rendered_video(
        project_id="manual_import",
        language=payload.language,
        title=payload.title,
        hook_text=payload.hook_text,
        video_path=os.path.abspath(payload.video_path),
        duration=0.0,
        niche=payload.niche,
        tags=["#shorts", "#viral", f"#{payload.niche}"],
        settings={"imported": True, "source": payload.video_path}
    )

    queue_id = None
    if payload.schedule_immediately:
        queue_id = add_to_publish_queue(
            video_id=vid_id,
            platform=payload.platform,
            channel_id=payload.channel_id,
            privacy=payload.privacy,
            scheduled_time=None  # Immediate
        )

    return {
        "status": "imported",
        "video_id": vid_id,
        "queue_id": queue_id,
        "title": payload.title,
    }


class ImportFromJobRequest(BaseModel):
    job_id: str
    clip_indices: Optional[List[int]] = None  # None = import all clips
    niche: str = "general"
    language: str = "en"
    channel_id: Optional[str] = None
    platform: str = "youtube"
    privacy: str = "unlisted"
    auto_schedule: bool = False
    time_slot: str = "daily_10pm"
    start_date_iso: Optional[str] = None
    custom_interval_hours: Optional[float] = None


@app.post("/api/publisher/import-from-job")
def import_clips_from_job(payload: ImportFromJobRequest):
    """
    Directly imports selected clips from a completed clipping job into the publisher.
    Copies video files into rendered_shorts storage and registers them in the DB.
    Optionally auto-schedules them for upload. No manual download required.
    """
    from app.queue import get_job
    from app.db import save_rendered_video
    from app.pipeline.publisher.scheduler import schedule_bulk_videos
    import shutil

    job = get_job(payload.job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{payload.job_id}' not found.")
    if job.get("status") != "done":
        raise HTTPException(status_code=400, detail=f"Job must be in 'done' state. Currently: {job.get('status')}")

    clips = job.get("clips", [])
    if not clips:
        raise HTTPException(status_code=400, detail="Job has no clips to import.")

    # Determine which clips to import
    if payload.clip_indices:
        # clip_indices are 1-based (matching clip_index in UI)
        selected = [c for c in clips if c.get("clip_index") in payload.clip_indices]
        if not selected:
            # fallback: try 0-based
            selected = [clips[i] for i in payload.clip_indices if 0 <= i < len(clips)]
    else:
        selected = clips

    shorts_dir = os.path.join(settings.STORAGE_DIR, "rendered_shorts")
    os.makedirs(shorts_dir, exist_ok=True)

    imported = []
    errors = []
    channel_param = payload.channel_id if payload.channel_id and payload.channel_id.strip() else None

    for clip in selected:
        try:
            # Resolve the clip's video file path
            clip_filepath = clip.get("filepath") or clip.get("_filepath")
            if not clip_filepath:
                # Build from download_url: /api/clips/{job_id}/{filename}
                dl_url = clip.get("download_url", "")
                parts = dl_url.strip("/").split("/")
                if len(parts) >= 3:
                    clip_filename = parts[-1].split("?")[0]
                    clip_filepath = os.path.join(settings.STORAGE_DIR, payload.job_id, clip_filename)

            if not clip_filepath or not os.path.exists(clip_filepath):
                errors.append({"clip_index": clip.get("clip_index"), "error": f"Video file not found: {clip_filepath}"})
                continue

            # Copy to rendered_shorts with unique name
            src_ext = os.path.splitext(clip_filepath)[-1] or ".mp4"
            unique_name = f"clip_{payload.job_id[:8]}_{uuid.uuid4().hex[:6]}{src_ext}"
            dest_path = os.path.join(shorts_dir, unique_name)
            shutil.copy2(clip_filepath, dest_path)

            # Get metadata from clip
            title = clip.get("title") or f"Clip {clip.get('clip_index', len(imported)+1)}"
            hook_text = clip.get("hook_text") or ""
            duration = float(clip.get("duration") or 0.0)
            tags = clip.get("hashtags") or ["#shorts", "#viral"]

            vid_id = save_rendered_video(
                project_id=f"job_{payload.job_id}",
                language=payload.language,
                title=title,
                hook_text=hook_text,
                video_path=os.path.abspath(dest_path),
                duration=duration,
                niche=payload.niche,
                tags=tags,
                settings={
                    "source": "clipping_job",
                    "job_id": payload.job_id,
                    "clip_index": clip.get("clip_index"),
                    "clip_id": clip.get("clip_id"),
                    "score": clip.get("score"),
                    "filename": unique_name,
                }
            )

            imported.append({
                "video_id": vid_id,
                "title": title,
                "filename": unique_name,
                "duration": duration,
                "score": clip.get("score"),
                "url": f"/api/rendered-shorts/{unique_name}"
            })
        except Exception as e:
            errors.append({"clip_index": clip.get("clip_index"), "error": str(e)})

    queue_ids = []
    if payload.auto_schedule and imported:
        vid_ids = [v["video_id"] for v in imported]
        queue_ids = schedule_bulk_videos(
            video_ids=vid_ids,
            platform=payload.platform,
            channel_id=channel_param,
            privacy=payload.privacy,
            time_slot=payload.time_slot,
            start_date_iso=payload.start_date_iso,
            custom_interval_hours=payload.custom_interval_hours,
        )

    return {
        "status": "success",
        "imported_count": len(imported),
        "videos": imported,
        "errors": errors,
        "scheduled_queue_ids": queue_ids,
    }


@app.post("/api/publisher/import-zip")
async def import_zip_to_publisher(
    file: UploadFile = File(...),
    niche: str = Form(default="general"),
    language: str = Form(default="en"),
    channel_id: str = Form(default=""),
    platform: str = Form(default="youtube"),
    privacy: str = Form(default="unlisted"),
):
    """
    Accepts a ZIP file containing multiple video files.
    Extracts them all, imports each to the rendered_videos DB,
    and optionally queues all for scheduled upload.
    """
    if not file.filename or not file.filename.endswith(".zip"):
        raise HTTPException(status_code=400, detail="Please upload a .zip file containing video files.")

    import zipfile
    import io
    from app.db import save_rendered_video

    extract_dir = os.path.join(settings.STORAGE_DIR, "rendered_shorts", f"import_{uuid.uuid4().hex[:8]}")
    os.makedirs(extract_dir, exist_ok=True)

    content = await file.read()
    imported_videos = []
    errors = []

    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            video_extensions = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
            video_files = [
                name for name in zf.namelist()
                if os.path.splitext(name.lower())[-1] in video_extensions
                and not name.startswith("__MACOSX") and not os.path.basename(name).startswith(".")
            ]

            if not video_files:
                raise HTTPException(status_code=400, detail="No video files found in the ZIP archive.")

            for vf in video_files:
                try:
                    # Extract video
                    safe_name = os.path.basename(vf)
                    dest_path = os.path.join(extract_dir, safe_name)
                    with zf.open(vf) as src, open(dest_path, "wb") as dst:
                        dst.write(src.read())

                    title = os.path.splitext(safe_name)[0].replace("_", " ").replace("-", " ").title()

                    vid_id = save_rendered_video(
                        project_id="zip_import",
                        language=language,
                        title=title,
                        hook_text="",
                        video_path=os.path.abspath(dest_path),
                        duration=0.0,
                        niche=niche,
                        tags=["#shorts", "#viral", f"#{niche}"],
                        settings={"imported_from_zip": file.filename, "original_name": vf}
                    )
                    imported_videos.append({"video_id": vid_id, "title": title, "filename": safe_name})
                except Exception as ve:
                    errors.append({"file": vf, "error": str(ve)})

    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="Invalid ZIP file. Please upload a valid .zip archive.")

    return {
        "status": "imported",
        "imported_count": len(imported_videos),
        "videos": imported_videos,
        "errors": errors,
        "extract_dir": extract_dir,
    }


@app.get("/api/download/platforms")
def get_supported_platforms():
    """Returns list of supported download platforms."""
    return {
        "platforms": [
            {"id": "youtube", "name": "YouTube", "icon": "yt", "supports": ["shorts", "videos", "playlists"]},
            {"id": "tiktok", "name": "TikTok", "icon": "tt", "supports": ["videos", "reels"], "note": "May require cookies.txt for private accounts"},
            {"id": "instagram", "name": "Instagram", "icon": "ig", "supports": ["reels", "posts"], "note": "Requires cookies.txt for private accounts"},
            {"id": "kuaishou", "name": "Kuaishou (快手)", "icon": "ks", "supports": ["videos", "short videos"], "note": "May require Chinese IP or cookies"},
            {"id": "twitter", "name": "Twitter / X", "icon": "tw", "supports": ["videos", "gifs"]},
            {"id": "facebook", "name": "Facebook", "icon": "fb", "supports": ["videos", "reels"]},
            {"id": "reddit", "name": "Reddit", "icon": "rd", "supports": ["videos"]},
            {"id": "bilibili", "name": "Bilibili", "icon": "bl", "supports": ["videos"]},
            {"id": "vimeo", "name": "Vimeo", "icon": "vm", "supports": ["videos"]},
            {"id": "dailymotion", "name": "Dailymotion", "icon": "dm", "supports": ["videos"]},
        ]
    }


# ==========================================
# GENERIC RENDERED VIDEO TIMELINE EDITOR (Shorts Studio & Publisher)
# ==========================================

@app.get("/api/videos/{video_id}/stream")
def stream_rendered_video_file(video_id: str, source: str = "current"):
    """Streams a rendered_videos item (current or original backup) with byte-range support."""
    from app.db import get_rendered_video
    video = get_rendered_video(video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    video_path = video["video_path"]
    orig_path = video_path + ".orig.mp4"
    target = orig_path if (source == "original" and os.path.exists(orig_path)) else video_path
    if not os.path.exists(target):
        raise HTTPException(status_code=404, detail="Video file not found on disk")
    return FileResponse(
        target,
        media_type="video/mp4",
        filename=os.path.basename(video_path),
        headers={
            "Accept-Ranges": "bytes",
            "Cache-Control": "no-cache, no-store, must-revalidate",
        }
    )


@app.get("/api/videos/{video_id}/editor-data")
def fetch_rendered_video_editor_data(video_id: str):
    """Loads timeline editor metadata and editable captions for any rendered_videos entry."""
    import json
    from app.db import get_rendered_video, update_rendered_video
    from app.pipeline.render import probe_media_info
    from app.pipeline.captions import extract_editable_captions

    video = get_rendered_video(video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    video_path = video["video_path"]
    orig_path = video_path + ".orig.mp4"
    source_for_edit = orig_path if os.path.exists(orig_path) else video_path
    if not os.path.exists(source_for_edit):
        raise HTTPException(status_code=404, detail="Video file missing on disk")

    media_info = probe_media_info(source_for_edit)
    source_duration = media_info.get("duration") or float(video.get("duration") or 30.0)

    try:
        custom_settings = json.loads(video.get("custom_settings_json") or "{}")
    except Exception:
        custom_settings = {}

    keep_segments = custom_settings.get("keep_segments") or [[0.0, round(source_duration, 2)]]

    captions = custom_settings.get("custom_captions")
    if captions is None:
        transcript = custom_settings.get("editor_transcript")
        if not transcript:
            try:
                from app.pipeline.transcriber import transcribe_audio
                transcript = transcribe_audio(source_for_edit, language=video.get("language") or "auto")
                custom_settings["editor_transcript"] = transcript
                update_rendered_video(video_id, settings=custom_settings)
            except Exception as te:
                logger.warning(f"Optional transcript extraction failed for video {video_id}: {te}")
                transcript = {"segments": []}
        captions = extract_editable_captions((transcript or {}).get("segments", []), 0.0, source_duration, chunk_size=4)

    from app.pipeline.transcriber import extract_audio_waveform_and_silences
    wf_data = extract_audio_waveform_and_silences(source_for_edit, 0.0, source_duration)

    return {
        "video_id": video_id,
        "source_url": f"/api/videos/{video_id}/stream?source=original",
        "source_duration": source_duration,
        "has_original_backup": os.path.exists(orig_path),
        "keep_segments": keep_segments,
        "captions": captions,
        "waveform": wf_data.get("waveform", []),
        "silences": wf_data.get("silences", []),
        "video": {
            "id": video["id"],
            "title": video["title"],
            "hook_text": video.get("hook_text") or "",
            "duration": video.get("duration") or source_duration,
            "language": video.get("language") or "en",
            "color_filter": custom_settings.get("color_filter", "none"),
            "music_preset": custom_settings.get("music_preset", "none"),
            "music_volume": custom_settings.get("music_volume", 0.15),
            "speed": custom_settings.get("speed", 1.0),
            "subtitle_style": custom_settings.get("edit_subtitle_style", "bold_karaoke_yellow"),
            "custom_subtitle_style": custom_settings.get("custom_subtitle_style"),
            "apply_captions": bool(custom_settings.get("apply_captions", False)),
            "end_card_thumbnail": custom_settings.get("end_card_thumbnail"),
            "end_card_duration": custom_settings.get("end_card_duration", 5.0),
            "video_url": f"/api/videos/{video_id}/stream",
        }
    }


@app.post("/api/videos/{video_id}/edit-render")
def edit_and_rerender_video(video_id: str, payload: VideoEditRenderRequest):
    """
    Applies timeline trim/middle-cuts, captions, color filter, music, and speed
    to a rendered_videos item, keeping a reversible .orig.mp4 backup.
    """
    import json
    import shutil
    import time
    from app.db import get_rendered_video, update_rendered_video
    from app.pipeline.render import render_clip, probe_media_info
    from app.pipeline.reframe import get_center_crop
    from app.pipeline.captions import generate_ass_subtitles, normalize_keep_segments

    video = get_rendered_video(video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    video_path = video["video_path"]
    if not os.path.exists(video_path):
        raise HTTPException(status_code=404, detail="Video file not found on disk")

    orig_path = video_path + ".orig.mp4"
    try:
        custom_settings = json.loads(video.get("custom_settings_json") or "{}")
    except Exception:
        custom_settings = {}

    if payload.reset_to_original:
        if os.path.exists(orig_path):
            shutil.copy2(orig_path, video_path)
            try:
                os.remove(orig_path)
            except Exception:
                pass
        bk = custom_settings.pop("_original_backup", None) or {}
        for k in ("keep_segments", "custom_captions", "custom_subtitle_style", "apply_captions", "edit_subtitle_style", "end_card_thumbnail", "end_card_duration"):
            custom_settings.pop(k, None)
        restored_title = bk.get("title", video["title"])
        restored_hook = bk.get("hook_text", video.get("hook_text") or "")
        restored_dur = float(bk.get("duration") or probe_media_info(video_path).get("duration") or video.get("duration") or 0.0)
        custom_settings["color_filter"] = bk.get("color_filter", "none")
        custom_settings["music_preset"] = bk.get("music_preset", "none")
        custom_settings["music_volume"] = bk.get("music_volume", 0.15)
        custom_settings["speed"] = bk.get("speed", 1.0)
        update_rendered_video(video_id, title=restored_title, hook_text=restored_hook, duration=restored_dur, settings=custom_settings)
        return {
            "status": "restored",
            "video_id": video_id,
            "title": restored_title,
            "hook_text": restored_hook,
            "duration": round(restored_dur, 1),
            "video_url": f"/api/videos/{video_id}/stream?v={int(time.time() * 1000)}",
            "has_original_backup": False,
        }

    # Backup original once before first edit
    if not os.path.exists(orig_path):
        shutil.copy2(video_path, orig_path)
        custom_settings["_original_backup"] = {
            "title": video["title"],
            "hook_text": video.get("hook_text") or "",
            "duration": float(video.get("duration") or probe_media_info(orig_path).get("duration") or 0.0),
            "color_filter": custom_settings.get("color_filter", "none"),
            "music_preset": custom_settings.get("music_preset", "none"),
            "music_volume": custom_settings.get("music_volume", 0.15),
            "speed": custom_settings.get("speed", 1.0),
        }

    source_for_edit = orig_path
    source_dur = probe_media_info(source_for_edit).get("duration") or float(video.get("duration") or 30.0)
    cur_s = float(payload.start if payload.start is not None else 0.0)
    cur_e = float(payload.end if payload.end is not None else source_dur)
    norm_segs = normalize_keep_segments(payload.keep_segments, cur_s, cur_e)
    norm_segs = [(max(0.0, s), min(source_dur, e)) for s, e in norm_segs if min(source_dur, e) - max(0.0, s) >= 0.1]
    if not norm_segs:
        norm_segs = [(0.0, source_dur)]
    keep_lists = [[s, e] for s, e in norm_segs]

    reframe_data = get_center_crop(source_for_edit)
    ass_path = ""
    if payload.apply_captions:
        transcript = custom_settings.get("editor_transcript") or {"segments": []}
        ass_path = os.path.join(os.path.dirname(video_path), f"edit_subs_{video_id}.ass")
        generate_ass_subtitles(
            transcript.get("segments", []),
            norm_segs[0][0],
            norm_segs[-1][1],
            ass_path,
            style_key=payload.subtitle_style,
            hook_text=payload.hook_text or "",
            video_speed=payload.speed,
            keep_segments=keep_lists,
            custom_style=payload.custom_subtitle_style,
            custom_captions=payload.custom_captions,
        )

    render_clip(
        source_for_edit,
        norm_segs[0][0],
        norm_segs[-1][1],
        reframe_data,
        payload.color_filter,
        ass_path,
        video_path,
        music_preset=payload.music_preset,
        music_volume=payload.music_volume,
        custom_music_path=payload.custom_music_path,
        speed=payload.speed,
        video_quality="1080p",
        keep_segments=keep_lists,
        end_card_thumbnail=payload.end_card_thumbnail or None,
        end_card_duration=payload.end_card_duration,
    )

    new_dur = round(sum(e - s for s, e in norm_segs) / max(0.25, payload.speed), 1)
    new_title = payload.title.strip() if payload.title and payload.title.strip() else video["title"]
    new_hook = payload.hook_text if payload.hook_text is not None else (video.get("hook_text") or "")

    custom_settings["keep_segments"] = keep_lists
    custom_settings["custom_captions"] = payload.custom_captions
    custom_settings["custom_subtitle_style"] = payload.custom_subtitle_style
    custom_settings["edit_subtitle_style"] = payload.subtitle_style
    custom_settings["apply_captions"] = payload.apply_captions
    custom_settings["color_filter"] = payload.color_filter
    custom_settings["music_preset"] = payload.music_preset
    custom_settings["music_volume"] = payload.music_volume
    custom_settings["speed"] = payload.speed
    custom_settings["end_card_thumbnail"] = payload.end_card_thumbnail or None
    custom_settings["end_card_duration"] = payload.end_card_duration

    update_rendered_video(video_id, title=new_title, hook_text=new_hook, duration=new_dur, settings=custom_settings)

    return {
        "status": "edited",
        "video_id": video_id,
        "title": new_title,
        "hook_text": new_hook,
        "duration": new_dur,
        "video_url": f"/api/videos/{video_id}/stream?v={int(time.time() * 1000)}",
        "has_original_backup": True,
    }



