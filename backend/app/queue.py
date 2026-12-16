import os
import time
import uuid
import json
import zipfile
import logging
from typing import Dict, Any, List, Optional
from concurrent.futures import ThreadPoolExecutor

from app.pipeline.downloader import download_video, cleanup_stale_source_downloads, _looks_like_complete_media_file
from app.pipeline.transcriber import (
    transcribe_audio,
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
    transcript = job.get("_transcript") or {}
    if transcript.get("duration") and float(transcript["duration"]) > 0:
        job["source_duration"] = round(float(transcript["duration"]), 2)
        return job["source_duration"]
    source_path = get_job_source_path(job["job_id"])
    if source_path:
        info = probe_media_info(source_path)
        if info.get("duration", 0) > 0:
            job["source_duration"] = round(float(info["duration"]), 2)
            return job["source_duration"]
    return 0.0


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
            job["progress"] = "Transcribing audio & generating accurate word timestamps..."
            _save_job_to_disk(job)
            transcript = transcribe_audio(
                source_path,
                language=params.get("language", "auto"),
                cancel_check=_check_cancelled,
                caption_prompt=params.get("caption_prompt", ""),
            )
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

            energy_peaks = extract_audio_energy_peaks(source_path)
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
                energy_peaks=energy_peaks,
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
        if len(selected_candidates) < requested_count:
            job["notice"] = f"Requested up to {requested_count} clips; found {len(selected_candidates)} high-scoring standalone viral moments."

        # Optional Pre-Render Review Checkpoint (paused for Timeline Editor before FFmpeg rendering)
        if params.get("review_before_render") and not job.get("_review_confirmed", False):
            review_list = []
            for idx, cand in enumerate(selected_candidates, 1):
                c_start = float(cand["start"])
                c_end = float(cand["end"])
                c_speed = float(cand.get("speed") or params.get("speed", 1.0))
                review_list.append({
                    "clip_index": idx,
                    "title": cand.get("title", f"Viral Clip #{idx}"),
                    "alt_titles": cand.get("alt_titles", []),
                    "description": cand.get("description", ""),
                    "hashtags": cand.get("hashtags", []),
                    "hook_text": cand.get("hook_text", ""),
                    "score": cand.get("score", 8),
                    "reason": cand.get("reason", ""),
                    "start": c_start,
                    "end": c_end,
                    "keep_segments": cand.get("keep_segments") or [[c_start, c_end]],
                    "duration": round((c_end - c_start) / c_speed, 1),
                    "speed": c_speed,
                    "subtitle_style": cand.get("subtitle_style") or params.get("subtitle_style", "bold_karaoke_yellow"),
                    "color_filter": cand.get("color_filter") or params.get("color_filter", "none"),
                    "music_preset": cand.get("music_preset") or params.get("music_preset", "none"),
                    "music_volume": float(cand.get("music_volume", params.get("music_volume", 0.15))),
                    "end_card_thumbnail": cand.get("end_card_thumbnail") or params.get("end_card_thumbnail"),
                    "end_card_duration": float(cand.get("end_card_duration", params.get("end_card_duration", 5.0))),
                    "is_master_reel": cand.get("is_master_reel", False),
                    "enabled": cand.get("enabled", True),
                })
            job["review_candidates"] = review_list
            job["status"] = "awaiting_review"
            job["checkpoint_stage"] = "review"
            job["progress"] = f"Selected {len(review_list)} clips. Review & customize on the timeline before rendering."
            _save_job_to_disk(job)
            return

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
            if candidate.get("enabled") is False:
                continue

            clip_idx = int(candidate.get("clip_index") or (idx + 1))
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

            c_start = float(candidate["start"])
            c_end = float(candidate["end"])
            c_keep = normalize_keep_segments(candidate.get("keep_segments"), c_start, c_end)
            c_keep_lists = [[s, e] for s, e in c_keep]
            c_start = c_keep[0][0]
            c_end = c_keep[-1][1]
            c_speed = float(candidate.get("speed") or job_speed)
            c_sub_style = candidate.get("subtitle_style") or params.get("subtitle_style", "bold_karaoke_yellow")
            c_custom_style = candidate.get("custom_subtitle_style")
            c_custom_captions = candidate.get("custom_captions")
            c_filter = candidate.get("color_filter") or params.get("color_filter", "none")
            c_music = candidate.get("music_preset") if candidate.get("music_preset") is not None else params.get("music_preset", "none")
            c_music_vol = float(candidate.get("music_volume", params.get("music_volume", 0.15)))
            c_custom_music = candidate.get("custom_music_path") or params.get("custom_music_path")
            c_hook = candidate.get("hook_text", "")
            c_reframe_mode = candidate.get("reframe_mode") or ("auto" if params.get("auto_reframe", True) else "center")
            c_crop_offset_x = candidate.get("crop_offset_x")
            c_end_thumb = candidate.get("end_card_thumbnail") if candidate.get("end_card_thumbnail") is not None else params.get("end_card_thumbnail")
            c_end_dur = float(candidate.get("end_card_duration", params.get("end_card_duration", 5.0)))

            # Build 7-layer Moonshot EditPlan (auto-clean audio, zooms, SFX, transitions)
            c_edit_plan = candidate.get("edit_plan")
            if not c_edit_plan:
                wf_clip = extract_audio_waveform_and_silences(source_path, c_start, c_end)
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
                    existing_keep_segments=candidate.get("keep_segments"),
                )
                c_keep = normalize_keep_segments(c_edit_plan.get("keep_segments"), c_start, c_end)
                c_keep_lists = [[s, e] for s, e in c_keep]
                c_start = c_keep[0][0]
                c_end = c_keep[-1][1]

            # Reframe tracking
            if c_reframe_mode == "manual" and c_crop_offset_x is not None:
                reframe_data = get_manual_crop(source_path, offset_x=float(c_crop_offset_x))
            elif c_reframe_mode == "center":
                reframe_data = get_center_crop(source_path)
            else:
                reframe_data = compute_smart_reframe_path(source_path, c_start, c_end)

            _check_cancelled()

            # Subtitle generation (with keep_segments & speed compensation)
            ass_path = os.path.join(clip_dir, "subtitles.ass")
            generate_ass_subtitles(
                transcript["segments"],
                c_start,
                c_end,
                ass_path,
                style_key=c_sub_style,
                hook_text=c_hook,
                video_speed=c_speed,
                keep_segments=c_keep_lists,
                custom_style=c_custom_style,
                custom_captions=c_custom_captions,
            )

            _check_cancelled()

            # Render final MP4 (with optional music, speed, keep_segments, and resolution quality)
            render_clip(
                source_path,
                c_start,
                c_end,
                reframe_data,
                c_filter,
                ass_path,
                output_mp4,
                music_preset=c_music,
                music_volume=c_music_vol,
                custom_music_path=c_custom_music,
                speed=c_speed,
                video_quality=job_quality,
                keep_segments=c_keep_lists,
                end_card_thumbnail=c_end_thumb or None,
                end_card_duration=c_end_dur,
                edit_plan=c_edit_plan,
            )

            raw_dur = sum(e - s for s, e in c_keep)
            clip_meta = {
                "clip_id": clip_id,
                "clip_index": clip_idx,
                "title": candidate.get("title", f"Viral Clip #{clip_idx}"),
                "alt_titles": candidate.get("alt_titles", []),
                "description": candidate.get("description", ""),
                "hashtags": candidate.get("hashtags", []),
                "hook_text": c_hook,
                "score": candidate.get("score", 8),
                "reason": candidate.get("reason", ""),
                "duration": round(raw_dur / c_speed, 1),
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
                "crop_offset_x": c_crop_offset_x,
                "end_card_thumbnail": c_end_thumb or None,
                "end_card_duration": c_end_dur,
                "edit_plan": c_edit_plan,
                "has_original_backup": False,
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

    # Normalize each candidate
    cleaned = []
    for c in enabled:
        s = float(c.get("start", 0.0))
        e = float(c.get("end", s + 10.0))
        norm = normalize_keep_segments(c.get("keep_segments"), s, e)
        c_copy = dict(c)
        c_copy["start"] = norm[0][0]
        c_copy["end"] = norm[-1][1]
        c_copy["keep_segments"] = [[seg_s, seg_e] for seg_s, seg_e in norm]
        cleaned.append(c_copy)

    output_dir = os.path.join(settings.STORAGE_DIR, job_id)
    candidates_file = os.path.join(output_dir, "candidates.json")
    # Preserve clips already rendered individually unless user cleared rendered_clip_url by re-editing
    already_done_indices = {
        int(c.get("clip_index"))
        for c in cleaned
        if c.get("rendered_clip_url") and c.get("clip_index")
    }
    preserved_clips = [
        cl for cl in job.get("clips", [])
        if cl.get("clip_index") in already_done_indices
    ]
    job["_candidates"] = cleaned
    job["review_candidates"] = cleaned
    job["_review_confirmed"] = True
    job["clips"] = preserved_clips
    job["actual_count"] = len(preserved_clips)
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


def render_single_candidate(
    job_id: str,
    clip_index: int,
    candidate_override: Optional[Dict[str, Any]] = None,
) -> dict:
    """
    Immediately renders ONLY one clip from the awaiting_review candidate list
    (using cached source.mp4 & transcript.json) without starting the full batch.
    """
    job = get_job(job_id)
    if not job:
        raise ValueError(f"Job {job_id} not found")

    source_path = get_job_source_path(job_id)
    if not source_path:
        raise ValueError("Source video not found on disk.")

    output_dir = os.path.join(settings.STORAGE_DIR, job_id)
    transcript = job.get("_transcript")
    if not transcript:
        transcript_file = os.path.join(output_dir, "transcript.json")
        if os.path.exists(transcript_file):
            with open(transcript_file, "r", encoding="utf-8") as tf:
                transcript = json.load(tf)
                job["_transcript"] = transcript

    candidates = job.get("review_candidates") or job.get("_candidates") or []
    if not candidates:
        raise ValueError("No candidates available to render.")
    if clip_index < 1 or clip_index > len(candidates):
        raise ValueError(f"Candidate #{clip_index} out of range.")

    cand = dict(candidates[clip_index - 1])
    if candidate_override:
        cand.update({k: v for k, v in candidate_override.items() if v is not None})

    params = job.get("params", {})
    c_start = float(cand.get("start", 0.0))
    c_end = float(cand.get("end", c_start + 10.0))
    c_keep = normalize_keep_segments(cand.get("keep_segments"), c_start, c_end)
    c_keep_lists = [[s, e] for s, e in c_keep]
    c_start = c_keep[0][0]
    c_end = c_keep[-1][1]
    c_speed = float(cand.get("speed") or params.get("speed", 1.0))
    c_sub_style = cand.get("subtitle_style") or params.get("subtitle_style", "bold_karaoke_yellow")
    c_custom_style = cand.get("custom_subtitle_style")
    c_custom_captions = cand.get("custom_captions")
    c_filter = cand.get("color_filter") or params.get("color_filter", "none")
    c_music = cand.get("music_preset") if cand.get("music_preset") is not None else params.get("music_preset", "none")
    c_music_vol = float(cand.get("music_volume", params.get("music_volume", 0.15)))
    c_custom_music = cand.get("custom_music_path") or params.get("custom_music_path")
    c_hook = cand.get("hook_text", "")
    c_reframe_mode = cand.get("reframe_mode") or ("auto" if params.get("auto_reframe", True) else "center")
    c_crop_offset_x = cand.get("crop_offset_x")
    c_end_thumb = cand.get("end_card_thumbnail") if cand.get("end_card_thumbnail") is not None else params.get("end_card_thumbnail")
    c_end_dur = float(cand.get("end_card_duration", params.get("end_card_duration", 5.0)))
    job_quality = cand.get("video_quality") or params.get("video_quality", "1080p")

    if c_reframe_mode == "manual" and c_crop_offset_x is not None:
        reframe_data = get_manual_crop(source_path, offset_x=float(c_crop_offset_x))
    elif c_reframe_mode == "center":
        reframe_data = get_center_crop(source_path)
    else:
        reframe_data = compute_smart_reframe_path(source_path, c_start, c_end)

    clip_dir = os.path.join(output_dir, f"clip_{clip_index}")
    os.makedirs(clip_dir, exist_ok=True)
    output_mp4 = os.path.join(output_dir, f"clip_{clip_index}.mp4")
    ass_path = os.path.join(clip_dir, f"subtitles_{c_sub_style}_{int(c_speed * 100)}.ass")

    generate_ass_subtitles(
        (transcript or {}).get("segments", []),
        c_start,
        c_end,
        ass_path,
        style_key=c_sub_style,
        hook_text=c_hook,
        video_speed=c_speed,
        keep_segments=c_keep_lists,
        custom_style=c_custom_style,
        custom_captions=c_custom_captions,
    )

    render_clip(
        source_path,
        c_start,
        c_end,
        reframe_data,
        c_filter,
        ass_path,
        output_mp4,
        music_preset=c_music,
        music_volume=c_music_vol,
        custom_music_path=c_custom_music,
        speed=c_speed,
        video_quality=job_quality,
        keep_segments=c_keep_lists,
        end_card_thumbnail=c_end_thumb or None,
        end_card_duration=c_end_dur,
    )

    raw_dur = sum(e - s for s, e in c_keep)
    now_ms = int(time.time() * 1000)
    clip_meta = {
        "clip_id": f"{job_id}_{clip_index}",
        "clip_index": clip_index,
        "title": cand.get("title", f"Viral Clip #{clip_index}"),
        "alt_titles": cand.get("alt_titles", []),
        "description": cand.get("description", ""),
        "hashtags": cand.get("hashtags", []),
        "hook_text": c_hook,
        "score": cand.get("score", 8),
        "reason": cand.get("reason", ""),
        "duration": round(raw_dur / c_speed, 1),
        "start": c_start,
        "end": c_end,
        "keep_segments": c_keep_lists,
        "speed": c_speed,
        "video_quality": job_quality,
        "is_master_reel": cand.get("is_master_reel", False),
        "subtitle_style": c_sub_style,
        "custom_subtitle_style": c_custom_style,
        "custom_captions": c_custom_captions,
        "color_filter": c_filter,
        "music_preset": c_music,
        "music_volume": c_music_vol,
        "reframe_mode": c_reframe_mode,
        "crop_offset_x": c_crop_offset_x,
        "end_card_thumbnail": c_end_thumb or None,
        "end_card_duration": c_end_dur,
        "has_original_backup": False,
        "download_url": f"/api/clips/{job_id}/clip_{clip_index}.mp4",
        "filepath": output_mp4,
        "updated_at": now_ms,
        "_reframe_data": reframe_data,
    }

    # Update candidate state in review_candidates
    cand["start"] = c_start
    cand["end"] = c_end
    cand["keep_segments"] = c_keep_lists
    cand["duration"] = clip_meta["duration"]
    cand["rendered_clip_url"] = clip_meta["download_url"]
    cand["rendered_updated_at"] = now_ms
    candidates[clip_index - 1] = cand
    job["review_candidates"] = candidates

    # Upsert into job["clips"]
    clips = list(job.get("clips", []))
    replaced = False
    for i, existing in enumerate(clips):
        if existing.get("clip_index") == clip_index:
            clips[i] = clip_meta
            replaced = True
            break
    if not replaced:
        clips.append(clip_meta)
    job["clips"] = clips
    job["actual_count"] = len(clips)

    _save_job_to_disk(job)
    return clip_meta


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

    if not items:
        raise ValueError("No clips available for editing.")
    idx = max(1, min(len(items), int(clip_index)))
    item = items[idx - 1]

    c_start = float(item.get("start", 0.0))
    c_end = float(item.get("end", max(c_start + 5.0, 15.0)))
    keep_segments = item.get("keep_segments") or [[c_start, c_end]]

    buf_start = max(0.0, c_start - 20.0)
    buf_end = min(source_duration, c_end + 20.0) if source_duration > 0 else (c_end + 20.0)

    if item.get("custom_captions"):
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
        item_edit_plan = build_edit_plan(
            transcript_segments=(transcript or {}).get("segments", []),
            clip_start=c_start,
            clip_end=c_end,
            silences=wf_data.get("silences", []),
            subtitle_style=item.get("subtitle_style", params.get("subtitle_style", "hormozi_pop")),
            music_preset=item.get("music_preset", params.get("music_preset", "none")),
            music_volume=float(item.get("music_volume", params.get("music_volume", 0.15))),
            zoom_intensity=params.get("zoom_intensity", "subtle"),
            sfx_intensity=params.get("sfx_intensity", "light"),
            broll_intensity=params.get("broll_intensity", "off"),
            auto_clean_audio=bool(params.get("auto_clean_audio", True)),
            edit_vibe=params.get("edit_vibe", "viral"),
            existing_keep_segments=keep_segments,
        )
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
    crop_offset_x: Optional[float] = None,
    video_quality: Optional[str] = None,
    end_card_thumbnail: Optional[str] = None,
    end_card_duration: Optional[float] = None,
    edit_plan: Optional[Dict[str, Any]] = None,
    reset_to_original: bool = False,
) -> dict:
    """
    Re-renders a single clip with new timeline cuts, captions, framing, subtitle/filter/music/speed settings.
    Preserves an _original_backup snapshot so edits can always be reverted cleanly.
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
    source_path = get_job_source_path(job_id)
    output_dir = os.path.join(settings.STORAGE_DIR, job_id)
    if not source_path:
        raise ValueError("Source video no longer cached. Cannot re-render.")

    source_duration = get_job_source_duration(job)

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

    # Save original backup snapshot once before any edit so user can always revert
    if "_original_backup" not in clip:
        orig_s = float(clip.get("start", 0.0))
        orig_e = float(clip.get("end", orig_s + 10.0))
        clip["_original_backup"] = {
            "start": orig_s,
            "end": orig_e,
            "keep_segments": clip.get("keep_segments") or [[orig_s, orig_e]],
            "hook_text": clip.get("hook_text", ""),
            "title": clip.get("title", ""),
            "subtitle_style": clip.get("subtitle_style", "bold_karaoke_yellow"),
            "color_filter": clip.get("color_filter", "none"),
            "music_preset": clip.get("music_preset", "none"),
            "music_volume": clip.get("music_volume", 0.15),
            "speed": clip.get("speed", 1.0),
            "video_quality": clip.get("video_quality") or job.get("params", {}).get("video_quality", "1080p"),
            "reframe_mode": clip.get("reframe_mode", "auto"),
            "crop_offset_x": clip.get("crop_offset_x"),
            "end_card_thumbnail": clip.get("end_card_thumbnail"),
            "end_card_duration": clip.get("end_card_duration", 5.0),
            "_reframe_data": clip.get("_reframe_data"),
        }

    clip_dir = os.path.join(output_dir, f"clip_{clip_index}")
    os.makedirs(clip_dir, exist_ok=True)

    if reset_to_original and "_original_backup" in clip:
        bk = clip["_original_backup"]
        new_start = float(bk["start"])
        new_end = float(bk["end"])
        norm_segments = normalize_keep_segments(bk.get("keep_segments"), new_start, new_end)
        new_keep_lists = [[s, e] for s, e in norm_segments]
        new_hook = bk.get("hook_text", "")
        new_title = bk.get("title", clip.get("title", ""))
        new_subtitle = bk.get("subtitle_style", "bold_karaoke_yellow")
        new_custom_style = None
        new_custom_captions = None
        new_filter = bk.get("color_filter", "none")
        new_music = bk.get("music_preset", "none")
        new_volume = float(bk.get("music_volume", 0.15))
        new_speed = float(bk.get("speed", 1.0))
        new_quality = bk.get("video_quality", "1080p")
        new_reframe_mode = bk.get("reframe_mode", "auto")
        new_crop_offset_x = bk.get("crop_offset_x")
        new_end_thumb = bk.get("end_card_thumbnail")
        new_end_dur = float(bk.get("end_card_duration", 5.0))
        reframe_data = bk.get("_reframe_data") or get_center_crop(source_path)
        has_backup = False
        clip.pop("_original_backup", None)
    else:
        cur_start = float(start if start is not None else clip.get("start", 0.0))
        cur_end = float(end if end is not None else clip.get("end", cur_start + 10.0))
        if source_duration > 0:
            cur_start = max(0.0, min(source_duration - 0.5, cur_start))
            cur_end = max(cur_start + 0.5, min(source_duration, cur_end))

        raw_keep = keep_segments if keep_segments is not None else (
            [[cur_start, cur_end]] if (start is not None or end is not None) else clip.get("keep_segments")
        )
        norm_segments = normalize_keep_segments(raw_keep, cur_start, cur_end)
        if source_duration > 0:
            norm_segments = [
                (max(0.0, s), min(source_duration, e))
                for s, e in norm_segments
                if min(source_duration, e) - max(0.0, s) >= 0.1
            ] or [(cur_start, cur_end)]

        new_keep_lists = [[s, e] for s, e in norm_segments]
        new_start = norm_segments[0][0]
        new_end = norm_segments[-1][1]

        new_subtitle = subtitle_style or clip.get("subtitle_style", "bold_karaoke_yellow")
        new_custom_style = custom_subtitle_style if custom_subtitle_style is not None else clip.get("custom_subtitle_style")
        new_custom_captions = custom_captions if custom_captions is not None else clip.get("custom_captions")
        new_hook = hook_text if hook_text is not None else clip.get("hook_text", "")
        new_title = title.strip() if title is not None and title.strip() else clip.get("title", f"Clip #{clip_index}")
        new_filter = color_filter or clip.get("color_filter", "none")
        new_music = music_preset if music_preset is not None else clip.get("music_preset", "none")
        new_volume = float(music_volume if music_volume is not None else clip.get("music_volume", 0.15))
        new_speed = float(speed) if speed is not None else float(clip.get("speed", 1.0))
        new_quality = video_quality or clip.get("video_quality") or job.get("params", {}).get("video_quality", "1080p")
        new_reframe_mode = reframe_mode or clip.get("reframe_mode", "auto")
        new_crop_offset_x = crop_offset_x if crop_offset_x is not None else clip.get("crop_offset_x")
        new_end_thumb = end_card_thumbnail if end_card_thumbnail is not None else clip.get("end_card_thumbnail")
        if new_end_thumb == "":
            new_end_thumb = None
        new_end_dur = float(end_card_duration if end_card_duration is not None else clip.get("end_card_duration", 5.0))

        timeline_changed = (
            abs(new_start - float(clip.get("start", new_start))) > 0.1
            or abs(new_end - float(clip.get("end", new_end))) > 0.1
        )
        if new_reframe_mode == "manual":
            reframe_data = get_manual_crop(source_path, offset_x=float(new_crop_offset_x if new_crop_offset_x is not None else 0.5))
        elif new_reframe_mode == "center":
            reframe_data = get_center_crop(source_path)
        elif reframe_mode == "auto" or timeline_changed or not clip.get("_reframe_data"):
            reframe_data = compute_smart_reframe_path(source_path, new_start, new_end)
        else:
            reframe_data = clip.get("_reframe_data")
        has_backup = True

    # Re-generate subtitle file (with keep_segments, custom captions/style & speed scaling)
    ass_path = os.path.join(clip_dir, f"subtitles_{new_subtitle}_{int(new_speed*100)}.ass")
    if transcript and "segments" in transcript or new_custom_captions:
        generate_ass_subtitles(
            (transcript or {}).get("segments", []),
            new_start,
            new_end,
            ass_path,
            style_key=new_subtitle,
            hook_text=new_hook,
            video_speed=new_speed,
            keep_segments=new_keep_lists,
            custom_style=new_custom_style,
            custom_captions=new_custom_captions,
        )
    else:
        ass_path = os.path.join(clip_dir, "subtitles.ass")

    # Re-render the clip
    active_edit_plan = edit_plan if edit_plan is not None else clip.get("edit_plan")
    output_mp4 = clip["filepath"]
    render_clip(
        source_path,
        new_start,
        new_end,
        reframe_data,
        new_filter,
        ass_path,
        output_mp4,
        music_preset=new_music,
        music_volume=new_volume,
        custom_music_path=custom_music_path,
        speed=new_speed,
        video_quality=new_quality,
        keep_segments=new_keep_lists,
        end_card_thumbnail=new_end_thumb,
        end_card_duration=new_end_dur,
        edit_plan=active_edit_plan,
    )

    total_raw_dur = sum(e - s for s, e in norm_segments)

    # Update stored metadata with fresh timestamp token to bust browser media cache
    clip["start"] = new_start
    clip["end"] = new_end
    clip["keep_segments"] = new_keep_lists
    clip["hook_text"] = new_hook
    clip["title"] = new_title
    clip["subtitle_style"] = new_subtitle
    clip["custom_subtitle_style"] = new_custom_style
    clip["custom_captions"] = new_custom_captions
    clip["color_filter"] = new_filter
    clip["music_preset"] = new_music
    clip["music_volume"] = new_volume
    clip["speed"] = new_speed
    clip["video_quality"] = new_quality
    clip["reframe_mode"] = new_reframe_mode
    clip["crop_offset_x"] = new_crop_offset_x
    clip["end_card_thumbnail"] = new_end_thumb
    clip["end_card_duration"] = new_end_dur
    clip["has_original_backup"] = has_backup
    clip["_reframe_data"] = reframe_data
    clip["duration"] = round(total_raw_dur / new_speed, 1)
    clip["updated_at"] = int(time.time() * 1000)

    if job.get("status") == "done":
        try:
            _create_zip_archive(job_id, output_dir, job["clips"], job.get("params", {}))
        except Exception as ze:
            logger.warning(f"Failed to refresh zip archive after re-render: {ze}")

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
    end_card_thumbnail: Optional[str] = None,
    end_card_duration: Optional[float] = None,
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
                end_card_thumbnail=end_card_thumbnail,
                end_card_duration=end_card_duration,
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
