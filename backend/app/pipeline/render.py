import os
import uuid
import shutil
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
    output_mp4_path: str,
    music_preset: str = "none",
    music_volume: float = 0.15,
    custom_music_path: str = None,
    speed: float = 1.0,
    video_quality: str = "1080p",
) -> str:
    """
    Renders clip using ffmpeg:
    1. Cuts source video between start_time and end_time.
    2. Crops to 9:16 vertical ratio using crop parameters.
    3. Scales to target vertical resolution (4K: 2160x3840, 1080p: 1080x1920, 720p: 720x1280).
    4. Applies color filter preset.
    5. Burns in ASS captions (pre-timed to match speed).
    6. Applies video & audio speed filter (setpts & atempo) if speed != 1.0.
    7. Optionally mixes background music matched to new duration.
    8. Outputs high-quality MP4 atomically to avoid locked-file corruption.
    """
    raw_duration = round(end_time - start_time, 2)
    speed_val = max(0.25, min(4.0, float(speed or 1.0)))
    effective_duration = round(raw_duration / speed_val, 2)
    
    os.makedirs(os.path.dirname(output_mp4_path), exist_ok=True)
    temp_render_path = output_mp4_path + f".tmp_{uuid.uuid4().hex[:6]}.mp4"

    # Crop details
    crop_w = reframe_info.get("crop_w", 1080)
    crop_h = reframe_info.get("crop_h", 1920)
    crop_x = reframe_info.get("crop_x", 0)
    crop_y = reframe_info.get("crop_y", 0)

    # Resolution target
    q_clean = str(video_quality or "1080p").lower().strip()
    if q_clean in ("4k", "2160p", "uhd"):
        scale_w, scale_h = 2160, 3840
        encoder_preset = "medium"
        crf = "18"
        audio_bitrate = "192k"
        sharpen_filter = "unsharp=5:5:0.45:5:5:0.0"
    elif q_clean in ("720p", "hd"):
        scale_w, scale_h = 720, 1280
        encoder_preset = "ultrafast"
        crf = "23"
        audio_bitrate = "128k"
        sharpen_filter = None
    else:
        scale_w, scale_h = 1080, 1920
        encoder_preset = "fast"
        crf = "20"
        audio_bitrate = "160k"
        sharpen_filter = "unsharp=5:5:0.3:5:5:0.0"

    filter_chains = [
        f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y}",
        f"scale={scale_w}:{scale_h}:flags=lanczos",
    ]
    if sharpen_filter:
        filter_chains.append(sharpen_filter)

    # Color filter chain (if set)
    color_expr = get_filter_ffmpeg_expr(color_filter_key)
    if color_expr:
        filter_chains.append(color_expr)

    # Escape subtitle path for ffmpeg Windows/Unix path compatibility
    if ass_subtitle_path and os.path.exists(ass_subtitle_path):
        escaped_ass_path = ass_subtitle_path.replace("\\", "/").replace(":", "\\:")
        filter_chains.append(f"subtitles='{escaped_ass_path}'")
    else:
        logger.warning(f"Subtitle file not found at {ass_subtitle_path}, rendering without burned subtitles.")

    # Video speed filter (setpts)
    if abs(speed_val - 1.0) > 0.01:
        filter_chains.append(f"setpts={round(1.0 / speed_val, 6)}*PTS")

    vf_arg = ",".join(filter_chains)

    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start_time),
        "-t", str(raw_duration),
        "-i", source_video_path,
        "-vf", vf_arg,
    ]

    # Audio speed filter (atempo)
    if abs(speed_val - 1.0) > 0.01:
        # Chained atempo filter in case speed is outside 0.5 - 2.0 range
        if speed_val > 2.0:
            af_expr = f"atempo=2.0,atempo={round(speed_val / 2.0, 4)}"
        elif speed_val < 0.5:
            af_expr = f"atempo=0.5,atempo={round(speed_val / 0.5, 4)}"
        else:
            af_expr = f"atempo={speed_val}"
        cmd.extend(["-af", af_expr])

    cmd.extend([
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        "-preset", encoder_preset,
        "-crf", crf,
        "-c:a", "aac",
        "-b:a", audio_bitrate,
        temp_render_path
    ])

    logger.info(
        f"Running ffmpeg render command (speed={speed_val}x, quality={scale_w}x{scale_h}, "
        f"preset={encoder_preset}, crf={crf}) for {temp_render_path}"
    )
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    if result.returncode != 0:
        logger.error(f"FFmpeg render error:\n{result.stderr}")
        if os.path.exists(temp_render_path):
            try:
                os.remove(temp_render_path)
            except Exception:
                pass
        raise RuntimeError(f"FFmpeg rendering failed: {result.stderr[:200]}")

    current_working_file = temp_render_path

    # Optional: mix in background music
    if (music_preset and music_preset != "none") or custom_music_path:
        try:
            from app.pipeline.music import generate_music_track, mix_music_into_video
            music_track_path = output_mp4_path.replace(".mp4", f"_music_{uuid.uuid4().hex[:4]}.aac")
            track = generate_music_track(
                preset_id=music_preset,
                duration=effective_duration,
                output_path=music_track_path,
                volume=music_volume,
                custom_music_path=custom_music_path,
            )
            if track:
                mixed_output = output_mp4_path + f".mixed_{uuid.uuid4().hex[:6]}.mp4"
                mix_music_into_video(current_working_file, track, mixed_output, music_volume=1.0)
                # Swap working file
                if os.path.exists(current_working_file):
                    try:
                        os.remove(current_working_file)
                    except Exception:
                        pass
                current_working_file = mixed_output
                # Clean up temp music track
                try:
                    os.remove(music_track_path)
                except Exception:
                    pass
        except Exception as music_err:
            logger.warning(f"Music mixing skipped due to error: {music_err}")

    # Atomic / safe move to destination output_mp4_path
    try:
        if os.path.exists(output_mp4_path):
            try:
                os.remove(output_mp4_path)
            except Exception:
                pass
        os.replace(current_working_file, output_mp4_path)
    except Exception:
        shutil.copy2(current_working_file, output_mp4_path)
        try:
            os.remove(current_working_file)
        except Exception:
            pass

    return output_mp4_path
