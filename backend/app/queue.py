import os
import time
import uuid
import json
import zipfile
import logging
from typing import Dict, Any, List, Optional
from concurrent.futures import ThreadPoolExecutor

from app.pipeline.downloader import download_video, cleanup_stale_source_downloads, _looks_like_complete_media_file
from app.pipeline.transcriber import transcribe_audio
from app.pipeline.selector import select_clips_with_ai
from app.pipeline.reframe import compute_smart_reframe_path, get_center_crop
from app.pipeline.captions import generate_ass_subtitles
from app.pipeline.render import render_clip
from app.config import settings

logger = logging.getLogger(__name__)

# In-memory store for jobs (backed up on disk)
jobs_db: Dict[str, Dict[str, Any]] = {}
cancelled_jobs: set = set()
executor = ThreadPoolExecutor(max_workers=4)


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
        with open(job_file, "w", encoding="utf-8") as f:
            json.dump(job, f, indent=2, ensure_ascii=False)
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
    if job.get("status") in ("downloading", "transcribing", "selecting_clips", "rendering"):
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
    ai_provider = params.get("ai_provider", settings.DEFAULT_AI_PROVIDER)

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
                job["progress"] = "Downloading source video with yt-dlp..."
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
            job["progress"] = "Transcribing audio & generating word timestamps with Whisper..."
            _save_job_to_disk(job)
            transcript = transcribe_audio(source_path, language=params.get("language", "auto"), cancel_check=_check_cancelled)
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

            selected_candidates = select_clips_with_ai(
                transcript,
                provider=ai_provider,
                model_name=params.get("ai_model"),
                requested_count=requested_count,
                min_len=params.get("min_len", 15),
                max_len=params.get("max_len", 60),
                checkpoint_dir=output_dir,
                on_chunk_progress=_on_chunk_progress,
                cancel_check=_check_cancelled,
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

        job["actual_count"] = len(job.get("clips", []))
        if len(selected_candidates) < requested_count:
            job["notice"] = f"Requested up to {requested_count} clips; found {len(selected_candidates)} high-scoring standalone viral moments."

        # Step 4: Reframing, Subtitling & Progressively Rendering Clips (Check existing clips on disk)
        job["status"] = "rendering"
        job["checkpoint_stage"] = "rendering"
        finished_clips = list(job.get("clips", []))
        job_speed = float(params.get("speed", 1.0))
        job_quality = params.get("video_quality", "1080p")

        # Index existing clips by index
        existing_clips_by_idx = {c.get("clip_index"): c for c in finished_clips if c.get("clip_index")}

        for idx, candidate in enumerate(selected_candidates):
            _check_cancelled()

            clip_idx = idx + 1
            clip_id = f"{job_id}_{clip_idx}"
            clip_dir = os.path.join(output_dir, f"clip_{clip_idx}")
            os.makedirs(clip_dir, exist_ok=True)
            output_mp4 = os.path.join(output_dir, f"clip_{clip_idx}.mp4")

            # Check if this clip was already fully rendered on disk
            if clip_idx in existing_clips_by_idx and os.path.exists(output_mp4) and os.path.getsize(output_mp4) > 10000:
                logger.info(f"Job {job_id}: Clip #{clip_idx} already rendered. Skipping.")
                continue

            job["progress"] = f"Rendering clip {clip_idx} of {len(selected_candidates)}... ({len(finished_clips)} ready for download)"
            _save_job_to_disk(job)

            # Reframe tracking
            if params.get("auto_reframe", True):
                reframe_data = compute_smart_reframe_path(source_path, candidate["start"], candidate["end"])
            else:
                reframe_data = get_center_crop(source_path)

            _check_cancelled()

            # Subtitle generation (with speed compensation)
            ass_path = os.path.join(clip_dir, "subtitles.ass")
            generate_ass_subtitles(
                transcript["segments"],
                candidate["start"],
                candidate["end"],
                ass_path,
                style_key=params.get("subtitle_style", "bold_karaoke_yellow"),
                hook_text=candidate.get("hook_text", ""),
                video_speed=job_speed,
            )

            _check_cancelled()

            # Render final MP4 (with optional music, speed, and resolution quality)
            render_clip(
                source_path,
                candidate["start"],
                candidate["end"],
                reframe_data,
                params.get("color_filter", "none"),
                ass_path,
                output_mp4,
                music_preset=params.get("music_preset", "none"),
                music_volume=float(params.get("music_volume", 0.15)),
                custom_music_path=params.get("custom_music_path"),
                speed=job_speed,
                video_quality=job_quality,
            )

            clip_meta = {
                "clip_id": clip_id,
                "clip_index": clip_idx,
                "title": candidate.get("title", f"Viral Clip #{clip_idx}"),
                "alt_titles": candidate.get("alt_titles", []),
                "description": candidate.get("description", ""),
                "hashtags": candidate.get("hashtags", []),
                "hook_text": candidate.get("hook_text", ""),
                "score": candidate.get("score", 8),
                "reason": candidate.get("reason", ""),
                "duration": round((candidate["end"] - candidate["start"]) / job_speed, 1),
                "start": candidate["start"],
                "end": candidate["end"],
                "speed": job_speed,
                "video_quality": job_quality,
                "is_master_reel": candidate.get("is_master_reel", False),
                "subtitle_style": params.get("subtitle_style", "bold_karaoke_yellow"),
                "color_filter": params.get("color_filter", "none"),
                "music_preset": params.get("music_preset", "none"),
                "download_url": f"/api/clips/{job_id}/clip_{clip_idx}.mp4",
                "filepath": output_mp4,
                "updated_at": int(time.time() * 1000),
                # Cached reframe data for fast re-rendering
                "_reframe_data": reframe_data,
            }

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

        job["clips"] = finished_clips
        job["status"] = "done"
        job["can_resume"] = False
        job["checkpoint_stage"] = "done"
        job["progress"] = f"All {len(finished_clips)} clips rendered successfully with catchy titles!"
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
        sf.write(f"=== AI Clipping Agent - Job {job_id} ===\n")
        sf.write(f"Source: {params.get('url')}\n")
        sf.write(f"Total Clips Generated: {len(finished_clips)}\n\n")
        for i, c in enumerate(finished_clips, 1):
            master_tag = " ⭐ [MASTER REEL]" if c.get("is_master_reel") else ""
            sf.write(f"Clip {i}: {c.get('title', f'Clip #{i}')}{master_tag}\n")
            sf.write(f"  File: clip_{i}.mp4\n")
            sf.write(f"  Hook: {c.get('hook_text', '')}\n")
            sf.write(f"  Virality Score: {c.get('score', 8)}/10\n")
            sf.write(f"  Duration: {c.get('duration', 0)}s ({c.get('start', 0)}s -> {c.get('end', 0)}s)\n")
            sf.write(f"  Alt Titles:\n")
            for at in c.get("alt_titles", []):
                sf.write(f"    - {at}\n")
            sf.write(f"  Caption: {c.get('description', '')}\n")
            hashtags_str = " ".join(f"#{h}" for h in c.get("hashtags", []))
            sf.write(f"  Hashtags: {hashtags_str}\n")
            sf.write(f"  Reason: {c.get('reason', '')}\n\n")

    zip_path = os.path.join(output_dir, f"all_clips_{job_id}.zip")
    with zipfile.ZipFile(zip_path, 'w') as zipf:
        zipf.write(summary_txt_path, "clips_summary.txt")
        for clip in finished_clips:
            if os.path.exists(clip["filepath"]):
                zipf.write(clip["filepath"], os.path.basename(clip["filepath"]))


def re_render_clip(
    job_id: str,
    clip_index: int,
    subtitle_style: Optional[str] = None,
    color_filter: Optional[str] = None,
    music_preset: Optional[str] = None,
    music_volume: Optional[float] = None,
    custom_music_path: Optional[str] = None,
    speed: Optional[float] = None,
) -> dict:
    """
    Re-renders a single clip with new subtitle/filter/music/speed settings.
    Returns the updated clip metadata dict.
    """
    job = get_job(job_id)
    if not job:
        raise ValueError(f"Job {job_id} not found")
    if job.get("status") not in ("done", "rendering", "re_rendering"):
        raise ValueError(f"Job {job_id} is not ready for re-rendering (status={job.get('status')})")
    
    clips = job.get("clips", [])
    if not clips:
        raise ValueError(f"Job {job_id} has no clips ready to re-render yet.")

    # Graceful index handling (1-indexed base)
    if clip_index <= 0:
        clip_index = 1
    if clip_index > len(clips):
        raise ValueError(f"Clip #{clip_index} out of range (Job has {len(clips)} available clip{'s' if len(clips) > 1 else ''})")

    clip = clips[clip_index - 1]
    source_path = job.get("_source_path")
    output_dir = os.path.join(settings.STORAGE_DIR, job_id)

    # If source path is missing in memory, check disk
    if not source_path or not os.path.exists(source_path):
        candidate_source = os.path.join(output_dir, "source.mp4")
        if os.path.exists(candidate_source):
            source_path = candidate_source
            job["_source_path"] = source_path
        else:
            raise ValueError("Source video no longer cached. Cannot re-render.")

    transcript = job.get("_transcript")
    if not transcript:
        transcript_file = os.path.join(output_dir, "transcript.json")
        if os.path.exists(transcript_file):
            try:
                with open(transcript_file, "r", encoding="utf-8") as tf:
                    transcript = json.load(tf)
                    job["_transcript"] = transcript
            except Exception:
                pass

    clip_dir = os.path.join(output_dir, f"clip_{clip_index}")
    os.makedirs(clip_dir, exist_ok=True)

    # Determine new settings (fall back to current clip settings)
    new_subtitle = subtitle_style or clip.get("subtitle_style", "bold_karaoke_yellow")
    new_filter = color_filter or clip.get("color_filter", "none")
    new_music = music_preset if music_preset is not None else clip.get("music_preset", "none")
    new_volume = music_volume if music_volume is not None else 0.15
    new_speed = float(speed) if speed is not None else float(clip.get("speed", 1.0))
    video_quality = clip.get("video_quality") or job.get("params", {}).get("video_quality", "1080p")

    reframe_data = clip.get("_reframe_data") or get_center_crop(source_path)

    # Re-generate subtitle file (with speed timing scaling)
    ass_path = os.path.join(clip_dir, f"subtitles_{new_subtitle}_{int(new_speed*100)}.ass")
    if transcript and "segments" in transcript:
        generate_ass_subtitles(
            transcript["segments"],
            clip["start"],
            clip["end"],
            ass_path,
            style_key=new_subtitle,
            hook_text=clip.get("hook_text", ""),
            video_speed=new_speed,
        )
    else:
        ass_path = os.path.join(clip_dir, "subtitles.ass")

    # Re-render the clip
    output_mp4 = clip["filepath"]
    render_clip(
        source_path,
        clip["start"],
        clip["end"],
        reframe_data,
        new_filter,
        ass_path,
        output_mp4,
        music_preset=new_music,
        music_volume=new_volume,
        custom_music_path=custom_music_path,
        speed=new_speed,
        video_quality=video_quality,
    )

    # Update stored metadata with fresh timestamp token to bust browser media cache
    clip["subtitle_style"] = new_subtitle
    clip["color_filter"] = new_filter
    clip["music_preset"] = new_music
    clip["speed"] = new_speed
    clip["video_quality"] = video_quality
    clip["duration"] = round((clip["end"] - clip["start"]) / new_speed, 1)
    clip["updated_at"] = int(time.time() * 1000)
    _save_job_to_disk(job)

    return clip


def re_render_all_clips(
    job_id: str,
    subtitle_style: Optional[str] = None,
    color_filter: Optional[str] = None,
    music_preset: Optional[str] = None,
    music_volume: Optional[float] = None,
    custom_music_path: Optional[str] = None,
    speed: Optional[float] = None,
) -> dict:
    """
    Batch re-renders all clips in a job with the same new settings.
    Returns updated job dict.
    """
    job = get_job(job_id)
    if not job:
        raise ValueError(f"Job {job_id} not found")
    if job.get("status") not in ("done", "rendering"):
        raise ValueError(f"Job {job_id} is not in a valid state to re-render.")

    prev_status = job.get("status", "done")
    job["status"] = "re_rendering"
    job["progress"] = "Re-rendering all clips with new style settings..."
    _save_job_to_disk(job)

    try:
        for i, clip in enumerate(job["clips"], 1):
            job["progress"] = f"Re-rendering clip {i}/{len(job['clips'])}..."
            re_render_clip(
                job_id=job_id,
                clip_index=i,
                subtitle_style=subtitle_style,
                color_filter=color_filter,
                music_preset=music_preset,
                music_volume=music_volume,
                custom_music_path=custom_music_path,
                speed=speed,
            )

        # Rebuild ZIP with updated clips
        output_dir = os.path.join(settings.STORAGE_DIR, job_id)
        _create_zip_archive(job_id, output_dir, job["clips"], job["params"])

        job["status"] = "done"
        job["progress"] = "All clips re-rendered with new style!"
        _save_job_to_disk(job)
        return job
    except Exception as e:
        logger.error(f"Batch re-render failed for job {job_id}: {e}", exc_info=True)
        job["status"] = prev_status
        job["progress"] = f"Re-render partially failed: {str(e)}"
        _save_job_to_disk(job)
        raise
