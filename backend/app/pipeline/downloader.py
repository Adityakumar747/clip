import os
import logging
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError, ExtractorError
from app.config import settings

logger = logging.getLogger(__name__)

def _find_cookie_file() -> str | None:
    """Finds cookies.txt if provided in config or present in standard project directories."""
    candidates = [
        settings.COOKIES_FILE,
        os.path.join(os.getcwd(), "cookies.txt"),
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "cookies.txt")),
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "cookies.txt")),
        os.path.join(settings.STORAGE_DIR, "cookies.txt"),
    ]
    for path in candidates:
        if path and os.path.isfile(path) and os.path.getsize(path) > 0:
            logger.info(f"Using cookies file from: {path}")
            return path
    return None

def download_video(url: str, output_dir: str, job_id: str, cancel_check: callable = None, quality: str = "1080p") -> dict:
    """
    Downloads source video using yt-dlp to output_dir/source.mp4 or copies local video.
    Supports cookie files, custom resolution/quality selection (4K, 1080p, 720p, best),
    multiple extractor clients, and live cancellation hooks.
    Returns metadata dict (title, duration, path).
    """
    if cancel_check and cancel_check():
        raise RuntimeError("Download aborted: Job was cancelled by user.")

    os.makedirs(output_dir, exist_ok=True)
    output_template = os.path.join(output_dir, "source.%(ext)s")

    # If url is already a local video file on disk
    if os.path.isfile(url):
        logger.info(f"Using local video file directly: {url}")
        dest_mp4 = os.path.join(output_dir, "source.mp4")
        if not os.path.exists(dest_mp4) or os.path.abspath(url) != os.path.abspath(dest_mp4):
            import shutil
            shutil.copyfile(url, dest_mp4)
        
        # Determine duration
        duration = 0
        try:
            import cv2
            cap = cv2.VideoCapture(dest_mp4)
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
            cap.release()
            duration = int(frame_count / fps) if fps > 0 else 0
        except Exception:
            duration = 0

        return {
            "title": os.path.splitext(os.path.basename(url))[0],
            "duration": duration,
            "filepath": dest_mp4,
            "id": job_id
        }

    # Format selector based on user chosen quality
    q_clean = (quality or "1080p").lower().strip()
    if q_clean in ("4k", "2160p", "uhd"):
        format_selector = 'bestvideo[height<=2160][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=2160]+bestaudio/best[height<=2160]/best'
    elif q_clean in ("720p", "hd"):
        format_selector = 'bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=720]+bestaudio/best[height<=720]/best'
    elif q_clean in ("best", "max", "source"):
        format_selector = 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best'
    else:  # Default 1080p (Full HD)
        format_selector = 'bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=1080]+bestaudio/best[height<=1080]/best'

    ydl_opts = {
        'format': format_selector,
        'outtmpl': output_template,
        'quiet': True,
        'no_warnings': True,
        'overwrites': True,
        'extractor_args': {
            'youtube': {
                'player_client': ['android', 'web'],
            }
        },
    }

    # Add cancellation hook during download stream
    if cancel_check:
        def _progress_hook(d):
            if cancel_check():
                raise RuntimeError("Download aborted: Job was cancelled by user.")
        ydl_opts['progress_hooks'] = [_progress_hook]

    # Auto-attach cookies file if found
    cookie_path = _find_cookie_file()
    if cookie_path:
        ydl_opts['cookiefile'] = cookie_path
    elif settings.COOKIES_BROWSER:
        ydl_opts['cookiesfrombrowser'] = (settings.COOKIES_BROWSER,)

    logger.info(f"Downloading video from URL: {url} (cookies: {'enabled' if cookie_path or settings.COOKIES_BROWSER else 'none'})")

    try:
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
    except (DownloadError, ExtractorError, Exception) as e:
        err_msg = str(e)
        if "Sign in to confirm your age" in err_msg or "inappropriate for some users" in err_msg or "confirm your age" in err_msg.lower():
            logger.error(f"YouTube age gate encountered for URL {url}")
            raise RuntimeError(
                "YouTube Age-Restriction Detected: This video requires YouTube login authentication.\n"
                "To process age-restricted videos:\n"
                "1. Export your YouTube cookies as 'cookies.txt' using a browser extension (like 'Get cookies.txt LOCALLY' or 'Cookie-Editor').\n"
                "2. Save 'cookies.txt' in the project 'backend/' folder.\n"
                "3. Click 'Resume from Checkpoint' to continue automatically without losing progress!\n"
                "(Or use any public non-age-restricted YouTube URL)."
            ) from e
        raise

