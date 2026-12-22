import os
import sys
import uuid
import re
from typing import Literal
import asyncio
import logging
from typing import Optional, List, Dict, Any

# Ensure ffmpeg binary directory is included in PATH
try:
    import ffmpeg_downloader as ffdl
    ffmpeg_bin_dir = os.path.dirname(ffdl.ffmpeg_path or "")
    if ffmpeg_bin_dir not in os.environ.get("PATH", ""):
        os.environ["PATH"] = ffmpeg_bin_dir + os.pathsep + os.environ.get("PATH", "")
except Exception:
    pass

from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.reference import ReferenceStyle, router as reference_router
from app.queue import (
    create_job, get_job, resume_job, cancel_job, re_render_clip, re_render_all_clips,
    get_job_source_path, get_job_source_duration, get_clip_editor_data, start_reviewed_render,
    render_single_candidate, jobs_db,
)
from app.pipeline.downloader import inspect_source_quality

logger = logging.getLogger(__name__)

app = FastAPI(title="AI Clipping Agent API", version="2.0.0")

# Enable CORS for frontend integration
origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip() not in ("*", "")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def start_autonomous_publisher_scheduler():
    if settings.DISABLE_PUBLISHING:
        return
    from app.pipeline.publisher.scheduler import run_due_scheduled_uploads

    async def scheduler_loop():
        while True:
            try:
                await asyncio.to_thread(run_due_scheduled_uploads)
            except Exception as exc:
                logger.error("Publisher check failed (%s)", type(exc).__name__)
            await asyncio.sleep(15)

    async def statistics_loop():
        from app.pipeline.publisher.analytics import sample_due
        from app.pipeline.publisher.watch import scan_due
        while True:
            try:
                await asyncio.to_thread(sample_due)
            except Exception as exc:
                logger.warning("Optional metrics refresh unavailable (%s)",type(exc).__name__)
            try:
                await asyncio.to_thread(scan_due)
            except Exception as exc:
                logger.warning("Feed check unavailable (%s)",type(exc).__name__)
            await asyncio.sleep(300)

    app.state.publisher_worker = asyncio.create_task(scheduler_loop())
    app.state.metrics_worker = asyncio.create_task(statistics_loop())


@app.on_event("shutdown")
async def stop_publisher_scheduler():
    from contextlib import suppress
    for name in ("publisher_worker","metrics_worker"):
        worker=getattr(app.state,name,None)
        if worker:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker


from app.pipeline.title_fx import TitleFX


from app.pipeline.pack_motion import Pack


class JobCreateRequest(BaseModel):
    edit_pack: Optional[Pack] = None
    topic: str = Field(default="", max_length=200)
    project_name: str = Field(default="", max_length=160)
    framing: Literal["auto", "center", "split", "speaker","manual","screen","fit"] = "auto"
    aspect_ratio: Literal["9:16","4:5","1:1","16:9"] = "9:16"
    crop_offset_x: Optional[float] = Field(default=None, ge=0, le=1)
    split_left_x: Optional[float] = Field(default=None, ge=0, le=1)
    split_right_x: Optional[float] = Field(default=None, ge=0, le=1)
    locks: dict[str,bool] = Field(default_factory=dict, max_length=12)
    glossary: dict[str,str] = Field(default_factory=dict, max_length=300)
    creative_director: bool = False
    reference_style: Optional[ReferenceStyle] = None
    vision_provider: Literal["offline","groq","gemini","openai","anthropic"] = "offline"
    local_only: bool = False
    smart_edit: bool = False
    captions_enabled: bool = True
    detect_length: bool = False
    story_edit: bool = False
    beat_sync: bool = False
    music_file: Optional[str] = None
    template_color: Optional[str] = Field(default=None, pattern=r"^#[A-Fa-f0-9]{6}$")
    template_chunk: Optional[int] = Field(default=None,ge=1,le=6)
    title_fx: List[TitleFX] = Field(default_factory=list, max_length=5)
    auto_edit: bool = False
    url: str
    clip_count: int = Field(default=10, ge=1, le=80)
    min_len: int = Field(default=15, ge=5, le=120)
    max_len: int = Field(default=60, ge=15, le=180)
    ai_provider: str = Field(default="groq", description="groq, gemini, or auto")
    ai_model: Optional[str] = Field(default=None, description="Optional model name override")
    subtitle_style: str = "hormozi_pop"
    color_filter: str = "none"
    auto_reframe: bool = True
    language: str = "auto"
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
    aspect_ratio: Optional[Literal["9:16","4:5","1:1","16:9"]] = None
    split_left_x: Optional[float] = Field(default=None, ge=0, le=1)
    split_right_x: Optional[float] = Field(default=None, ge=0, le=1)
    batch_fields: Optional[List[str]] = None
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


