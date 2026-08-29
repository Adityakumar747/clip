import os
import logging
from yt_dlp import YoutubeDL

logger = logging.getLogger(__name__)

def download_video(url: str, output_dir: str, job_id: str) -> dict:
    """
    Downloads source video using yt-dlp to output_dir/source.mp4.
    Returns metadata dict (title, duration, path).
    """
    os.makedirs(output_dir, exist_ok=True)
    output_template = os.path.join(output_dir, "source.%(ext)s")

    ydl_opts = {
        'format': 'bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720][ext=mp4]/best',
        'outtmpl': output_template,
        'quiet': True,
        'no_warnings': True,
        'overwrites': True,
    }

    logger.info(f"Downloading video from URL: {url}")
    with YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filename = ydl.prepare_filename(info)
        
        # Ensure mp4 extension / fallback check
        if not os.path.exists(filename):
            # check if converted or named slightly differently
            base = os.path.splitext(filename)[0]
            for ext in ['.mp4', '.mkv', '.webm']:
                if os.path.exists(base + ext):
                    filename = base + ext
                    break

        return {
            "title": info.get("title", "Video"),
            "duration": info.get("duration", 0),
            "filepath": filename,
            "id": info.get("id", job_id)
        }
