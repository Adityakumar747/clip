import os
import uuid
import json
import zipfile
import logging
from typing import Dict, Any, List
from concurrent.futures import ThreadPoolExecutor

from app.pipeline.downloader import download_video
from app.pipeline.transcriber import transcribe_audio
from app.pipeline.selector import select_clips_with_ai
from app.pipeline.reframe import compute_smart_reframe_path
from app.pipeline.captions import generate_ass_subtitles
from app.pipeline.render import render_clip
from app.config import settings

logger = logging.getLogger(__name__)

# In-memory store for jobs
jobs_db: Dict[str, Dict[str, Any]] = {}
executor = ThreadPoolExecutor(max_workers=2)

def create_job(params: dict) -> str:
    job_id = str(uuid.uuid4())[:8]
    jobs_db[job_id] = {
        "job_id": job_id,
        "status": "pending",
        "progress": "Job queued",
        "requested_count": params.get("clip_count", 10),
        "actual_count": 0,
        "params": params,
        "clips": [],
        "error": None
    }
    executor.submit(process_job_pipeline, job_id)
    return job_id

def get_job(job_id: str) -> dict:
    return jobs_db.get(job_id)

def process_job_pipeline(job_id: str):
    job = jobs_db.get(job_id)
    if not job:
        return

    params = job["params"]
    output_dir = os.path.join(settings.STORAGE_DIR, job_id)
    ai_provider = params.get("ai_provider", settings.DEFAULT_AI_PROVIDER)

    try:
        # Step 1: Downloading
        job["status"] = "downloading"
        job["progress"] = "Downloading source video with yt-dlp..."
        dl_info = download_video(params["url"], output_dir, job_id)
        source_path = dl_info["filepath"]

        # Step 2: Transcribing
        job["status"] = "transcribing"
        job["progress"] = "Transcribing audio & generating word timestamps with Whisper..."
        transcript = transcribe_audio(source_path, language=params.get("language", "auto"))

        # Step 3: Segment Selection & Catchy Title Generation
        job["status"] = "selecting_clips"
        provider_name = "Google Gemini" if "gemini" in str(ai_provider).lower() else ("Groq AI" if "groq" in str(ai_provider).lower() else "Smart AI")
        job["progress"] = f"Evaluating virality & generating catchy titles with {provider_name}..."
        
        selected_candidates = select_clips_with_ai(
            transcript,
            provider=ai_provider,
            model_name=params.get("ai_model"),
            requested_count=params.get("clip_count", 10),
            min_len=params.get("min_len", 15),
            max_len=params.get("max_len", 60)
        )

        job["actual_count"] = len(selected_candidates)
        if len(selected_candidates) < params.get("clip_count", 10):
            job["notice"] = f"Requested up to {params.get('clip_count')} clips, but {len(selected_candidates)} strong moments cleared the virality threshold (score >= 6)."

        # Step 4: Reframing, Subtitling & Rendering Clips
        job["status"] = "rendering"
        finished_clips = []

        for idx, candidate in enumerate(selected_candidates):
            job["progress"] = f"Rendering clip {idx + 1} of {len(selected_candidates)}..."
            clip_id = f"{job_id}_{idx + 1}"
            clip_dir = os.path.join(output_dir, f"clip_{idx + 1}")
            os.makedirs(clip_dir, exist_ok=True)

            # Reframe tracking
            if params.get("auto_reframe", True):
                reframe_data = compute_smart_reframe_path(source_path, candidate["start"], candidate["end"])
            else:
                reframe_data = {"crop_x": 0, "crop_y": 0, "crop_w": 1080, "crop_h": 1920}

            # Subtitle generation
            ass_path = os.path.join(clip_dir, "subtitles.ass")
            generate_ass_subtitles(
                transcript["segments"],
                candidate["start"],
                candidate["end"],
                ass_path,
                style_key=params.get("subtitle_style", "bold_karaoke_yellow"),
                hook_text=candidate.get("hook_text", "")
            )

            # Render final MP4
            output_mp4 = os.path.join(output_dir, f"clip_{idx + 1}.mp4")
            render_clip(
                source_path,
                candidate["start"],
                candidate["end"],
                reframe_data,
                params.get("color_filter", "none"),
                ass_path,
                output_mp4
            )

            clip_meta = {
                "clip_id": clip_id,
                "title": candidate.get("title", f"Viral Clip #{idx + 1}"),
                "hook_text": candidate.get("hook_text", ""),
                "score": candidate.get("score", 8),
                "reason": candidate.get("reason", ""),
                "duration": round(candidate["end"] - candidate["start"], 1),
                "start": candidate["start"],
                "end": candidate["end"],
                "download_url": f"/api/clips/{job_id}/clip_{idx + 1}.mp4",
                "filepath": output_mp4
            }
            finished_clips.append(clip_meta)

        # Step 5: Create Download-All Zip Archive with Metadata Guide
        summary_txt_path = os.path.join(output_dir, "clips_summary.txt")
        with open(summary_txt_path, "w", encoding="utf-8") as sf:
            sf.write(f"=== AI Clipping Agent - Job {job_id} ===\n")
            sf.write(f"Source: {params.get('url')}\n")
            sf.write(f"Total Clips Generated: {len(finished_clips)}\n\n")
            for i, c in enumerate(finished_clips, 1):
                sf.write(f"Clip {i}: {c['title']}\n")
                sf.write(f"  File: clip_{i}.mp4\n")
                sf.write(f"  Hook: {c['hook_text']}\n")
                sf.write(f"  Virality Score: {c['score']}/10\n")
                sf.write(f"  Duration: {c['duration']}s ({c['start']}s -> {c['end']}s)\n")
                sf.write(f"  Reason: {c['reason']}\n\n")

        zip_path = os.path.join(output_dir, f"all_clips_{job_id}.zip")
        with zipfile.ZipFile(zip_path, 'w') as zipf:
            zipf.write(summary_txt_path, "clips_summary.txt")
            for clip in finished_clips:
                zipf.write(clip["filepath"], os.path.basename(clip["filepath"]))

        job["clips"] = finished_clips
        job["status"] = "done"
        job["progress"] = "All clips rendered successfully with catchy titles!"
        job["zip_download_url"] = f"/api/jobs/{job_id}/download-all"

    except Exception as e:
        logger.error(f"Error processing job {job_id}: {e}", exc_info=True)
        job["status"] = "error"
        job["error"] = str(e)
        job["progress"] = f"Failed: {str(e)}"
