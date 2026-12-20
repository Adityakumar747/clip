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
    "studio_lofi": {"name":"Studio Lo-fi","emoji":"♫","description":"Recorded lo-fi instrumental by omfgdude (CC0).","source_type":"file","path":"assets/music/lofihiphop.ogg"},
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
    if preset_id=="studio_lofi" and not custom_music_path:
        from app.pipeline.beats import BED
        custom_music_path = str(BED)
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


def mix_audio_layers(
    video_path: str,
    output_path: str,
    music_track_path: Optional[str] = None,
    music_volume: float = 1.0,
    effects: Optional[list] = None,
    speed: float = 1.0,
    voice_path: Optional[str] = None,
) -> str:
    """Mix all enabled stems once. The video stream is the duration authority."""
    from app.pipeline.render import probe_media_info
    info = probe_media_info(video_path)
    duration = info.get("video_duration") or info["duration"]
    if duration <= 0:
        raise ValueError("Cannot determine the duration for the audio mix.")
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", video_path]
    tracks = []
    def add_track(path):
        if not path or not os.path.isfile(path):
            raise ValueError("A selected audio asset is missing. Replace it or disable its layer.")
        tracks.append(path)
        cmd.extend(["-i", str(path)])
        return f"[{len(tracks)}:a:0]"

    # apad keeps a short voiceover or mic stream from cutting off the picture.
    if voice_path or info["has_audio"]:
        base = (add_track(voice_path) if voice_path else "[0:a:0]") + "aresample=48000,apad"
    else:
        base = "anullsrc=r=48000:cl=stereo"
    fmt = "aformat=sample_fmts=fltp:channel_layouts=stereo"
    graph = [f"{base},atrim=duration={duration:.6f},asetpts=PTS-STARTPTS,{fmt}[base]"]
    labels = ["[base]"]
    if music_track_path:
        stem = add_track(music_track_path)
        graph.append(f"{stem}volume={float(music_volume)},aresample=48000,{fmt}[bed]")
        labels.append("[bed]")
    if effects:
        from app.pipeline.sfx_library import ensure_sfx_assets
        library = ensure_sfx_assets()
        if len(effects) > 64:
            raise ValueError("Choose up to 64 sound effects per clip.")
        for i, ev in enumerate(effects):
            at = max(0, round(float(ev.get("at", 0)) / speed * 1000))
            if at >= duration * 1000:
                raise ValueError("Move the sound effect inside the edited video.")
            kind = str(ev.get("type") or "whoosh").lower()
            stem = add_track(library.get(kind))
            vol = max(0., min(1., float(ev.get("volume", .32))))
            graph.append(f"{stem}volume={vol},aresample=48000,{fmt},adelay={at}:all=1[s{i}]")
            labels.append(f"[s{i}]")
    graph.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:"
                 "normalize=0,alimiter=limit=0.94:latency=1[out]")
    cmd += ["-filter_complex", ";".join(graph), "-map", "0:v:0", "-map", "[out]",
            "-c:v", "copy", "-movflags", "+faststart", "-c:a", "aac", "-b:a", "192k",
            str(output_path)]
    result = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    if result.returncode:
        logger.error("Audio mix failed: %s", result.stderr[-600:])
        raise RuntimeError("Audio mix failed. Check the music, voice and sound effects.")
    return output_path


def mix_music_into_video(video_path: str, music_track_path: str, output_path: str,
                         music_volume: float = 0.15) -> str:
    return mix_audio_layers(video_path, output_path, music_track_path, music_volume)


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

