import os
import errno
import glob
import logging
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError, ExtractorError
from app.config import settings

logger = logging.getLogger(__name__)

def _quality_label_for_height(height: int) -> str:
    if height >= 2160:
        return "4k"
    if height >= 1080:
        return "1080p"
    if height >= 720:
        return "720p"
    return f"{height}p" if height > 0 else "unknown"


def inspect_source_quality(url: str) -> dict:
    """
    Checks the best available source resolution without downloading the full video.
    Local files are probed with OpenCV; URLs are inspected through yt-dlp metadata.
    """
    if os.path.isfile(url):
        width = 0
        height = 0
        duration = 0
        try:
            import cv2
            cap = cv2.VideoCapture(url)
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
            cap.release()
            duration = int(frame_count / fps) if fps > 0 else 0
        except Exception:
            pass
        return {
            "source_type": "local",
            "title": os.path.splitext(os.path.basename(url))[0],
            "width": width,
            "height": height,
            "duration": duration,
            "best_quality": _quality_label_for_height(height),
            "is_true_4k": height >= 2160,
        }

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extractor_args": {
            "youtube": {
                "player_client": ["android", "web"],
            }
        },
    }

    cookie_path = _find_cookie_file()
    if cookie_path:
        ydl_opts["cookiefile"] = cookie_path
    elif settings.COOKIES_BROWSER:
        ydl_opts["cookiesfrombrowser"] = (settings.COOKIES_BROWSER,)

    with YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    formats = info.get("formats") or []
    video_formats = [
        f for f in formats
        if f.get("height") and f.get("vcodec") and f.get("vcodec") != "none"
    ]
    best = max(video_formats, key=lambda f: int(f.get("height") or 0), default={})
    height = int(best.get("height") or info.get("height") or 0)
    width = int(best.get("width") or info.get("width") or 0)

    return {
        "source_type": "url",
        "title": info.get("title", "Video"),
        "width": width,
        "height": height,
        "duration": info.get("duration", 0),
        "best_quality": _quality_label_for_height(height),
        "is_true_4k": height >= 2160,
    }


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


def _looks_like_complete_media_file(path: str) -> bool:
    """Returns True only for obvious valid video containers, so stale/partial files are not reused."""
    if not path or not os.path.isfile(path):
        return False
    try:
        size = os.path.getsize(path)
    except OSError:
        return False
    if size <= 1024:
        return False

    try:
        with open(path, "rb") as f:
            header = f.read(16)
    except OSError:
        return False

    return header.startswith(b"\x1A\x45\xDF\xA3") or b"ftyp" in header or header.startswith(b"RIFF")


def cleanup_stale_source_downloads(output_dir: str):
    """Deletes stale yt-dlp partials and obviously truncated source files before a retry or resume."""
    stale_patterns = [
        os.path.join(output_dir, "source.*.part"),
        os.path.join(output_dir, "source.*.mp4.part"),
        os.path.join(output_dir, "source.*.webm.part"),
        os.path.join(output_dir, "source.*.mkv.part"),
        os.path.join(output_dir, "source.*.f248.webm.part"),
    ]
    for pattern in stale_patterns:
        for stale_path in glob.glob(pattern):
            try:
                if os.path.isfile(stale_path):
                    logger.info(f"Removing stale partial download: {stale_path}")
                    os.remove(stale_path)
            except OSError as e:
                logger.warning(f"Could not remove stale partial download {stale_path}: {e}")

    source_mp4 = os.path.join(output_dir, "source.mp4")
    if os.path.exists(source_mp4) and not _looks_like_complete_media_file(source_mp4):
        try:
            logger.warning(f"Removing invalid cached source video: {source_mp4}")
            os.remove(source_mp4)
        except OSError as e:
            logger.warning(f"Could not remove invalid cached source video {source_mp4}: {e}")


def _remove_partial_source_downloads(output_dir: str):
    """Backward-compatible alias for stale source cleanup."""
    cleanup_stale_source_downloads(output_dir)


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
        'continuedl': False,
        'retries': 5,
        'fragment_retries': 5,
        'socket_timeout': 30,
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
        _remove_partial_source_downloads(output_dir)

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
        if isinstance(e, OSError) and e.errno == errno.EINVAL:
            raise RuntimeError(
                "Unable to download video: Windows rejected the interrupted partial download state. "
                "Please resume the job; the app will restart the source download without losing later checkpoints."
            ) from e
        raise