@app.get("/api/sound/{name}")
def preview_audio(name: str):
    from app.pipeline.beats import music_file
    from app.pipeline.title_fx import ROOT
    if name in ("whoosh","hit","pop"):
        return FileResponse(ROOT / "assets" / "sfx" / (name+".wav"), media_type="audio/wav")
    try:
        path = music_file(name)
        if path:
            return FileResponse(path)
    except ValueError:
        pass
    raise HTTPException(404, "Track not found")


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

    unique_name = f"{uuid.uuid4().hex[:8]}_{os.path.basename(filename)}"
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
    filename = os.path.basename((file.filename or "uploaded_video.mp4").replace("\\", "/"))
    ext = os.path.splitext(filename)[-1].lower()
    if ext not in (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"):
        raise HTTPException(status_code=400, detail="Unsupported video format. Please upload MP4, MOV, MKV, or WEBM.")

    video_dir = os.path.join(settings.STORAGE_DIR, "uploaded_videos")
    os.makedirs(video_dir, exist_ok=True)

    unique_name = f"{uuid.uuid4().hex[:8]}_{filename[-100:]}"
    save_path = os.path.join(video_dir, unique_name)

    from app.studio import save_media
    size, duration = await save_media(file, save_path)
    from app.workspace import inspect_video
    return {
        **await asyncio.to_thread(inspect_video, save_path),
        "filename": unique_name,
        "video_path": os.path.abspath(save_path),
        "size_bytes": size,
        "duration": duration,
    }


class TitlePreview(BaseModel):
    caption_style: Optional[str] = None
    caption_color: Optional[str] = Field(default=None,pattern=r"^#[A-Fa-f0-9]{6}$")
    caption_chunk: Optional[int] = Field(default=None,ge=1,le=6)
    music_file: Optional[str] = None
    music_volume: float = Field(default=.14,ge=0,le=.5)
    beat_sync: bool = False
    job_id: Optional[str] = Field(default=None, pattern=r"^[a-f0-9]{8}$")
    clip_index: int = Field(default=1, ge=1, le=80)
    title_fx: List[TitleFX] = Field(min_length=1, max_length=5)
    filename: Optional[str] = Field(default=None, max_length=255)


@app.post("/api/title-preview")
def title_preview(payload: TitlePreview):
    """Local draft. Only accept a basename returned by the upload endpoint."""
    import re
    import tempfile
    from pathlib import Path
    from starlette.background import BackgroundTask
    from app.pipeline.title_fx import ROOT, composite, ff

    start = min(item.start for item in payload.title_fx)
    length = max(item.start + item.seconds for item in payload.title_fx) - start
    if length > 12:
        raise HTTPException(422, "Preview up to 12 seconds at a time.")
    titles = [item.model_copy(update={"start": item.start-start}) for item in payload.title_fx]
    demo = not payload.filename and not payload.job_id
    if payload.job_id:
        job = get_job(payload.job_id)
        clip = next((c for c in (job or {}).get("clips", []) if c.get("clip_index") == payload.clip_index), None)
        if not clip:
            raise HTTPException(404, "Clip not available.")
        if (clip.get("edit_plan") or {}).get("title_fx"):
            original = get_job_source_path(payload.job_id)
            if not original:
                raise HTTPException(404, "Original footage not available.")
            source = Path(original)
            start = float(clip.get("start", 0)) + start * float(clip.get("speed", 1))
        else:
            source = Path(clip["filepath"])
    elif demo:
        source = ROOT / "assets" / "demo" / "creator.mp4"
    else:
        name = payload.filename
        folder = (Path(settings.STORAGE_DIR) / "uploaded_videos").resolve()
        if not re.fullmatch(r"[a-f0-9]{8}_[^/\\:]+\.(mp4|mov|mkv|webm|avi|m4v)", name, re.I):
            raise HTTPException(400, "Choose a video uploaded here.")
        source = (folder / name).resolve()
        if source.parent != folder or not source.is_file():
            raise HTTPException(404, "Upload the video again.")
    from app.pipeline.beats import music_file, beat_grid, snap
    from app.pipeline.render import probe_media_info
    try:
        soundtrack = music_file(payload.music_file)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    if payload.beat_sync and soundtrack:
        beats = beat_grid(soundtrack,max(5,int(start+length)+2))
        for t in titles:
            if t.auto_text:
                t.start=max(0,snap(start+t.start,beats)-start)
    temp = tempfile.TemporaryDirectory(prefix="clip-preview-")
    try:
        draft = Path(temp.name) / "crop.mp4"
        output = Path(temp.name) / "preview.mp4"
        args = ["-ss", str(start)]
        audio = probe_media_info(str(source))["has_audio"]
        inputs = [*args,"-i",str(source)]
        mapping = ["-map","0:v:0"]
        if soundtrack and payload.music_volume:
            inputs += ["-stream_loop","-1","-ss",str(start),"-i",soundtrack]
            mix = f"[1:a]volume={payload.music_volume}[bed]"
            if audio:
                mix += ";[0:a][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=.94:latency=1[out]"
            mapping += ["-filter_complex",mix,"-map","[out]" if audio else "[bed]"]
        elif audio:
            mapping += ["-map","0:a:0"]
        elif demo:
            inputs += ["-i",str(ROOT / "assets/sfx/whoosh.wav")]
            mapping += ["-map","1:a","-af","apad,volume=.22"]
        ff([*inputs,*mapping,"-t",str(length),"-c:a","aac","-b:a","128k",
            "-vf", "fps=24,scale=396:704:force_original_aspect_ratio=increase,crop=396:704,setsar=1",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(draft)])
        if (demo or payload.filename) and audio and (payload.caption_style or any(t.auto_text for t in titles)):
            from app.pipeline.transcriber import get_whisper_model
            from app.pipeline.captions import generate_ass_subtitles
            from app.pipeline.story_cut import title_layers
            from app.pipeline.title_fx import FONTS
            if demo:
                import json
                from app.studio import DEMO
                cues = json.loads(DEMO.with_suffix(".json").read_text(encoding="utf8"))["segments"]
                segments=[]
                for cue in cues:
                    words=[{**w,"start":max(0,w["start"]-start),"end":min(length,w["end"]-start)}
                           for w in cue["words"] if w["end"]>start and w["start"]<start+length]
                    if words:
                        segments.append(dict(start=words[0]["start"],end=words[-1]["end"],
                                             words=words,text=" ".join(w["word"] for w in words)))
            else:
                speech = Path(temp.name) / "original.wav"
                ff(["-ss",str(start),"-i",str(source),"-t",str(length),"-vn","-ar","16000","-ac","1",str(speech)])
                raw, _ = get_whisper_model().transcribe(str(speech),word_timestamps=True,beam_size=2)
                segments = [{"start":s.start,"end":s.end,"text":s.text,
                             "words":[{"word":w.word.strip(),"start":w.start,"end":w.end} for w in s.words or []]} for s in raw]
            computed = title_layers([t.model_dump() for t in titles],segments,[(0,length)],1)
            titles = [TitleFX.model_validate(t) for t in computed]
            if payload.caption_style:
                style = {"primary_color":payload.caption_color,"chunk_size":payload.caption_chunk}
                generate_ass_subtitles(segments,0,length,str(Path(temp.name)/"captions.ass"),
                                       style_key=payload.caption_style,custom_style=style)
                fonts = FONTS.as_posix().replace(":",r"\:")
                captioned = Path(temp.name)/"captioned.mp4"
                ff(["-i",str(draft),"-vf",f"ass=captions.ass:fontsdir='{fonts}'","-c:a","copy",
                    "-c:v","libx264","-preset","veryfast",str(captioned)],cwd=temp.name)
                draft = captioned
        if titles:
            composite(draft, output, titles)
        else:
            os.replace(draft,output)
        return FileResponse(output, media_type="video/mp4", background=BackgroundTask(temp.cleanup))
    except Exception as exc:
        temp.cleanup()
        logger.exception("Title preview failed")
        raise HTTPException(422, "Preview failed. Check the media, title time and installed Whisper and RVM models.") from exc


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


@app.get("/api/vision/providers")
def vision_providers():
    from app.pipeline.vision_api import configured
    return {"providers":configured()}


@app.post("/api/jobs")
def submit_job(payload: JobCreateRequest):
    data = payload.model_dump()
    if payload.vision_provider != "offline":
        if payload.local_only or not payload.creative_director:
            raise HTTPException(422, "Cloud vision requires Creative Director and Local only switched off.")
        if payload.vision_provider not in vision_providers()["providers"]:
            raise HTTPException(422,"Configure the selected vision provider on the server first.")
    if payload.local_only:
        if payload.url.strip().lower().startswith(("https://","http://")):
            raise HTTPException(422, "Local only requires a video file. Upload one or disable Local only for links.")
        data["ai_provider"] = "local"
    if any(len(k)>100 or len(v)>100 or not k.strip() for k,v in payload.glossary.items()):
        raise HTTPException(422, "Glossary entries need a term and each spelling must fit 100 characters.")
    if any(t.behind or t.background!='original' for t in payload.title_fx):
        from app.workspace import depth_ready
        if not depth_ready():
            if not payload.edit_pack:
                raise HTTPException(422, "Behind person needs the local RVM model. Switch to a foreground title.")
            data["title_fx"]=[dict(t,behind=False,spatial=False,background="original") for t in data["title_fx"]]
            data["depth_fallback"]=True
    if payload.url == "demo:creator":
        from app.studio import DEMO
        data.update(url=str(DEMO), demo=True, project_name=payload.project_name or "Portrait lighting")
    elif not payload.url.strip().lower().startswith(("https://", "http://")):
        from pathlib import Path
        local = Path(payload.url.strip())
        folder = (Path(settings.STORAGE_DIR) / "uploaded_videos").resolve()
        if (not local.name or local.parent.resolve() not in (folder,folder.parent) or local.is_symlink()
                or not local.is_file() or local.suffix.lower() not in (".mp4",".mov",".mkv",".webm",".avi",".m4v")):
            raise HTTPException(422, "Upload a video or enter a video link.")
        data["url"] = str(local.resolve())
    from app.pipeline.beats import music_file
    if payload.local_only and not data.get("demo"):
        from app.workspace import whisper_ready
        from app.pipeline.render import probe_media_info
        if not whisper_ready() and probe_media_info(data["url"])["has_audio"]:
            raise HTTPException(422, "Local only needs an installed Whisper model. Install the configured model first.")
    if payload.min_len > payload.max_len and (not payload.auto_edit or payload.detect_length):
        raise HTTPException(422, "Minimum length cannot exceed maximum length.")
    if payload.music_file:
        try:
            data["custom_music_path"] = music_file(payload.music_file)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        data["music_preset"] = "custom" if data["custom_music_path"] else "none"
        if payload.music_file=="studio_lofi":
            data["music_preset"]="studio_lofi"
    if payload.auto_edit and not payload.detect_length:
        data["clip_count"] = 1
    job_id = create_job(data)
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
        "batch_error": job.get("batch_error"),
        "batch_results": job.get("batch_results", []),
        "local_only": bool(job.get("params",{}).get("local_only")),
        "zip_download_url": None if job.get("_zip_invalid") or job["status"]=="re_rendering" else job.get("zip_download_url")
    }


