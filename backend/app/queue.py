import os
import time
import math
from copy import deepcopy
from pathlib import Path
from threading import RLock
from functools import wraps
from tempfile import TemporaryDirectory
from app.privacy import local_scope
import uuid
import json
import zipfile
import logging
from typing import Dict, Any, List, Optional
from concurrent.futures import ThreadPoolExecutor

from app.pipeline.downloader import download_video, cleanup_stale_source_downloads, _looks_like_complete_media_file
from app.pipeline.transcriber import (
    transcribe_audio, upload_hint,
    extract_audio_waveform_and_silences,
    extract_audio_energy_peaks,
)
from app.pipeline.selector import select_clips_with_ai
from app.pipeline.reframe import compute_smart_reframe_path, get_center_crop, get_manual_crop
from app.pipeline.captions import generate_ass_subtitles, extract_editable_captions, normalize_keep_segments
from app.pipeline.director import build_edit_plan
from app.pipeline.render import render_clip, probe_media_info
from app.config import settings

logger = logging.getLogger(__name__)

# In-memory store for jobs (backed up on disk)
jobs_db: Dict[str, Dict[str, Any]] = {}
cancelled_jobs: set = set()
_save_lock = RLock()
executor = ThreadPoolExecutor(max_workers=4)


_render_locks = {}


def _project_render(fn):
    """Serialize writers per job. Network permission travels into the worker."""
    @wraps(fn)
    def wrapped(job_id, *args, **kwargs):
        with _save_lock:
            lock = _render_locks.setdefault(job_id, RLock())
        with lock:
            params = (get_job(job_id) or {}).get("params") or {}
            with local_scope(params.get("local_only", False)):
                return fn(job_id, *args, **kwargs)
    return wrapped


def _invalidate_archive(job):
    """Prevent serving a stale ZIP if a render or archive write is interrupted."""
    if not job.get("_zip_invalid"):
        job["_zip_invalid"] = True
        job["zip_download_url"] = None
        _save_job_to_disk(job)


class JobCancelledException(Exception):
    """Raised when an ongoing job is stopped/cancelled by the user."""
    pass


def is_job_cancelled(job_id: str) -> bool:
    """Checks if a job has been flagged for cancellation."""
    if job_id in cancelled_jobs:
        return True
    job = jobs_db.get(job_id)
    if job and (job.get("status") == "cancelled" or job.get("is_cancelled", False)):
        return True
    return False


def cancel_job(job_id: str) -> dict:
    """
    Cancels an active or queued job immediately.
    Sets status to 'cancelled', marks flag, and saves to disk.
    """
    cancelled_jobs.add(job_id)
    job = get_job(job_id)
    if not job:
        job = {
            "job_id": job_id,
            "status": "cancelled",
            "progress": "Process stopped by user.",
            "is_cancelled": True,
            "can_resume": False,
            "clips": []
        }
        jobs_db[job_id] = job
    else:
        job["status"] = "cancelled"
        job["is_cancelled"] = True
        job["can_resume"] = False
        job["progress"] = "Process stopped by user."
        job["error"] = None
    _save_job_to_disk(job)
    logger.info(f"Job {job_id} marked as cancelled.")
    return job


def _save_job_to_disk(job: dict):
    """Persists job metadata to storage/{job_id}/job.json."""
    try:
        job_id = job.get("job_id")
        if not job_id:
            return
        output_dir = os.path.join(settings.STORAGE_DIR, job_id)
        os.makedirs(output_dir, exist_ok=True)
        job_file = os.path.join(output_dir, "job.json")
        with _save_lock:
            with open(job_file + ".tmp", "w", encoding="utf-8") as f:
                json.dump(job, f, ensure_ascii=False)
            os.replace(job_file + ".tmp", job_file)
    except Exception as e:
        logger.warning(f"Failed to persist job {job.get('job_id')} to disk: {e}")


