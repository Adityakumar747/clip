import os
import uuid
import logging
import subprocess
from typing import Dict, Any, Optional
from app.config import settings
from app.pipeline.captions import generate_custom_ass_subtitles
from app.pipeline.sfx_library import get_sfx_path
from app.pipeline.music import get_preset_path

logger = logging.getLogger(__name__)


def render_story_short(
    source_video_path: str,
    speech_audio_path: str,
    word_timestamps: list,
    hook_text: str,
    output_filename: Optional[str] = None,
    sfx_type: str = "whoosh",          # "whoosh", "pop", "hit", "boom", "swoosh", "punch", "bell", "glitch", "riser", "suspense", "none"
    entry_effect: str = "fade",        # "fade", "flash", "glitch_flash", "none"
    fade_transition: bool = True,
    music_preset: str = "suspense",    # "suspense", "upbeat", "dark_mystery", "cinematic", "none"
    music_volume: float = 0.12,
    custom_subtitle_style: Optional[Dict[str, Any]] = None,
    color_filter: str = "none",
    end_card_thumbnail: Optional[str] = None,
    end_card_duration: float = 5.0,
) -> Dict[str, Any]:
    """
    Renders a complete, viral-ready 9:16 vertical Short/Reel:
    - 9:16 dynamic vertical crop (1080x1920)
    - Video duration matched to speech audio
    - Opening entry effect: Fade, Flash, Glitch Flash
    - Synthesized SFX at opening: Whoosh, Pop, Boom, Hit, Swoosh, Punch, Bell, Glitch, Riser, Suspense
    - Ducked background music + clear voiceover
    - Customized karaoke ASS subtitles
    """
    shorts_dir = os.path.join(settings.STORAGE_DIR, "rendered_shorts")
    os.makedirs(shorts_dir, exist_ok=True)

    unique_id = uuid.uuid4().hex[:8]
    if not output_filename:
        output_filename = f"short_{unique_id}.mp4"
    output_path = os.path.join(shorts_dir, output_filename)

    # 1. Get speech duration using ffprobe
    speech_duration = 30.0
    try:
        cmd = [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", speech_audio_path
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        speech_duration = float(res.stdout.strip())
    except Exception as e:
        logger.warning(f"Could not probe speech duration: {e}")

    total_duration = speech_duration + 0.5  # slight buffer at end

    # 2. Generate custom ASS subtitle file
    sub_style = custom_subtitle_style or {}
    ass_path = os.path.join(shorts_dir, f"subs_{unique_id}.ass")
    generate_custom_ass_subtitles(
        words=word_timestamps,
        output_path=ass_path,
        hook_text=hook_text,
        font_family=sub_style.get("font_family", "Arial Black"),
        font_size=sub_style.get("font_size", 74),
        primary_color=sub_style.get("primary_color", "#FFE600"),
        secondary_color=sub_style.get("secondary_color", "#FFFFFF"),
        outline_color=sub_style.get("outline_color", "#000000"),
        outline_width=sub_style.get("outline_width", 5),
        box_enabled=sub_style.get("box_enabled", False),
        box_color=sub_style.get("box_color", "#000000"),
        box_opacity=sub_style.get("box_opacity", 0.7),
        position=sub_style.get("position", "bottom"),
        chunk_size=sub_style.get("chunk_size", 3)
    )

    # 3. Prepare visual filter chain (9:16 vertical crop + entry effect + ASS subtitle)
    v_filters = []
    # Crop to 1080:1920
    v_filters.append("scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920")

    # Entry and exit transitions
    eff = (entry_effect or "fade").lower()
    out_start = max(1.0, total_duration - 0.45)
    if eff == "flash":
        # Viral intense white flash entry
        v_filters.append(f"fade=t=in:st=0:d=0.22:color=white,fade=t=out:st={out_start:.2f}:d=0.45:color=black")
    elif eff == "glitch_flash":
        # Quick double flash effect
        v_filters.append(f"fade=t=in:st=0:d=0.14:color=white,fade=t=out:st={out_start:.2f}:d=0.35:color=black")
    elif eff == "fade" or fade_transition:
        # Classic smooth black fade
        v_filters.append(f"fade=t=in:st=0:d=0.42:color=black,fade=t=out:st={out_start:.2f}:d=0.45:color=black")

    # Optional color filter
    if color_filter == "vibrant":
        v_filters.append("eq=saturation=1.28:contrast=1.12")
    elif color_filter == "warm":
        v_filters.append("colorbalance=rs=0.1:gs=0.02:bs=-0.1")
    elif color_filter == "moody":
        v_filters.append("eq=contrast=1.2:brightness=-0.03")

    # Escape subtitle path for ffmpeg
    escaped_ass = ass_path.replace("\\", "/").replace(":", "\\:")
    v_filters.append(f"subtitles='{escaped_ass}'")
    video_filter_str = ",".join(v_filters)

    # 4. Prepare Audio Inputs & Mixing
    # Inputs: [0] Video (stream_loop), [1] Speech Audio
    inputs = [
        "-stream_loop", "-1",  # Loop video if shorter than speech
        "-i", source_video_path,
        "-i", speech_audio_path
    ]

    audio_filter_parts = []
    # Speech audio is [1:a] with volume boost
    audio_filter_parts.append("[1:a]volume=1.2[speech]")

    next_input_idx = 2
    mix_sources = ["[speech]"]

    # Add SFX if enabled
    if sfx_type and sfx_type != "none":
        sfx_path = get_sfx_path(sfx_type)
        if os.path.exists(sfx_path):
            inputs.extend(["-i", sfx_path])
            audio_filter_parts.append(f"[{next_input_idx}:a]volume=0.9[sfx]")
            mix_sources.append("[sfx]")
            next_input_idx += 1

    # Add Background Music if enabled
    bg_music_path = get_preset_path(music_preset) if music_preset != "none" else None
    if bg_music_path and os.path.exists(bg_music_path):
        inputs.extend(["-stream_loop", "-1", "-i", bg_music_path])
        vol = max(0.02, min(0.35, float(music_volume or 0.12)))
        audio_filter_parts.append(f"[{next_input_idx}:a]volume={vol}[bgmusic]")
        mix_sources.append("[bgmusic]")
        next_input_idx += 1

    # Mix audio streams together
    mix_count = len(mix_sources)
    audio_filter_parts.append(f"{''.join(mix_sources)}amix=inputs={mix_count}:duration=first:dropout_transition=2[aout]")
    audio_filter_str = ";".join(audio_filter_parts)

    # 5. Build full FFmpeg command
    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", f"[0:v]{video_filter_str}[vout];{audio_filter_str}",
        "-map", "[vout]",
        "-map", "[aout]",
        "-t", str(total_duration),
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "21",
        "-c:a", "aac",
        "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        output_path
    ]

    logger.info(f"Rendering short to {output_path}...")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        logger.error(f"FFmpeg error: {proc.stderr}")
        raise RuntimeError(f"FFmpeg render failed: {proc.stderr[-350:]}")

    if end_card_thumbnail and os.path.exists(end_card_thumbnail):
        try:
            from app.pipeline.end_card import apply_end_card_promo
            apply_end_card_promo(
                output_path,
                end_card_thumbnail,
                promo_duration=float(end_card_duration or 5.0),
                canvas_w=1080,
                canvas_h=1920,
                encoder_preset="veryfast",
                crf="21",
            )
        except Exception as ec_err:
            logger.warning(f"Shorts end-card promo skipped due to error: {ec_err}")

    return {
        "video_path": os.path.abspath(output_path),
        "duration": total_duration,
        "ass_path": ass_path,
        "filename": output_filename
    }