@app.get("/api/jobs/{job_id}/source")
def stream_job_source(job_id: str):
    """Streams the cached source video with byte-range support for timeline scrubbing."""
    source_path = get_job_source_path(job_id)
    proxy = os.path.join(settings.STORAGE_DIR,job_id,"editor.mp4")
    if source_path and os.path.isfile(proxy) and os.path.getmtime(proxy)>=os.path.getmtime(source_path):
        source_path = proxy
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
    from app.pipeline.title_fx import ROOT
    local = ROOT / "assets" / "broll" / safe_name
    if local.suffix==".mp4" and local.is_file() and not local.is_symlink():
        return FileResponse(local,media_type="video/mp4")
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
        public_clip = {k: v for k, v in clip_meta.items() if not k.startswith("_") and k != "filepath"}
        return {"status": "rendered", "clip": public_clip}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Single candidate render failed: {str(e)}")


@app.get("/api/clips/{job_id}/{clip_filename}")
def download_clip(job_id: str, clip_filename: str):
    if not re.fullmatch(r"[a-f0-9]{8}", job_id) or not re.fullmatch(r"clip_\d+\.(mp4|srt)", clip_filename):
        raise HTTPException(404, "Unknown clip")
    filepath = os.path.join(settings.STORAGE_DIR, job_id, clip_filename)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Clip file not found")
    return FileResponse(
        filepath,
        media_type="application/x-subrip" if clip_filename.endswith(".srt") else "video/mp4",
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
    if not re.fullmatch(r"[a-f0-9]{8}",job_id):
        raise HTTPException(404,"Unknown project")
    job = get_job(job_id)
    if not job or job.get("_zip_invalid") or job.get("status") in ("re_rendering","rendering"):
        raise HTTPException(409, "Archive unavailable until rendering is complete.")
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
            aspect_ratio=payload.aspect_ratio,
            split_left_x=payload.split_left_x,
            split_right_x=payload.split_right_x,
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
                aspect_ratio=payload.aspect_ratio,
                split_left_x=payload.split_left_x,
                split_right_x=payload.split_right_x,
                reframe_mode=payload.reframe_mode,
                crop_offset_x=payload.crop_offset_x,
                video_quality=payload.video_quality,
                custom_subtitle_style=payload.custom_subtitle_style,
                edit_plan=payload.edit_plan,
                batch_fields=payload.batch_fields,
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
        v["url"] = f"/api/videos/{v['id']}/stream"
        v.pop("video_path", None)
        v.pop("custom_settings_json", None)
    return {"videos": videos}


@app.get("/api/publisher/channels")
def get_channels():
    from app.db import list_channels
    return {"channels": list_channels()}


def _check_account(platform, name, credentials):
    from app.db import has_credentials
    from app.pipeline.publisher.instagram import get_media
    import json

    if platform not in ("youtube", "instagram") or not name.strip():
        raise HTTPException(400, "Enter a name and select YouTube or Instagram.")
    if credentials:
        raw = json.dumps(credentials)
        if not has_credentials(platform, raw):
            raise HTTPException(400, "Check the account ID and credentials.")
        if platform == "instagram":
            try:
                profile = get_media(credentials["ig_user_id"], raw, "id,username")
                if str(profile["id"]) != credentials["ig_user_id"]:
                    raise ValueError
                return "@" + profile["username"]
            except Exception:
                raise HTTPException(400, "Could not verify this Instagram professional account and Page access token.") from None
    return name.strip()


@app.post("/api/publisher/channels")
def create_channel(payload: ChannelCreateRequest):
    from app.db import save_channel
    name = _check_account(payload.platform, payload.name, payload.credentials)
    ch_id = save_channel(payload.platform, name, payload.niche, payload.target_audience, payload.credentials)
    return {"channel_id": ch_id, "status": "created"}


@app.get("/api/publisher/queue")
def get_publish_queue():
    from app.db import list_publish_queue
    return {"queue": list_publish_queue()}


@app.put("/api/publisher/channels/{channel_id}")
def update_channel_endpoint(channel_id: str, payload: ChannelUpdateRequest):
    from app.db import list_channels, update_channel
    row = next((c for c in list_channels() if c["id"] == channel_id), None)
    if not row:
        raise HTTPException(404, "Channel not found.")
    name = _check_account(row["platform"], payload.name or row["name"], payload.credentials)
    update_channel(channel_id, name, payload.niche, payload.target_audience, payload.credentials)
    return {"status": "updated", "channel_id": channel_id}


@app.get("/api/publisher/scheduler-status")
def get_scheduler_status():
    from app.pipeline.publisher.scheduler import get_status
    return get_status()


class AutomationRequest(BaseModel):
    enabled: bool = Field(strict=True)


@app.post("/api/publisher/automation")
def toggle_automation(payload: AutomationRequest):
    from app.pipeline.publisher.scheduler import set_enabled
    if settings.DISABLE_PUBLISHING and payload.enabled:
        raise HTTPException(403, "Publishing is disabled on this server.")
    set_enabled(payload.enabled)
    return get_scheduler_status()


@app.post("/api/publisher/youtube/start-oauth")
def start_youtube_oauth(channel_id: Optional[str] = None, analytics: bool = False):
    import threading
    from app.db import list_channels
    from app.pipeline.publisher.auth_youtube import authenticate_youtube_with_client_secrets

    if channel_id and not any(c["id"] == channel_id and c["platform"] == "youtube" for c in list_channels()):
        raise HTTPException(404, "Choose a YouTube account.")
    secrets_path = os.path.join(os.path.dirname(__file__), "..", "client_secret.json")
    if not os.path.isfile(secrets_path):
        secrets_path = os.path.join(settings.STORAGE_DIR, "client_secret.json")
    if not os.path.isfile(secrets_path):
        raise HTTPException(400, "Add your Google desktop OAuth client file to backend/client_secret.json first.")

    def run_flow():
        try:
            authenticate_youtube_with_client_secrets(secrets_path, channel_id=channel_id, analytics=analytics)
        except Exception as exc:
            logger.warning("YouTube sign-in did not complete (%s)", type(exc).__name__)

    threading.Thread(target=run_flow, daemon=True).start()
    return {"status": "started", "message": "Complete Google sign-in in the browser on this computer within 3 minutes."}


class ScheduleRequest(BulkScheduleRequest):
    planned_times: Optional[list[str]] = None
    post_copy: dict[str,str] = Field(default_factory=dict, max_length=100)
    timezone_name: str = "Asia/Kolkata"
    approved: bool = Field(default=False, strict=True)


@app.post("/api/publisher/queue")
def queue_bulk_videos(payload: ScheduleRequest):
    from app.pipeline.publisher.scheduler import schedule_bulk_videos
    try:
        ids = schedule_bulk_videos(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    except (OSError, OverflowError):
        raise HTTPException(400, "Check the video files and schedule.") from None
    return {"scheduled_count": len(ids), "queue_ids": ids, "approved": payload.approved}


class PublishNowRequest(BaseModel):
    confirmed: Literal[True]


@app.post("/api/publisher/queue/{queue_id}/run")
def run_single_queue_upload(queue_id: str, payload: PublishNowRequest):
    from app.pipeline.publisher.scheduler import process_queue_item
    result = process_queue_item({"id": queue_id}, manual=True)
    if result["status"] == "skipped":
        raise HTTPException(409, result["error"])
    return {"status": "processed", "result": result}


@app.post("/api/publisher/run-all-due")
def trigger_due_uploads():
    from app.pipeline.publisher.scheduler import run_due_scheduled_uploads
    results = run_due_scheduled_uploads()
    return {"executed_count": len(results), "results": results}


@app.get("/api/analytics/summary")
def analytics_summary():
    from app.pipeline.publisher.analytics import summary
    return summary()


@app.post("/api/analytics/sync")
def sync_analytics():
    from app.pipeline.publisher.analytics import sync
    return sync()


@app.post("/api/analytics/retention/{queue_id}")
def read_retention(queue_id:str):
    from app.pipeline.publisher.retention import retention
    return retention(queue_id)


@app.post("/api/analytics/feedback")
def log_hook_feedback(payload: FeedbackLogRequest):
    from app.pipeline.publisher.scheduler import transaction
    if not 1 <= payload.score <= 10 or not payload.hook_text.strip():
        raise HTTPException(400, "Enter a hook and a rating between 1 and 10.")
    with transaction() as conn:
        conn.execute("""INSERT INTO hook_analytics (id, hook_text, niche, language, score, notes)
            VALUES (?, ?, ?, ?, ?, ?)""", (f"ana_{uuid.uuid4().hex}", payload.hook_text.strip(),
                                            payload.niche, payload.language, payload.score, payload.notes))
    return {"status": "logged", "score": payload.score}


@app.delete("/api/rendered-videos/{video_id}")
def delete_rendered_video(video_id: str):
    from pathlib import Path
    from app.pipeline.publisher.scheduler import transaction
    with transaction() as conn:
        row = conn.execute("SELECT video_path FROM rendered_videos WHERE id=?", (video_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Video not found.")
        if conn.execute("""SELECT 1 FROM publish_queue WHERE video_id=? AND
                         (status='uploading' OR (status='pending' AND approval IS NOT NULL))""",
                        (video_id,)).fetchone():
            raise HTTPException(409, "Cancel the scheduled post or wait for the upload first.")
        path = Path(row["video_path"]).resolve()
        conn.execute("DELETE FROM publish_queue WHERE video_id=? AND status IN ('pending','failed')", (video_id,))
        conn.execute("DELETE FROM rendered_videos WHERE id=?", (video_id,))
        if (path.is_relative_to((Path(settings.STORAGE_DIR) / "rendered_shorts").resolve()) and path.is_file()
                and not conn.execute("SELECT 1 FROM rendered_videos WHERE video_path=?", (str(path),)).fetchone()):
            try:
                path.unlink()
            except OSError:
                raise HTTPException(409, "Close the playing video and try again.") from None
    return {"status": "deleted", "video_id": video_id}


@app.delete("/api/publisher/queue/{queue_id}")
def delete_queue_item(queue_id: str):
    from app.pipeline.publisher.scheduler import transaction
    with transaction() as conn:
        result = conn.execute("""DELETE FROM publish_queue WHERE id=?
            AND status IN ('pending','failed')""", (queue_id,))
        if not result.rowcount:
            raise HTTPException(409, "Only pending posts, drafts and failed jobs can be removed.")
    return {"status": "deleted", "queue_id": queue_id}


@app.delete("/api/publisher/channels/{channel_id}")
def delete_channel(channel_id: str):
    from app.pipeline.publisher.scheduler import transaction
    with transaction() as conn:
        if conn.execute("""SELECT 1 FROM publish_queue WHERE channel_id=? AND
                (status='uploading' OR (status='pending' AND approval IS NOT NULL))""", (channel_id,)).fetchone():
            raise HTTPException(409, "Cancel scheduled posts or wait for uploads first.")
        if not conn.execute("DELETE FROM channels WHERE id=?", (channel_id,)).rowcount:
            raise HTTPException(404, "Channel not found.")
    return {"status": "deleted", "channel_id": channel_id}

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
def upload_direct_videos(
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
            if ext.lower() not in {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}:
                raise ValueError("Unsupported video format.")
            unique_name = f"pc_{uuid.uuid4().hex}{ext}"
            dest_path = os.path.join(shorts_dir, unique_name)

            import shutil
            with open(dest_path, "wb") as f:
                shutil.copyfileobj(file.file, f, 1024 * 1024)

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
    from pathlib import Path
    path = Path(payload.video_path).resolve()
    if (not path.is_relative_to((Path(settings.STORAGE_DIR) / "rendered_shorts").resolve())
            or not path.is_file() or path.suffix.lower() not in {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}):
        raise HTTPException(400, "Use the file picker to import a video.")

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

            from app.studio import require_signoff, file_hash
            from pathlib import Path
            try:
                require_signoff(payload.job_id,clip.get("clip_index"),file_hash(Path(dest_path)))
            except ValueError:
                Path(dest_path).unlink(missing_ok=True)
                raise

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
                    "template": clip.get("subtitle_style"),
                    "aspect_ratio": clip.get("aspect_ratio","9:16"),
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
def import_zip_to_publisher(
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
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Please upload a .zip file containing video files.")

    import zipfile
    import shutil
    from app.db import save_rendered_video

    extract_dir = os.path.join(settings.STORAGE_DIR, "rendered_shorts", f"import_{uuid.uuid4().hex[:8]}")
    os.makedirs(extract_dir, exist_ok=True)

    imported_videos = []
    errors = []

    try:
        with zipfile.ZipFile(file.file) as zf:
            if sum(entry.file_size for entry in zf.infolist()) > 10 * 1024**3 or len(zf.infolist()) > 500:
                raise HTTPException(400, "Import up to 500 files or 10 GB at a time.")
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
                    dest_path = os.path.join(extract_dir, uuid.uuid4().hex + os.path.splitext(safe_name)[1])
                    with zf.open(vf) as src, open(dest_path, "wb") as dst:
                        shutil.copyfileobj(src, dst, 1024 * 1024)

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


from app.connections import router as connections_router
app.include_router(connections_router)
app.include_router(reference_router)
from app.studio import router as studio_router
app.include_router(studio_router)
from app.pipeline.broll_catalog import router as catalog_router
from app.pipeline.publisher.calendar import router as calendar_router
app.include_router(catalog_router)
from app.pipeline.visual_search import router as visual_router
app.include_router(visual_router)
app.include_router(calendar_router)
from app.pipeline.publisher.watch import router as watch_router
app.include_router(watch_router)



