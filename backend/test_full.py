import os
import sys
import logging

logging.basicConfig(level=logging.INFO)

from dotenv import load_dotenv
load_dotenv()

from app.pipeline.downloader import download_video
from app.pipeline.transcriber import transcribe_audio
from app.pipeline.selector import select_clips_with_groq
from app.pipeline.reframe import compute_smart_reframe_path
from app.pipeline.captions import generate_ass_subtitles
from app.pipeline.render import render_clip
from app.config import settings

def run_test():
    test_url = "https://www.youtube.com/watch?v=UF8uR6Z6KLc" # Short video
    output_dir = os.path.join(settings.STORAGE_DIR, "test_job")
    os.makedirs(output_dir, exist_ok=True)

    print("1. Downloading video...")
    dl_info = download_video(test_url, output_dir, "test_job")
    source_path = dl_info["filepath"]
    print(f"Downloaded to: {source_path}")

    print("2. Transcribing audio...")
    transcript = transcribe_audio(source_path, language="en")
    print(f"Transcript segments: {len(transcript['segments'])}")

    print("3. Selecting clips with Groq AI...")
    selected_candidates = select_clips_with_groq(
        transcript,
        requested_count=1,
        min_len=10,
        max_len=30
    )
    print(f"Selected candidates: {selected_candidates}")

    if not selected_candidates:
        print("No candidates selected!")
        return

    candidate = selected_candidates[0]
    clip_dir = os.path.join(output_dir, "clip_1")
    os.makedirs(clip_dir, exist_ok=True)

    print("4. Computing reframe crop...")
    reframe_data = compute_smart_reframe_path(source_path, candidate["start"], candidate["end"])
    print(f"Reframe data: {reframe_data}")

    print("5. Generating ASS subtitles...")
    ass_path = os.path.join(clip_dir, "subtitles.ass")
    generate_ass_subtitles(
        transcript["segments"],
        candidate["start"],
        candidate["end"],
        ass_path,
        style_key="bold_karaoke_yellow",
        hook_text=candidate.get("hook_text", "")
    )
    print(f"Subtitles saved to: {ass_path}")

    print("6. Rendering MP4 clip with FFmpeg...")
    output_mp4 = os.path.join(output_dir, "test_clip_1.mp4")
    render_clip(
        source_path,
        candidate["start"],
        candidate["end"],
        reframe_data,
        "vibrant",
        ass_path,
        output_mp4
    )
    print(f"Rendered clip successfully: {output_mp4}")
    print(f"File size: {os.path.getsize(output_mp4)} bytes")

if __name__ == "__main__":
    run_test()
