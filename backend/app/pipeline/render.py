import os
import subprocess
import logging
from app.pipeline.filters import get_filter_ffmpeg_expr

logger = logging.getLogger(__name__)

def render_clip(
    source_video_path: str,
    start_time: float,
    end_time: float,
    reframe_info: dict,
    color_filter_key: str,
    ass_subtitle_path: str,
    output_mp4_path: str
) -> str:
    """
    Renders clip using ffmpeg:
    1. Cuts source video between start_time and end_time.
    2. Crops to 9:16 vertical ratio using crop parameters.
    3. Applies color filter preset.
    4. Burns in ASS captions.
    5. Outputs high-quality 1080x1920 MP4.
    """
    duration = round(end_time - start_time, 2)
    os.makedirs(os.path.dirname(output_mp4_path), exist_ok=True)

    # Crop details
    crop_w = reframe_info.get("crop_w", 1080)
    crop_h = reframe_info.get("crop_h", 1920)
    crop_x = reframe_info.get("crop_x", 0)
    crop_y = reframe_info.get("crop_y", 0)

    filter_chains = [
        f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y}",
        "scale=1080:1920"
    ]

    # Color filter chain (if set)
    color_expr = get_filter_ffmpeg_expr(color_filter_key)
    if color_expr:
        filter_chains.append(color_expr)

    # Escape subtitle path for ffmpeg Windows/Unix path compatibility
    escaped_ass_path = ass_subtitle_path.replace("\\", "/").replace(":", "\\:")
    filter_chains.append(f"subtitles='{escaped_ass_path}'")

    vf_arg = ",".join(filter_chains)

    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start_time),
        "-t", str(duration),
        "-i", source_video_path,
        "-vf", vf_arg,
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "128k",
        output_mp4_path
    ]

    logger.info(f"Running ffmpeg command for {output_mp4_path}")
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    if result.returncode != 0:
        logger.error(f"FFmpeg render error:\n{result.stderr}")
        raise RuntimeError(f"FFmpeg rendering failed: {result.stderr[:200]}")

    return output_mp4_path
