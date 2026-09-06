import os
import sys
import uuid
from typing import Optional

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
from app.queue import create_job, get_job, resume_job, cancel_job, re_render_clip, re_render_all_clips, jobs_db
from app.pipeline.downloader import inspect_source_quality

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


class JobCreateRequest(BaseModel):
    url: str
    clip_count: int = Field(default=10, ge=1, le=80)
    min_len: int = Field(default=15, ge=5, le=120)
    max_len: int = Field(default=60, ge=15, le=180)
    ai_provider: str = Field(default="groq", description="groq, gemini, or auto")
    ai_model: Optional[str] = Field(default=None, description="Optional model name override")
    subtitle_style: str = "bold_karaoke_yellow"
    color_filter: str = "none"
    auto_reframe: bool = True
    language: str = "auto"
    video_quality: str = Field(default="1080p", description="4k, 1080p, 720p, or best")
    speed: float = Field(default=1.0, ge=0.5, le=2.0, description="Video playback/render speed")
    music_preset: str = Field(default="none", description="Background music preset ID")
    music_volume: float = Field(default=0.15, ge=0.0, le=0.5)


class ReRenderRequest(BaseModel):
    subtitle_style: Optional[str] = None
    color_filter: Optional[str] = None
    music_preset: Optional[str] = None
    music_volume: Optional[float] = Field(default=None, ge=0.0, le=0.5)
    custom_music_path: Optional[str] = None
    speed: Optional[float] = Field(default=None, ge=0.5, le=2.0)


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
        "clips": clips,
        "zip_download_url": job.get("zip_download_url")
    }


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


class ChannelCreateRequest(BaseModel):
    platform: str  # "youtube" or "instagram"
    name: str
    niche: str = "general"
    target_audience: str = "US"
    credentials: dict = {}


class BulkScheduleRequest(BaseModel):
    video_ids: list[str]
    platform: str = "youtube"
    channel_id: Optional[str] = None
    privacy: str = "unlisted"
    time_slot: str = "daily_10pm"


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
        color_filter=payload.color_filter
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


@app.post("/api/publisher/queue")
def queue_bulk_videos(payload: BulkScheduleRequest):
    from app.pipeline.publisher.scheduler import schedule_bulk_videos
    q_ids = schedule_bulk_videos(
        video_ids=payload.video_ids,
        platform=payload.platform,
        channel_id=payload.channel_id,
        privacy=payload.privacy,
        time_slot=payload.time_slot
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


