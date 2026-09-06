"""
music.py - Background music mixer for AI Clipping Agent.

Provides a registry of royalty-free preset audio tracks (stored as files or synthesized
via FFmpeg), plus a function to mix background audio into a rendered clip with
automatic speech ducking.
"""

import os
import subprocess
import logging
from typing import Optional
from app.config import settings

logger = logging.getLogger(__name__)

# ---- Music Preset Registry -----------------------------------------------
# Each preset defines display metadata and an audio source.
# Source type can be:
#   "file"     – path relative to this module's directory
#   "ffmpeg"   – inline FFmpeg -f lavfi `aevalsrc` or `sine` expression

MUSIC_PRESETS = {
    "none": {
        "name": "No Music",
        "emoji": "🔇",
        "description": "Original audio only, no background music.",
        "source_type": "none",
    },
    "chill_lofi": {
        "name": "Chill Lo-Fi",
        "emoji": "🎵",
        "description": "Relaxed lo-fi beat — great for tutorials and calm storytelling.",
        "source_type": "ffmpeg",
        "ffmpeg_expr": "aevalsrc=sin(2*PI*220*t)+0.4*sin(2*PI*165*t)+0.3*sin(2*PI*330*t)+0.15*sin(2*PI*440*t):c=stereo:s=44100",
    },
    "cinematic_dramatic": {
        "name": "Cinematic Drama",
        "emoji": "🎬",
        "description": "Inspiring, dramatic ambient swell — perfect for emotional moments.",
        "source_type": "ffmpeg",
        "ffmpeg_expr": "aevalsrc=0.6*sin(2*PI*110*t)+0.4*sin(2*PI*138.6*t)+0.3*sin(2*PI*165*t)+0.2*sin(2*PI*220*t):c=stereo:s=44100",
    },
    "upbeat_synth": {
        "name": "Upbeat Synth",
        "emoji": "⚡",
        "description": "Energetic synthwave pulse — ideal for tech, reveals and hype moments.",
        "source_type": "ffmpeg",
        "ffmpeg_expr": "aevalsrc=sin(2*PI*440*t)*0.5+sin(2*PI*880*t)*0.3+sin(2*PI*660*t)*0.2:c=stereo:s=44100",
    },
    "ambient_acoustic": {
        "name": "Ambient Acoustic",
        "emoji": "🎸",
        "description": "Soft acoustic warmth — works for motivational and lifestyle content.",
        "source_type": "ffmpeg",
        "ffmpeg_expr": "aevalsrc=sin(2*PI*196*t)*0.5+sin(2*PI*246.9*t)*0.35+sin(2*PI*293.7*t)*0.25:c=stereo:s=44100",
    },
    "high_energy_phonk": {
        "name": "Phonk Beat",
        "emoji": "🔥",
        "description": "Dark phonk beat — matches viral challenge, gym and street content.",
        "source_type": "ffmpeg",
        "ffmpeg_expr": "aevalsrc=sin(2*PI*55*t)*0.7+sin(2*PI*110*t)*0.4+sin(2*PI*82.4*t)*0.3:c=stereo:s=44100",
    },
}


def get_preset_list() -> list:
    """Returns list of presets for API /api/music-presets."""
    return [
        {
            "id": k,
            "name": v["name"],
            "emoji": v["emoji"],
            "description": v["description"],
        }
        for k, v in MUSIC_PRESETS.items()
    ]