def _load_job_from_disk(job_id: str) -> Optional[dict]:
    """Loads job metadata from storage/{job_id}/job.json if present."""
    try:
        output_dir = os.path.join(settings.STORAGE_DIR, job_id)
        job_file = os.path.join(output_dir, "job.json")
        if os.path.exists(job_file):
            with open(job_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                
                # Check for transcript on disk if not in job
                transcript_file = os.path.join(output_dir, "transcript.json")
                if os.path.exists(transcript_file) and not data.get("_transcript"):
                    try:
                        with open(transcript_file, "r", encoding="utf-8") as tf:
                            data["_transcript"] = json.load(tf)
                    except Exception:
                        pass

                # Check for candidates on disk if not in job
                candidates_file = os.path.join(output_dir, "candidates.json")
                if os.path.exists(candidates_file) and not data.get("_candidates"):
                    try:
                        with open(candidates_file, "r", encoding="utf-8") as cf:
                            data["_candidates"] = json.load(cf)
                    except Exception:
                        pass

                if data.get("status") in ("pending", "downloading", "transcribing", "selecting_clips", "rendering", "re_rendering"):
                    data.update(status="error", can_resume=True, error="Processing was interrupted.",
                                progress="Resume this project to continue from its last checkpoint.")
                jobs_db[job_id] = data
                return data
    except Exception as e:
        logger.warning(f"Failed to load job {job_id} from disk: {e}")
    return None


def create_job(params: dict) -> str:
    job_id = str(uuid.uuid4())[:8]
    cancelled_jobs.discard(job_id)
    job_dict = {
        "job_id": job_id,
        "status": "pending",
        "progress": "Job queued",
        "requested_count": params.get("clip_count", 10),
        "actual_count": 0,
        "params": params,
        "clips": [],
        "error": None,
        "can_resume": False,
        "is_cancelled": False,
        "checkpoint_stage": "pending",
        "chunk_info": None,
        # Cached pipeline data for re-rendering & resumption
        "_source_path": None,
        "_transcript": None,
        "_candidates": None,
    }
    jobs_db[job_id] = job_dict
    _save_job_to_disk(job_dict)
    executor.submit(process_job_pipeline, job_id)
    return job_id


def resume_job(job_id: str) -> dict:
    """Resumes an interrupted or failed job from its last checkpoint."""
    job = get_job(job_id)
    if not job:
        raise ValueError(f"Job {job_id} not found")
    if job.get("status") in ("pending", "downloading", "transcribing", "selecting_clips", "rendering", "re_rendering"):
        return job # already running

    cancelled_jobs.discard(job_id)
    job["status"] = "pending"
    job["error"] = None
    job["is_cancelled"] = False
    job["progress"] = "Resuming from checkpoint..."
    job["can_resume"] = False
    _save_job_to_disk(job)
    executor.submit(process_job_pipeline, job_id)
    return job


def get_job(job_id: str) -> dict:
    if job_id not in jobs_db:
        _load_job_from_disk(job_id)
    return jobs_db.get(job_id)


def get_job_source_path(job_id: str) -> Optional[str]:
    """Resolves cached source video path on disk for a job."""
    job = get_job(job_id)
    if not job:
        return None
    source_path = job.get("_source_path")
    if source_path and os.path.exists(source_path):
        return source_path
    output_dir = os.path.join(settings.STORAGE_DIR, job_id)
    candidate_source = os.path.join(output_dir, "source.mp4")
    if os.path.exists(candidate_source):
        job["_source_path"] = candidate_source
        return candidate_source
    return None


def get_job_source_duration(job: dict) -> float:
    """Returns cached or probed total duration (seconds) of the job's source video."""
    if job.get("source_duration") and float(job["source_duration"]) > 0:
        return float(job["source_duration"])
    source_path = get_job_source_path(job["job_id"])
    if source_path:
        info = probe_media_info(source_path)
        if info.get("duration", 0) > 0:
            job["source_duration"] = round(float(info["duration"]), 2)
            return job["source_duration"]
    transcript = job.get("_transcript") or {}
    if transcript.get("duration") and float(transcript["duration"]) > 0:
        job["source_duration"] = round(float(transcript["duration"]), 2)
        return job["source_duration"]
    return 0.0


def _check_job(job_id):
    if is_job_cancelled(job_id):
        raise JobCancelledException(f"Job {job_id} was cancelled by user.")


def _asset(path, *locations, bundled=None):
    """Only allow media already imported into Studio, even for direct API edits."""
    roots = [(Path(settings.STORAGE_DIR) / location).resolve() for location in locations]
    if bundled:
        roots.append((Path(__file__).resolve().parents[1] / "assets" / bundled).resolve())
    media = Path(path).resolve()
    if media.parent not in roots or not media.is_file():
        raise ValueError("Media unavailable. Choose an uploaded file.")
    return str(media)


def _lookup(items, index):
    return next((item for i, item in enumerate(items or [], 1)
                 if int(item.get("clip_index") or i) == index), None)


def _upsert(items, item):
    index = item["clip_index"]
    previous = _lookup(items, index)
    if previous is None:
        items.append(item)
    else:
        items[items.index(previous)] = item


def _validate_range(job, candidate):
    duration = get_job_source_duration(job)
    start = float(candidate["start"])
    end = float(candidate["end"])
    ranges = candidate.get("keep_segments")
    if ranges is None:
        ranges = [[start, end]]
    if not ranges:
        raise ValueError("Keep at least one range to render.")
    checked = []
    for s, e in ranges:
        s, e = float(s), float(e)
        if duration > 0:
            e = min(e, duration)
        if not (math.isfinite(s) and math.isfinite(e) and 0 <= s < e and e-s >= .05):
            raise ValueError("Choose a valid range inside the source video.")
        checked.append([s, e])
    return normalize_keep_segments(checked, start, end)


def _prepare_candidate(job, candidate, clip_idx):
    """Resolve an edit consistently for direct, reviewed, individual and repeat exports."""
    if clip_idx < 1:
        raise ValueError("Clip index must be positive.")
    job_id = job["job_id"]
    clip_id = f"{job_id}_{clip_idx}"
    params = job["params"]
    source_path = get_job_source_path(job_id)
    transcript = job["_transcript"]
    ai_provider = "local" if params.get("demo") else params.get("ai_provider", settings.DEFAULT_AI_PROVIDER)
    candidate = deepcopy(candidate)
    job_quality = candidate.get("video_quality") or params.get("video_quality", "1080p")
    c_keep = _validate_range(job, candidate)
    c_keep_lists = [list(x) for x in c_keep]
    c_start, c_end = c_keep[0][0], c_keep[-1][1]
    c_speed = float(candidate.get("speed") or params.get("speed", 1.0))
    if not 0.5 <= c_speed <= 2:
        raise ValueError("Playback speed must be between 0.5 and 2.")
    c_sub_style = candidate.get("subtitle_style") or params.get("subtitle_style", "bold_karaoke_yellow")
    c_custom_style = candidate.get("custom_subtitle_style")
    if not c_custom_style and params.get("template_color"):
        c_custom_style = {"primary_color":params["template_color"],
                          "chunk_size":params.get("template_chunk") or 3}
    c_custom_captions = candidate.get("custom_captions")
    c_filter = candidate.get("color_filter") or params.get("color_filter", "none")
    c_music = candidate.get("music_preset") if candidate.get("music_preset") is not None else params.get("music_preset", "none")
    c_music_vol = float(candidate.get("music_volume", params.get("music_volume", 0.15)))
    c_custom_music = candidate.get("custom_music_path")
    if "custom_music_path" not in candidate and c_music == params.get("music_preset"):
        c_custom_music = params.get("custom_music_path")
    c_hook = candidate.get("hook_text", "")
    c_reframe_mode = candidate.get("reframe_mode") or (params.get("framing") or ("auto" if params.get("auto_reframe", True) else "center"))
    if not params.get("auto_reframe", True) and c_reframe_mode == "auto" and not candidate.get("reframe_mode"):
        c_reframe_mode = "center"
    aspect_ratio = candidate.get("aspect_ratio") or params.get("aspect_ratio") or "9:16"
    if aspect_ratio not in ("9:16", "4:5", "1:1", "16:9"):
        raise ValueError("Choose a supported aspect ratio.")
    def offset(key, default=None):
        value = candidate.get(key)
        if value is None:
            value = params.get(key)
        if value is None:
            return default
        if not 0 <= float(value) <= 1:
            raise ValueError("Framing offsets must be between 0 and 1.")
        return float(value)
    c_crop_offset_x = offset("crop_offset_x")
    c_end_thumb = candidate.get("end_card_thumbnail") if candidate.get("end_card_thumbnail") is not None else params.get("end_card_thumbnail")
    c_end_dur = float(candidate.get("end_card_duration", params.get("end_card_duration", 5.0)))

    if c_reframe_mode not in ("auto", "speaker", "manual", "split", "center", "fit", "screen"):
        raise ValueError("Unknown framing mode.")
    if c_end_thumb:
        c_end_thumb = _asset(c_end_thumb, "thumbnails")
    if c_custom_music:
        c_custom_music = _asset(c_custom_music, "uploaded_music", bundled="music")

    # Choose story cuts and automatic effects once. Subsequent edits own the timeline.
    c_edit_plan = candidate.get("edit_plan")
    automatic = not c_edit_plan
    if automatic:
        from app.pipeline.story_cut import story
        cuts, arc = [], {}
        if params.get("story_edit") and not candidate.get("keep_segments"):
            cuts, arc = story(transcript["segments"],c_start,c_end,ai_provider)
            _check_job(job_id)
        wf_clip = {} if transcript.get("silent") else extract_audio_waveform_and_silences(source_path, c_start, c_end)
        c_edit_plan = build_edit_plan(
            transcript_segments=transcript.get("segments", []),
            clip_start=c_start,
            clip_end=c_end,
            silences=wf_clip.get("silences", []),
            subtitle_style=c_sub_style,
            music_preset=c_music,
            music_volume=c_music_vol,
            zoom_intensity=params.get("zoom_intensity", "subtle"),
            sfx_intensity=params.get("sfx_intensity", "light"),
            broll_intensity=params.get("broll_intensity", "off"),
            auto_clean_audio=bool(params.get("auto_clean_audio", True)),
            edit_vibe=params.get("edit_vibe", "viral"),
            speech_driven=bool(params.get("auto_edit") or params.get("smart_edit")),
            story_cuts=cuts,
            minimum_duration=0 if params.get("auto_edit") else params.get("min_len", 15)*c_speed,
            existing_keep_segments=candidate.get("keep_segments"),
        )
        c_edit_plan["story"] = arc
        if candidate.get("selection_method"):
            c_edit_plan["selection_method"] = candidate["selection_method"]
        c_keep = normalize_keep_segments(c_edit_plan.get("keep_segments"), c_start, c_end)
        c_keep_lists = [[s, e] for s, e in c_keep]
        c_start = c_keep[0][0]
        c_end = c_keep[-1][1]

    c_edit_plan.setdefault("locks", params.get("locks") or {})
    if candidate.get("evidence"):
        c_edit_plan["evidence"] = candidate["evidence"]
    from app.pipeline.story_cut import title_layers
    from app.pipeline.beats import sync
    if automatic:
        c_edit_plan.setdefault("layers", {})["captions"] = bool(params.get("captions_enabled", True))
    if automatic and params.get("edit_pack"):
        from app.pipeline.pack_motion import Pack,plan_pack
        pack=Pack.model_validate(params["edit_pack"])
        c_edit_plan["design"]=plan_pack(pack,transcript["segments"],c_keep,c_speed)
        c_edit_plan["layers"]["titles"]=bool(params.get("title_fx"))
        if params.get("depth_fallback"):
            c_edit_plan.setdefault("title_notices",[]).append("Depth model missing. Using foreground text.")
    if automatic and params.get("title_fx") and "title_fx" not in c_edit_plan:
        c_edit_plan["title_fx"] = title_layers(params["title_fx"],transcript["segments"],c_keep,c_speed,
                                                 notices=c_edit_plan.setdefault("title_notices", []))
        design=c_edit_plan.get("design") or {}
        if design.get("id") in ("lagoon","saffron") and design.get("opening") and params["title_fx"][0].get("auto_text"):
            c_edit_plan["title_fx"]=[dict(params["title_fx"][0],text=design["opening"].upper(),start=0),
                                     *[t for t in c_edit_plan["title_fx"] if t["start"]>=1.8 and t.get("text")!=design["opening"].upper()]][:5]
            c_edit_plan["title_notices"]=[n for n in c_edit_plan.get("title_notices",[]) if not n.startswith("Title 1 ")]
        if params.get("edit_pack") and not c_edit_plan["title_fx"] and not any(
                a<float(s["end"]) and b>float(s["start"]) for a,b in c_keep for s in transcript["segments"]):
            first=params["title_fx"][0]
            label=pack.headline.strip() or first["text"]
            c_edit_plan["title_fx"]=[dict(first,auto_text=False,text=label,start=0)]
            c_edit_plan["title_notices"]=["No speech in this cut. Using the editable opening title."]
    if c_edit_plan.get("design") and not automatic:
        from app.pipeline.pack_motion import Pack,plan_pack
        old=c_edit_plan["design"]
        length=sum(b-a for a,b in c_keep)/c_speed
        if (abs(length-old.get("duration",0))>.02 or old.get("edited")
                or c_keep_lists != c_edit_plan.get("keep_segments")):
            options=Pack.model_validate(dict(old,at=old.get("at") if old.get("manual_at") else None))
            c_edit_plan["design"]=plan_pack(options,transcript["segments"],c_keep,c_speed)
    if automatic and params.get("music_file") and c_music!="none":
        c_edit_plan["music"]["file"] = params["music_file"]
    if automatic and params.get("beat_sync") and c_custom_music:
        sync(c_edit_plan,c_custom_music,c_speed,sum(b-a for a,b in c_keep)/c_speed)
    if automatic and c_edit_plan.get("story",{}).get("hook") and params.get("auto_edit"):
        candidate["title"] = c_edit_plan["story"]["hook"][:200]
        candidate["description"] = c_edit_plan["story"]["payoff"]

    if params.get("story_edit"):
        from app.pipeline.story_beats import beats, orchestrate
        arc = c_edit_plan.setdefault("story", {})
        arc["beats"] = [vars(b) for b in beats(transcript["segments"],c_keep)]
        if automatic and arc["beats"]:
            orchestrate(c_edit_plan,sum(b-a for a,b in c_keep),c_speed)
    elif automatic and c_edit_plan.get("title_fx") and c_edit_plan.get("broll"):
        from app.pipeline.director import place_cutaways
        c_edit_plan["broll"] = place_cutaways(c_edit_plan["broll"],c_edit_plan["title_fx"],
                                                sum(b-a for a,b in c_keep),c_speed)
    if automatic and params.get("creative_director"):
        from app.pipeline.creative import apply_direction
        c_edit_plan = apply_direction(c_edit_plan, transcript["segments"], c_keep, c_speed,
                                      params.get("local_only", False), source=source_path,
                                      vision_provider=params.get("vision_provider","offline"),
                                      reference_style=params.get("reference_style"))
    if params.get("smart_edit") and params.get("broll_intensity","off")!="off" and not c_edit_plan.get("broll"):
        c_edit_plan["stock_notice"] = "No matching cutaway. Kept original footage." if settings.PEXELS_API_KEY else "No cutaway placed. Tag matching footage in your local B-roll library or keep the original shot."

    c_edit_plan["keep_segments"] = c_keep_lists
    for ev in c_edit_plan.get("broll") or []:
        if ev.get("filepath"):
            ev["filepath"] = _asset(ev["filepath"], "broll_cache", "uploaded_videos", bundled="broll")
    if isinstance(c_edit_plan.get("captions"), dict):
        c_edit_plan["captions"]["style"] = c_sub_style
    if isinstance(c_edit_plan.get("music"), dict):
        c_edit_plan["music"].update(preset=c_music, volume=c_music_vol)
    raw_dur = sum(e - s for s, e in c_keep)
    clip = {
        "clip_id": clip_id,
        "clip_index": clip_idx,
        "title": candidate.get("title", f"Clip {clip_idx}"),
        "alt_titles": candidate.get("alt_titles", []),
        "description": candidate.get("description", ""),
        "hashtags": candidate.get("hashtags", []),
        "hook_text": c_hook,
        "score": candidate.get("score"),
        "reason": candidate.get("reason", ""),
        "duration": round(raw_dur / c_speed, 3),
        "start": c_start,
        "end": c_end,
        "keep_segments": c_keep_lists,
        "speed": c_speed,
        "video_quality": job_quality,
        "is_master_reel": candidate.get("is_master_reel", False),
        "subtitle_style": c_sub_style,
        "custom_subtitle_style": c_custom_style,
        "custom_captions": c_custom_captions,
        "color_filter": c_filter,
        "music_preset": c_music,
        "music_volume": c_music_vol,
        "reframe_mode": c_reframe_mode,
        "aspect_ratio": aspect_ratio,
        "split_left_x": offset("split_left_x", .25),
        "split_right_x": offset("split_right_x", .75),
        "crop_offset_x": c_crop_offset_x,
        "end_card_thumbnail": c_end_thumb or None,
        "end_card_duration": c_end_dur,
        "edit_plan": c_edit_plan,
        "custom_music_path": c_custom_music,
        "enabled": candidate.get("enabled", True),
    }
    from app.pipeline.preflight import preflight
    clip["preflight"] = preflight(clip, transcript["segments"])
    return clip


def _layout_for(source, clip, transcript):
    framing = clip["reframe_mode"]
    aspect = clip.get("aspect_ratio") or "9:16"
    x, y = map(int, aspect.split(":"))
    if framing == "manual" and clip.get("crop_offset_x") is not None:
        layout = get_manual_crop(source, offset_x=float(clip["crop_offset_x"]), target_aspect=x/y)
    elif framing in ("center", "manual", "split", "screen", "fit"):
        layout = get_center_crop(source, target_aspect=x/y)
        if framing in ("split", "screen", "fit"):
            layout[framing] = True
            pin = clip.get("crop_offset_x")
            layout["split_left_x"] = clip.get("split_left_x", .25)
            layout["split_right_x"] = pin if framing == "screen" and pin is not None else clip.get("split_right_x", .75)
    else:
        layout = compute_smart_reframe_path(source, clip["start"], clip["end"], target_aspect=x/y,
                                           active_speaker=framing=="speaker",
                                           speech_segments=transcript.get("segments") or [])
    layout["aspect_ratio"] = aspect
    return layout


def _encode(source, clip, layout, output, ass, voice_path=None):
    return render_clip(
        source, clip["start"], clip["end"], layout, clip["color_filter"], str(ass or ""), str(output),
        music_preset=clip["music_preset"], music_volume=clip["music_volume"],
        custom_music_path=clip.get("custom_music_path"), speed=clip["speed"],
        video_quality=clip["video_quality"], keep_segments=clip["keep_segments"],
        end_card_thumbnail=clip.get("end_card_thumbnail"), end_card_duration=clip.get("end_card_duration", 5),
        edit_plan=clip["edit_plan"], voice_path=str(voice_path) if voice_path else None,
        photo_ranges=clip.get("_photo_ranges"),
        base_cache=(Path(output).parent.parent / ".director-cache"
                    if clip["edit_plan"].get("creative_director") and Path(output).parent.name.startswith("render-")
                    else None),
    )


def render_clean_copy(job, clip, output, voice_path=None, subtitles_path=None):
    """Recompose from source, never relabel a previously burned-in picture."""
    source = get_job_source_path(job["job_id"])
    if not source:
        raise ValueError("Relink the original video to render a clean copy.")
    item = deepcopy(clip)
    with local_scope(True):
        layout = item.get("_reframe_data") or _layout_for(source, item, job.get("_transcript") or {})
        item["edit_plan"].setdefault("layers", {}).update(titles=False, captions=bool(subtitles_path))
        _encode(source, item, layout, output, subtitles_path, voice_path)
    return Path(output)


def _render_candidate(job, candidate, idx):
    clip = _prepare_candidate(job, candidate, idx)
    job_id = job["job_id"]
    _check_job(job_id)
    source = get_job_source_path(job_id)
    output = Path(settings.STORAGE_DIR) / job_id / f"clip_{idx}.mp4"
    output.parent.mkdir(parents=True, exist_ok=True)
    start, end = clip["start"], clip["end"]
    reframe = _layout_for(source, clip, job["_transcript"])
    _check_job(job_id)
    with TemporaryDirectory(dir=output.parent, prefix="render-") as staging:
        ass = Path(staging) / "subtitles.ass"
        srt = Path(staging) / "subtitles.srt"
        rendered = Path(staging) / output.name
        generate_ass_subtitles(
            job["_transcript"]["segments"], start, end, str(ass),
            style_key=clip["subtitle_style"], hook_text=clip["hook_text"],
            video_speed=clip["speed"], keep_segments=clip["keep_segments"],
            custom_style=clip["custom_subtitle_style"], custom_captions=clip["custom_captions"],
            srt_output_path=str(srt),
        )
        _check_job(job_id)
        _encode(source, clip, reframe, rendered, ass)
        _check_job(job_id)
        info = probe_media_info(str(rendered))
        if not info.get("width") or not srt.exists():
            raise ValueError("The rendered video or subtitle file is incomplete.")
        if clip["edit_plan"].get("creative_director") is not None:
            from app.pipeline.director_review import review_and_repair
            try:
                quality = review_and_repair(str(rendered),dict(clip["edit_plan"],expected_duration=clip["duration"]))
                if quality["status"] == "review":
                    from app.pipeline.director_retry import retry_cutaway
                    quality = retry_cutaway(rendered,clip,quality,
                        lambda trial,dest: _encode(source,trial,reframe,dest,ass))
                if quality.get("repairs"):
                    from app.pipeline.preflight import preflight
                    clip["preflight"] = preflight(clip,job["_transcript"]["segments"])
                    info = probe_media_info(str(rendered))
            except Exception:
                logger.exception("Could not inspect rendered media")
                quality = dict(status="unavailable",metrics={},issues=[])
            clip["edit_plan"]["creative_director"]["quality"] = quality
            clip["preflight"]["issues"].extend(quality["issues"])
            _check_job(job_id)
        if output.is_file():
            from app.studio import archive_clip
            archive_clip(job_id, idx)
        _invalidate_archive(job)
        # Roll back the picture if the SRT is locked by a player.
        previous = Path(staging) / "previous.mp4"
        if output.exists():
            os.replace(output, previous)
        try:
            os.replace(rendered, output)
            os.replace(srt, output.with_suffix(".srt"))
        except Exception:
            if previous.exists():
                os.replace(previous, output)
            elif not rendered.exists():
                output.unlink(missing_ok=True)
            raise
    clip.update(
        duration=info["duration"] or clip["duration"],
        output_width=info["width"], output_height=info["height"], output_fps=info.get("frame_rate"),
        download_url=f"/api/clips/{job_id}/{output.name}",
        srt_url=f"/api/clips/{job_id}/{output.stem}.srt",
        filepath=str(output), updated_at=int(time.time() * 1000),
        has_original_backup=False, _reframe_data=reframe,
    )
    return clip


@_project_render
def process_job_pipeline(job_id: str):
    job = jobs_db.get(job_id)
    if not job:
        return

    def _check_cancelled():
        if is_job_cancelled(job_id):
            raise JobCancelledException(f"Job {job_id} was cancelled by user.")

    params = job["params"]
    output_dir = os.path.join(settings.STORAGE_DIR, job_id)
    os.makedirs(output_dir, exist_ok=True)
    ai_provider = "local" if params.get("demo") else params.get("ai_provider", settings.DEFAULT_AI_PROVIDER)

    try:
        _check_cancelled()

        # Step 1: Downloading (Checkpoint check)
        source_path = job.get("_source_path")
        if source_path and os.path.exists(source_path) and not _looks_like_complete_media_file(source_path):
            logger.warning(f"Job {job_id}: cached source file is invalid or stale at {source_path}; cleaning and re-downloading.")
            cleanup_stale_source_downloads(output_dir)
            source_path = None
            job["_source_path"] = None

        if not source_path or not os.path.exists(source_path) or not _looks_like_complete_media_file(source_path):
            candidate_source = os.path.join(output_dir, "source.mp4")
            if os.path.exists(candidate_source) and _looks_like_complete_media_file(candidate_source):
                source_path = candidate_source
                job["_source_path"] = source_path
                job["checkpoint_stage"] = "downloading"
                job["progress"] = "Found cached source video on disk."
                _save_job_to_disk(job)
            else:
                cleanup_stale_source_downloads(output_dir)
                job["status"] = "downloading"
                job["checkpoint_stage"] = "downloading"
                job["progress"] = "Preparing source video…"
                _save_job_to_disk(job)
                dl_info = download_video(
                    params["url"],
                    output_dir,
                    job_id,
                    cancel_check=_check_cancelled,
                    quality=params.get("video_quality", "1080p"),
                )
                _check_cancelled()
                source_path = dl_info["filepath"]
                job["_source_path"] = source_path
                _save_job_to_disk(job)
        else:
            logger.info(f"Job {job_id}: Source video already cached at {source_path}")

        _check_cancelled()

        if not job.get("_transcript"):
            from app.studio import editor_proxy
            editor_proxy(source_path, job_id, _check_cancelled)
        # Step 2: Transcribing (Checkpoint check)
        transcript = job.get("_transcript")
        transcript_file = os.path.join(output_dir, "transcript.json")
        if not transcript and os.path.exists(transcript_file):
            try:
                with open(transcript_file, "r", encoding="utf-8") as tf:
                    transcript = json.load(tf)
                    job["_transcript"] = transcript
                    job["checkpoint_stage"] = "transcribing"
                    job["progress"] = "Loaded cached word transcript from disk."
                    _save_job_to_disk(job)
            except Exception as te:
                logger.warning(f"Failed to read existing transcript.json: {te}")
                transcript = None

        if not transcript:
            job["status"] = "transcribing"
            job["checkpoint_stage"] = "transcribing"
            job["progress"] = "Transcribing audio & generating accurate word timestamps..."
            _save_job_to_disk(job)
            if params.get("demo") is True:
                demo = Path(__file__).resolve().parents[1] / "assets" / "demo" / "creator.json"
                transcript = json.loads(demo.read_text(encoding="utf-8-sig"))
            elif not probe_media_info(source_path)["has_audio"]:
                transcript = {"segments":[], "words":[], "language":"auto", "silent":True,
                              "duration":get_job_source_duration(job)}
            else:
                transcript = transcribe_audio(
                    source_path,
                    language=params.get("language", "auto"),
                    cancel_check=_check_cancelled,
                    caption_prompt=upload_hint(params["url"], params.get("language"), params.get("caption_prompt", "")),
                )
            if params.get("glossary"):
                from app.pipeline.transcriber import apply_glossary
                transcript = apply_glossary(transcript, params["glossary"])
            _check_cancelled()
            job["_transcript"] = transcript

            # Save transcript to disk for safe persistent re-rendering & resumption
            try:
                with open(transcript_file, "w", encoding="utf-8") as tf:
                    json.dump(transcript, tf, ensure_ascii=False)
            except Exception as te:
                logger.warning(f"Failed to save transcript.json: {te}")

            _save_job_to_disk(job)
        else:
            logger.info(f"Job {job_id}: Transcript already cached.")

        _check_cancelled()

        # Step 3: Segment Selection & Catchy Title Generation (Part-by-part Checkpointing)
        job["status"] = "selecting_clips"
        job["checkpoint_stage"] = "selecting_clips"
        provider_name = "Google Gemini" if "gemini" in str(ai_provider).lower() else ("Groq AI" if "groq" in str(ai_provider).lower() else "Smart AI")
        if params.get("detect_length"):
            duration = float(probe_media_info(source_path).get("duration") or 0)
            params["auto_edit"] = duration <= 90
            if params["auto_edit"]:
                params["clip_count"] = 1
            job["requested_count"] = params["clip_count"]
        requested_count = int(params.get("clip_count", 10))

        candidates_file = os.path.join(output_dir, "candidates.json")
        selected_candidates = job.get("_candidates")
        if not selected_candidates and os.path.exists(candidates_file):
            try:
                with open(candidates_file, "r", encoding="utf-8") as cf:
                    selected_candidates = json.load(cf)
                    job["_candidates"] = selected_candidates
            except Exception:
                selected_candidates = None

        if not selected_candidates and params.get("auto_edit"):
            duration = float(probe_media_info(source_path).get("duration") or 0)
            if duration <= 0:
                raise ValueError("Auto Edit could not determine the video duration.")
            job["source_duration"] = duration
            job["progress"] = "Mapping speech cues to your full video..."
            selected_candidates = [{
                "start": 0.0, "end": duration, "title": "Auto Edit",
                "score": None, "hook_text": "", "reason": "Full source edit",
            }]
            from app.storyboard import rendered_story
            if rendered_story(params["url"]):
                # The board has already removed pauses. A second pass would erase silent B-roll.
                selected_candidates[0]["keep_segments"] = [[0.0,duration]]
            job["_candidates"] = selected_candidates
            _save_job_to_disk(job)

        if not selected_candidates:
            def _on_chunk_progress(current_chunk: int, total_chunks: int, msg: str):
                _check_cancelled()
                job["chunk_info"] = {
                    "current": current_chunk,
                    "total": total_chunks,
                    "message": msg
                }
                job["progress"] = f"[{provider_name}] {msg}"
                _save_job_to_disk(job)

            energy_peaks = [] if transcript.get("silent") else extract_audio_energy_peaks(source_path)
            selected_candidates = select_clips_with_ai(
                transcript,
                provider=ai_provider,
                model_name=params.get("ai_model"),
                requested_count=requested_count,
                min_len=params.get("min_len", 15)*float(params.get("speed",1)),
                max_len=params.get("max_len", 60)*float(params.get("speed",1)),
                checkpoint_dir=output_dir,
                on_chunk_progress=_on_chunk_progress,
                cancel_check=_check_cancelled,
                energy_peaks=energy_peaks,
                source_path=source_path,
                topic=(params.get("topic") or "").strip(),
            )
            _check_cancelled()

            # Persist candidates to disk
            job["_candidates"] = selected_candidates
            try:
                with open(candidates_file, "w", encoding="utf-8") as cf:
                    json.dump(selected_candidates, cf, indent=2, ensure_ascii=False)
            except Exception as ce:
                logger.warning(f"Failed to save candidates.json: {ce}")

        _check_cancelled()

        get_job_source_duration(job)
        job["actual_count"] = len(job.get("clips", []))
        if not selected_candidates:
            job["notice"] = ("No moments matched this topic and length. Select a range manually or broaden the search."
                             if params.get("topic") else
                             "No complete moments matched this length. Select a range manually or try Auto Edit.")
            if not params.get("review_before_render") or job.get("_review_confirmed"):
                raise ValueError(job["notice"])
        elif any(c.get("selection_method")=="visual" for c in selected_candidates):
            job["notice"] = ("Visual estimates from local frames. Check each subject and its timing. "
                             "Possible reveals are based on scene changes.")
        elif len(selected_candidates) < requested_count:
            job["notice"] = f"Found {len(selected_candidates)} complete moment{'s' if len(selected_candidates)!=1 else ''} out of a maximum of {requested_count}."

        # Review exactly the same plan the exporter will consume.
        if params.get("review_before_render") and not job.get("_review_confirmed", False):
            review_list = []
            for idx, cand in enumerate(selected_candidates, 1):
                _check_cancelled()
                job["progress"] = f"Preparing edit {idx} of {len(selected_candidates)}..."
                review_list.append(_prepare_candidate(job, cand, idx))
            # A pack should open on the user's edited footage. Keep review separate
            # from publishing, and reuse this exact MP4 if nothing changes.
            if (review_list and params.get("edit_pack") and not params.get("creative_director")
                    and review_list[0]["duration"]<=90):
                job["progress"]="Rendering your first edit for review…"
                _save_job_to_disk(job)
                first=review_list[0]
                try:
                    preview=_render_candidate(job,first,first["clip_index"])
                    _upsert(job["clips"],preview)
                    job["actual_count"]=len(job["clips"])
                    if preview.get("edit_plan",{}).get("creative_director"):
                        first["preflight"] = preview["preflight"]
                        first["edit_plan"]["creative_director"] = preview["edit_plan"]["creative_director"]
                    first.update(rendered_clip_url=preview["download_url"],
                                 rendered_updated_at=preview["updated_at"])
                except (RuntimeError, ValueError) as exc:
                    _check_cancelled()
                    job["notice"]="Preview needs attention. "+str(exc)[:220]
            job["review_candidates"] = review_list
            job["status"] = "awaiting_review"
            job["checkpoint_stage"] = "review"
            job["progress"] = f"Review {len(review_list)} suggested moments." if review_list else job["notice"]
            _save_job_to_disk(job)
            return

        # Step 4: Reframing, Subtitling & Progressively Rendering Clips (Check existing clips on disk)
        _invalidate_archive(job)
        job["status"] = "rendering"
        job["checkpoint_stage"] = "rendering"
        finished_clips = list(job.get("clips", []))

        # Index existing clips by index
        existing_clips_by_idx = {c.get("clip_index"): c for c in finished_clips if c.get("clip_index")}

        for idx, candidate in enumerate(selected_candidates):
            _check_cancelled()
            if candidate.get("enabled") is False:
                continue

            clip_idx = int(candidate.get("clip_index") or (idx + 1))
            output_mp4 = os.path.join(output_dir, f"clip_{clip_idx}.mp4")
            if (clip_idx in existing_clips_by_idx and os.path.isfile(output_mp4)
                    and clip_idx not in job.get("_review_pending", [])):
                continue
            job["progress"] = f"Rendering clip {idx + 1} of {len(selected_candidates)}..."
            _save_job_to_disk(job)
            clip_meta = _render_candidate(job, candidate, clip_idx)
            if clip_idx in job.get("_review_pending", []):
                job["_review_pending"].remove(clip_idx)

            # Update finished clips list
            if clip_idx in existing_clips_by_idx:
                for i_pos, c in enumerate(finished_clips):
                    if c.get("clip_index") == clip_idx:
                        finished_clips[i_pos] = clip_meta
                        break
            else:
                finished_clips.append(clip_meta)

            existing_clips_by_idx[clip_idx] = clip_meta

            # Progressive live update: stream available clips to frontend immediately
            job["clips"] = list(finished_clips)
            job["actual_count"] = len(finished_clips)
            job["progress"] = f"Rendered {len(finished_clips)} of {len(selected_candidates)} clips • Ready to preview & download!"
            _save_job_to_disk(job)

        _check_cancelled()

        # Step 5: Create Download-All Zip Archive with Metadata Guide
        _create_zip_archive(job_id, output_dir, finished_clips, params)
        job["_zip_invalid"] = False

        job["clips"] = finished_clips
        job["status"] = "done"
        job["can_resume"] = False
        job["checkpoint_stage"] = "done"
        job["progress"] = "Your full video is ready." if params.get("auto_edit") else f"Rendered {len(finished_clips)} clips."
        job["zip_download_url"] = f"/api/jobs/{job_id}/download-all"
        _save_job_to_disk(job)

    except JobCancelledException:
        logger.info(f"Job {job_id} successfully cancelled and stopped.")
        job["status"] = "cancelled"
        job["is_cancelled"] = True
        job["error"] = None
        job["can_resume"] = False
        job["progress"] = "Process stopped by user."
        _save_job_to_disk(job)
        return

    except Exception as e:
        if is_job_cancelled(job_id) or "cancelled by user" in str(e).lower() or "download aborted" in str(e).lower():
            logger.info(f"Job {job_id} stopped via cancellation exception: {e}")
            job["status"] = "cancelled"
            job["is_cancelled"] = True
            job["error"] = None
            job["can_resume"] = False
            job["progress"] = "Process stopped by user."
            _save_job_to_disk(job)
            return

        logger.error(f"Error processing job {job_id}: {e}", exc_info=True)
        job["status"] = "error"
        job["error"] = str(e)
        job["can_resume"] = True
        job["progress"] = f"Paused / Interrupted: {str(e)}"
        _save_job_to_disk(job)


def _create_zip_archive(job_id: str, output_dir: str, finished_clips: list, params: dict):
    """Creates the clips summary text and zip archive."""
    summary_txt_path = os.path.join(output_dir, "clips_summary.txt")
    with open(summary_txt_path, "w", encoding="utf-8") as sf:
        sf.write(f"=== ClipStudio - Project {job_id} ===\n")
        sf.write(f"Total Clips Generated: {len(finished_clips)}\n\n")
        for i, c in enumerate(finished_clips, 1):
            i = c.get("clip_index") or i
            master_tag = " ⭐ [MASTER REEL]" if c.get("is_master_reel") else ""
            sf.write(f"Clip {i}: {c.get('title', f'Clip #{i}')}{master_tag}\n")
            sf.write(f"  File: clip_{i}.mp4\n")
            sf.write(f"  Hook: {c.get('hook_text', '')}\n")
            if c.get("score") is not None:
                sf.write(f"  Hook score: {c['score']}/10\n")
            sf.write(f"  Duration: {c.get('duration', 0)}s ({c.get('start', 0)}s -> {c.get('end', 0)}s)\n")
            sf.write(f"  Alt Titles:\n")
            for at in c.get("alt_titles", []):
                sf.write(f"    - {at}\n")
            sf.write(f"  Caption: {c.get('description', '')}\n")
            hashtags_str = " ".join(f"#{h}" for h in c.get("hashtags", []))
            sf.write(f"  Hashtags: {hashtags_str}\n")
            sf.write(f"  Reason: {c.get('reason', '')}\n\n")

    zip_path = os.path.join(output_dir, f"all_clips_{job_id}.zip")
    temp = zip_path + "." + uuid.uuid4().hex
    from app.pipeline.handoff import add_media
    source = get_job_source_path(job_id)
    info = probe_media_info(source) if source else {}
    source_name = Path(source).name if source else "source.mp4"
    try:
        with zipfile.ZipFile(temp, "w") as zipf:
            zipf.write(summary_txt_path, "clips_summary.txt")
            entries = [add_media(zipf, clip, info, source_name) for clip in finished_clips]
            zipf.writestr("manifest.json", json.dumps({"version":1, "clips":entries},
                                                     ensure_ascii=False, indent=2))
            zipf.writestr("timeline/README.txt", (
                "Open the OTIO timeline for matching cuts, audio and timed caption markers. Import the SRT for a subtitle track. "
                "Import the FCPXML as an editable cut list and relink the offline source to your original camera file. "
                "FCPXML includes editable caption cues. If your editor skips them, import the matching SRT on a "
                "subtitle track. Use the rendered MP4 as reference for framing, "
                "music, overlays, transitions and color. These effects are baked only into the MP4. "
                "Layer cues are listed in edited seconds in markers.json. CSV out frames are exclusive. "
                "Variable-rate footage uses average frame rate, so check sync against the MP4."))
        os.replace(temp, zip_path)
    finally:
        Path(temp).unlink(missing_ok=True)


@_project_render
def start_reviewed_render(job_id: str, reviewed_candidates: List[Dict[str, Any]]) -> dict:
    """
    Applies user-customized timeline/caption/style edits from the pre-render review stage
    and starts rendering the enabled clips.
    """
    job = get_job(job_id)
    if not job:
        raise ValueError(f"Job {job_id} not found")
    if job.get("status") not in ("awaiting_review", "done", "error", "cancelled"):
        raise ValueError(f"Job {job_id} is currently {job.get('status')} and cannot start reviewed render.")

    enabled = [c for c in reviewed_candidates if c.get("enabled", True)]
    if not enabled:
        raise ValueError("Please keep at least one clip enabled to render.")

    cleaned = []
    selected = set()
    for i, edits in enumerate(enabled, 1):
        idx = int(edits.get("clip_index") or i)
        if idx <= 0 or idx in selected:
            raise ValueError("Each clip needs a unique positive index.")
        selected.add(idx)
        base = _lookup(job.get("review_candidates"), idx) or {}
        candidate = _merge_edits(base, edits, idx)
        _validate_range(job, candidate)
        rendered = _lookup(job.get("clips"), idx) or {}
        # Never trust a cached UI flag to reuse a render after edits.
        if (not base.get("rendered_clip_url") or candidate.get("rendered_clip_url") != base["rendered_clip_url"]
                or base.get("rendered_updated_at") != rendered.get("updated_at")
                or any(candidate.get(k) != base.get(k) for k in edits if k not in {"enabled", "rendered_updated_at"})):
            candidate.pop("rendered_clip_url", None)
            candidate.pop("rendered_updated_at", None)
        cleaned.append(candidate)
    output_dir = os.path.join(settings.STORAGE_DIR, job_id)
    candidates_file = os.path.join(output_dir, "candidates.json")
    # Leave previous metadata available until the archive and replacement succeed.
    _invalidate_archive(job)
    job["clips"] = [c for c in job.get("clips", []) if c["clip_index"] in selected]
    job["_review_pending"] = [c["clip_index"] for c in cleaned if not c.get("rendered_clip_url")]
    job["_candidates"] = cleaned
    job["review_candidates"] = cleaned
    job["_review_confirmed"] = True
    job["actual_count"] = len(job["clips"])
    cancelled_jobs.discard(job_id)
    job["status"] = "pending"
    job["error"] = None
    job["is_cancelled"] = False
    job["progress"] = f"Starting render of {len(cleaned)} customized clips..."
    try:
        with open(candidates_file, "w", encoding="utf-8") as cf:
            json.dump(cleaned, cf, indent=2, ensure_ascii=False)
    except Exception as ce:
        logger.warning(f"Failed to save reviewed candidates.json: {ce}")

    _save_job_to_disk(job)
    executor.submit(process_job_pipeline, job_id)
    return job


@_project_render
def render_single_candidate(
    job_id: str,
    clip_index: int,
    candidate_override: Optional[Dict[str, Any]] = None,
) -> dict:
    """Render a reviewed or manually added range without confirming the batch."""
    job = get_job(job_id)
    if not job or not get_job_source_path(job_id):
        raise ValueError("Source video not found.")
    if job["status"] not in ("awaiting_review", "done", "error"):
        raise ValueError("Wait for the current render to finish.")
    candidates = list(job.get("review_candidates") or [])
    base = _lookup(candidates, clip_index) or {}
    candidate = _merge_edits(base, candidate_override or {}, clip_index)
    clip = _render_candidate(job, candidate, clip_index)
    reviewed = {k: v for k, v in clip.items() if not k.startswith("_") and k != "filepath"}
    reviewed.update(rendered_clip_url=clip["download_url"], rendered_updated_at=clip["updated_at"])
    _upsert(candidates, reviewed)
    job["review_candidates"] = candidates
    _upsert(job["clips"], clip)
    job["actual_count"] = len(job["clips"])
    _refresh_archive(job)
    _save_job_to_disk(job)
    return clip


def _merge_edits(base, edits, index):
    result = dict(base)
    if ("start" in edits and edits["start"] != base.get("start")
            or "end" in edits and edits["end"] != base.get("end")):
        result.pop("keep_segments", None)
    if "music_preset" in edits and "custom_music_path" not in edits:
        if edits["music_preset"] == "none" or edits["music_preset"] != base.get("music_preset"):
            result["custom_music_path"] = None
    if not edits.get("rendered_clip_url"):
        result.pop("rendered_clip_url", None)
        result.pop("rendered_updated_at", None)
    result.update({k: v for k, v in edits.items() if not k.startswith("_") and k != "filepath"})
    if "start" not in result or "end" not in result:
        raise ValueError("Select a start and end for the new clip.")
    result["clip_index"] = index
    return result


def _refresh_archive(job):
    job_id = job["job_id"]
    _create_zip_archive(job_id, os.path.join(settings.STORAGE_DIR, job_id), job["clips"], job["params"])
    job["_zip_invalid"] = False
    job["zip_download_url"] = f"/api/jobs/{job_id}/download-all"


def get_clip_editor_data(job_id: str, clip_index: int, is_candidate: bool = False) -> dict:
    """
    Returns full timeline editor payload for a job clip (or pre-render candidate):
    source_url, source_duration, keep_segments, editable captions, and style metadata.
    """
    job = get_job(job_id)
    if not job:
        raise ValueError(f"Job {job_id} not found")

    source_path = get_job_source_path(job_id)
    if not source_path:
        raise ValueError("Source video not found on disk for this job.")

    source_duration = get_job_source_duration(job)
    output_dir = os.path.join(settings.STORAGE_DIR, job_id)
    transcript = job.get("_transcript")
    if not transcript:
        transcript_file = os.path.join(output_dir, "transcript.json")
        if os.path.exists(transcript_file):
            with open(transcript_file, "r", encoding="utf-8") as tf:
                transcript = json.load(tf)
                job["_transcript"] = transcript

    if is_candidate or job.get("status") == "awaiting_review":
        items = job.get("review_candidates") or job.get("_candidates") or []
    else:
        items = job.get("clips") or []

    params = job["params"]
    idx = int(clip_index)
    item = _lookup(items, idx)
    manual = not item
    if manual:
        if not is_candidate or idx < 1:
            raise ValueError("Clip not found.")
        end = min(source_duration, float(params.get("max_len") or 60))
        item = _prepare_candidate(job, {"start": 0, "end": end, "keep_segments": [[0, end]],
                                         "title": f"Clip {idx}"}, idx)

    c_start = float(item.get("start", 0.0))
    c_end = float(item.get("end", max(c_start + 5.0, 15.0)))
    keep_segments = item.get("keep_segments") or [[c_start, c_end]]

    buf_start = max(0.0, c_start - 20.0)
    buf_end = min(source_duration, c_end + 20.0) if source_duration > 0 else (c_end + 20.0)

    if manual:
        buf_start, buf_end = 0, source_duration
    if item.get("custom_captions") is not None:
        captions = item["custom_captions"]
    else:
        chunk_sz = int((item.get("custom_subtitle_style") or {}).get("chunk_size") or (1 if item.get("subtitle_style") == "big_center_word" else 4))
        captions = extract_editable_captions(
            (transcript or {}).get("segments", []),
            buf_start,
            buf_end,
            chunk_size=chunk_sz,
        )

    wf_data = extract_audio_waveform_and_silences(source_path, buf_start, buf_end)
    public_item = {k: v for k, v in item.items() if not k.startswith("_")}
    item_edit_plan = item.get("edit_plan")
    if not item_edit_plan:
        item_edit_plan = _prepare_candidate(job, item, idx)["edit_plan"]
    return {
        "job_id": job_id,
        "clip_index": idx,
        "is_candidate": bool(is_candidate or job.get("status") == "awaiting_review"),
        "source_url": f"/api/jobs/{job_id}/source",
        "source_duration": source_duration,
        "clip": public_item,
        "keep_segments": keep_segments,
        "captions": captions,
        "waveform": wf_data.get("waveform", []),
        "silences": wf_data.get("silences", []),
        "edit_plan": item_edit_plan,
        "has_original_backup": bool(item.get("_original_backup")),
    }


@_project_render
def re_render_clip(
    job_id: str,
    clip_index: int,
    subtitle_style: Optional[str] = None,
    color_filter: Optional[str] = None,
    music_preset: Optional[str] = None,
    music_volume: Optional[float] = None,
    custom_music_path: Optional[str] = None,
    speed: Optional[float] = None,
    keep_segments: Optional[List[List[float]]] = None,
    start: Optional[float] = None,
    end: Optional[float] = None,
    hook_text: Optional[str] = None,
    title: Optional[str] = None,
    custom_subtitle_style: Optional[Dict[str, Any]] = None,
    custom_captions: Optional[List[Dict[str, Any]]] = None,
    reframe_mode: Optional[str] = None,
    aspect_ratio: Optional[str] = None,
    split_left_x: Optional[float] = None,
    split_right_x: Optional[float] = None,
    crop_offset_x: Optional[float] = None,
    video_quality: Optional[str] = None,
    end_card_thumbnail: Optional[str] = None,
    end_card_duration: Optional[float] = None,
    edit_plan: Optional[Dict[str, Any]] = None,
    reset_to_original: bool = False,
) -> dict:
    """Re-render from the persisted timeline, keeping a full first-version snapshot."""
    changes = {key: value for key, value in locals().items()
               if value is not None and key not in ("job_id", "clip_index", "reset_to_original")}
    job = get_job(job_id)
    if not job or job.get("status") not in ("done", "rendering", "re_rendering", "awaiting_review"):
        raise ValueError("This project is not ready for editing.")
    previous = _lookup(job["clips"], clip_index)
    if not previous:
        raise ValueError("Clip not found.")
    backup = previous.get("_original_backup") or deepcopy(previous)
    candidate = {**previous, **backup} if reset_to_original else _merge_edits(previous, changes, clip_index)
    if not reset_to_original and "edit_plan" not in changes and any(
            key in changes and changes[key]!=previous.get(key) for key in ("music_preset","custom_music_path")):
        candidate["edit_plan"] = deepcopy(previous.get("edit_plan") or {})
        if candidate["edit_plan"]:
            candidate["edit_plan"].setdefault("layers", {})["music"] = bool(
                candidate.get("custom_music_path") or candidate.get("music_preset") not in (None, "none")
            )
    clip = _render_candidate(job, candidate, clip_index)
    if not reset_to_original:
        clip["_original_backup"] = backup
        clip["has_original_backup"] = True
    _upsert(job["clips"], clip)
    if job["status"] != "re_rendering":
        _refresh_archive(job)
    _save_job_to_disk(job)
    return clip


@_project_render
def re_render_all_clips(
    job_id: str,
    subtitle_style: Optional[str] = None,
    color_filter: Optional[str] = None,
    music_preset: Optional[str] = None,
    music_volume: Optional[float] = None,
    custom_music_path: Optional[str] = None,
    speed: Optional[float] = None,
    end_card_thumbnail: Optional[str] = None,
    end_card_duration: Optional[float] = None,
    reframe_mode: Optional[str] = None,
    aspect_ratio: Optional[str] = None,
    split_left_x: Optional[float] = None,
    split_right_x: Optional[float] = None,
    crop_offset_x: Optional[float] = None,
    video_quality: Optional[str] = None,
    custom_subtitle_style: Optional[Dict[str, Any]] = None,
    edit_plan: Optional[Dict[str, Any]] = None,
    batch_fields: Optional[List[str]] = None,
) -> dict:
    """Publish only a coherent archive, including after a partial batch."""
    request = locals().copy()
    from app.pipeline.batch_style import batch_changes
    job = get_job(job_id)
    if not job or job.get("status") not in ("done", "rendering"):
        raise ValueError("Wait for this job to finish before applying a style.")
    prev_status = job["status"]
    results = [{"clip_index":clip.get("clip_index") or i, "status":"pending"}
               for i,clip in enumerate(job["clips"], 1)]
    job.update(status="re_rendering", batch_results=results, batch_error=None,
               progress="Applying the selected style fields…")
    _invalidate_archive(job)
    _save_job_to_disk(job)
    try:
        for i, (clip, result) in enumerate(zip(job["clips"], results), 1):
            _check_job(job_id)
            job["progress"] = f"Re-rendering clip {i}/{len(results)}…"
            result["status"] = "rendering"
            changes = batch_changes(clip, request, (job.get("_transcript") or {}).get("segments", []))
            if changes:
                re_render_clip(job_id=job_id, clip_index=result["clip_index"], **changes)
                result["status"] = "updated"
            else:
                result["status"] = "unchanged"
        _refresh_archive(job)
        job["status"] = "done"
        job["progress"] = "Selected fields applied. Locked layers were preserved."
        _save_job_to_disk(job)
        return job
    except Exception as exc:
        for result in results:
            if result["status"] == "rendering":
                result.update(status="failed", error=str(exc))
            elif result["status"] == "pending":
                result["status"] = "skipped"
        job["batch_error"] = str(exc)
        if is_job_cancelled(job_id):
            job["status"] = "cancelled"
        else:
            job["status"] = prev_status
            # Publish a consistent snapshot of the versions actually on disk.
            # If this fails leave the download route explicitly blocked.
            try:
                _refresh_archive(job)
            except Exception as archive_error:
                job["batch_error"] += f" Archive unavailable: {archive_error}"
        job["progress"] = "Batch interrupted. " + job["batch_error"]
        _save_job_to_disk(job)
        raise