def generate_music_track(
    preset_id: str,
    duration: float,
    output_path: str,
    volume: float = 0.15,
    custom_music_path: Optional[str] = None,
) -> Optional[str]:
    """
    Generates or copies a music track for the given duration.

    Args:
        preset_id: Key into MUSIC_PRESETS (ignored if custom_music_path set).
        duration: Length in seconds.
        output_path: Where to write the output .aac audio track.
        volume: Mix volume fraction (0.0–1.0), default 0.15.
        custom_music_path: If provided, use this file instead of preset synthesis.

    Returns:
        Path to generated audio file, or None if preset is "none".
    """
    if custom_music_path and os.path.exists(custom_music_path):
        # Loop and trim custom music to clip duration
        cmd = [
            "ffmpeg", "-y",
            "-stream_loop", "-1",
            "-i", custom_music_path,
            "-t", str(duration),
            "-af", f"volume={volume},afade=t=in:st=0:d=0.5,afade=t=out:st={max(0, duration-1)}:d=0.8",
            "-c:a", "aac",
            "-b:a", "128k",
            output_path,
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if result.returncode != 0:
            logger.warning(f"Custom music trim failed: {result.stderr[:200]}")
            return None
        return output_path

    preset = MUSIC_PRESETS.get(preset_id)
    if not preset or preset["source_type"] == "none":
        return None

    if preset["source_type"] == "ffmpeg":
        expr = preset["ffmpeg_expr"]
        cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi",
            "-i", f"{expr}:d={duration}",
            "-af", f"volume={volume},afade=t=in:st=0:d=0.5,afade=t=out:st={max(0, duration-1)}:d=0.8",
            "-c:a", "aac",
            "-b:a", "128k",
            output_path,
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if result.returncode != 0:
            logger.warning(f"FFmpeg music synthesis failed: {result.stderr[:200]}")
            return None
        return output_path

    if preset["source_type"] == "file":
        src = os.path.join(os.path.dirname(__file__), preset["path"])
        if not os.path.exists(src):
            logger.warning(f"Music file not found: {src}")
            return None
        cmd = [
            "ffmpeg", "-y",
            "-stream_loop", "-1",
            "-i", src,
            "-t", str(duration),
            "-af", f"volume={volume},afade=t=in:st=0:d=0.5,afade=t=out:st={max(0, duration-1)}:d=0.8",
            "-c:a", "aac",
            "-b:a", "128k",
            output_path,
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if result.returncode != 0:
            logger.warning(f"Music file processing failed: {result.stderr[:200]}")
            return None
        return output_path

    return None


def mix_music_into_video(
    video_path: str,
    music_track_path: str,
    output_path: str,
    music_volume: float = 0.15,
) -> str:
    """
    Mixes a pre-generated music audio track into a video file.
    The original speech/video audio is preserved at 100% volume.
    Music is layered underneath using FFmpeg amix with automatic normalization.

    Args:
        video_path: Input MP4 with original audio.
        music_track_path: Pre-generated music track (AAC/MP3).
        output_path: Output MP4 path.
        music_volume: Volume of the music relative to speech.

    Returns:
        Path to output MP4.
    """
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-i", music_track_path,
        "-filter_complex",
        f"[0:a]volume=1.0[speech];[1:a]volume={music_volume}[music];[speech][music]amix=inputs=2:duration=first:dropout_transition=2[aout]",
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-movflags", "+faststart",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        output_path,
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        logger.error(f"FFmpeg music mix failed: {result.stderr[:300]}")
        raise RuntimeError(f"Music mixing failed: {result.stderr[:200]}")
    return output_path


def get_preset_path(preset_id: str, duration: float = 30.0) -> Optional[str]:
    """
    Returns or synthesizes an audio track file for the given preset.
    Maps frontend mood tags ('suspense', 'dark_mystery', etc.) to synthesized ambient tracks.
    """
    alias_map = {
        "suspense": "cinematic_dramatic",
        "dark_mystery": "high_energy_phonk",
        "upbeat": "upbeat_synth",
        "cinematic": "cinematic_dramatic",
        "lofi": "chill_lofi",
    }
    actual_id = alias_map.get(preset_id, preset_id)
    if actual_id == "none" or actual_id not in MUSIC_PRESETS:
        return None

    music_cache_dir = os.path.join(settings.STORAGE_DIR, "music_cache")
    os.makedirs(music_cache_dir, exist_ok=True)
    out_file = os.path.join(music_cache_dir, f"track_{actual_id}_{int(duration)}.aac")
    if os.path.exists(out_file):
        return out_file

    return generate_music_track(actual_id, duration=duration, output_path=out_file)

