import os
import math

def format_ass_time(seconds: float) -> str:
    """Converts seconds into ASS timestamp format h:mm:ss.cs"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

STYLE_PRESETS = {
    "bold_karaoke_yellow": {
        "font": "Arial",
        "fontsize": 72,
        "primary_color": "&H0000FFFF",    # Highlighted word: Yellow (BGR &H0000FFFF)
        "secondary_color": "&H00FFFFFF",  # Base word: White (BGR &H00FFFFFF)
        "outline_color": "&H00000000",
        "back_color": "&H80000000",
        "bold": 1,
        "alignment": 2,                   # Bottom center
        "margin_v": 180,
        "border_style": 1,
        "outline": 4,
        "shadow": 2,
    },
    "minimal_white": {
        "font": "Helvetica",
        "fontsize": 58,
        "primary_color": "&H00FFFFFF",
        "secondary_color": "&H00CCCCCC",
        "outline_color": "&H00000000",
        "back_color": "&H80000000",
        "bold": 0,
        "alignment": 2,                   # Bottom center
        "margin_v": 160,
        "border_style": 1,
        "outline": 3,
        "shadow": 0,
    },
    "boxed_highlight": {
        "font": "Arial",
        "fontsize": 68,
        "primary_color": "&H00FFFF00",    # Highlighted word: Cyan (BGR &H00FFFF00)
        "secondary_color": "&H00FFFFFF",  # Base word: White
        "outline_color": "&H00000000",
        "back_color": "&HCC000000",       # Dark box background
        "bold": 1,
        "alignment": 5,                   # Center screen
        "margin_v": 0,
        "border_style": 3,                # Opaque box
        "outline": 12,
        "shadow": 0,
    },
    "big_center_word": {
        "font": "Arial",
        "fontsize": 110,
        "primary_color": "&H0000FFFF",    # Yellow
        "secondary_color": "&H00FFFFFF",  # White
        "outline_color": "&H00000000",
        "back_color": "&H00000000",
        "bold": 1,
        "alignment": 5,                   # Center screen
        "margin_v": 0,
        "border_style": 1,
        "outline": 6,
        "shadow": 4,
    }
}

def generate_ass_subtitles(
    segments: list,
    clip_start: float,
    clip_end: float,
    output_path: str,
    style_key: str = "bold_karaoke_yellow",
    hook_text: str = "",
    video_speed: float = 1.0
) -> str:
    """
    Generates an Advanced SubStation Alpha (.ass) subtitle file.
    Includes word-by-word karaoke style highlighting and opening hook text overlay.
    Supports video_speed scaling (e.g. 1.25x, 1.5x, 2.0x) so subtitles stay synchronized.
    """
    speed = max(0.25, min(4.0, float(video_speed or 1.0)))
    preset = STYLE_PRESETS.get(style_key, STYLE_PRESETS["bold_karaoke_yellow"])
    border_style = preset.get("border_style", 1)
    outline = preset.get("outline", 4)
    shadow = preset.get("shadow", 0)

    ass_header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{preset['font']},{preset['fontsize']},{preset['primary_color']},{preset['secondary_color']},{preset['outline_color']},{preset['back_color']},{preset['bold']},0,0,0,100,100,0,0,{border_style},{outline},{shadow},{preset['alignment']},50,50,{preset['margin_v']},1
Style: HookStyle,Arial,72,&H0000FFFF,&H00FFFFFF,&H00000000,&HCC000000,1,0,0,0,100,100,0,0,3,14,0,8,60,60,260,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events = []

    # Optional opening Hook overlay for first 2.5 seconds (scaled by speed)
    if hook_text:
        hook_raw_dur = min(2.5, clip_end - clip_start)
        hook_scaled_end = hook_raw_dur / speed
        t_start = format_ass_time(0.0)
        t_end = format_ass_time(hook_scaled_end)
        events.append(f"Dialogue: 1,{t_start},{t_end},HookStyle,,0,0,0,,🔥 {hook_text.upper()}")

    # Extract word timestamps within clip range
    for seg in segments:
        words = seg.get("words", [])
        if not words:
            # Fallback line segment
            seg_s = (seg["start"] - clip_start) / speed
            seg_e = (seg["end"] - clip_start) / speed
            clip_dur_scaled = (clip_end - clip_start) / speed
            if seg_e > 0 and seg_s < clip_dur_scaled:
                t_s = format_ass_time(max(0.0, seg_s))
                t_e = format_ass_time(min(clip_dur_scaled, seg_e))
                events.append(f"Dialogue: 0,{t_s},{t_e},Default,,0,0,0,,{seg['text']}")
        else:
            # Word level karaoke breakdown
            clip_words = [w for w in words if w["end"] >= clip_start and w["start"] <= clip_end]
            if not clip_words:
                continue

            # Group into chunks of 3-4 words for vertical screen readability
            chunk_size = 4 if style_key != "big_center_word" else 1
            for i in range(0, len(clip_words), chunk_size):
                chunk = clip_words[i:i + chunk_size]
                c_start = (chunk[0]["start"] - clip_start) / speed
                c_end = (chunk[-1]["end"] - clip_start) / speed
                
                if c_start < 0: c_start = 0.0
                if c_end <= c_start: c_end = c_start + (0.5 / speed)

                t_s = format_ass_time(c_start)
                t_e = format_ass_time(c_end)

                # Format karaoke highlight text using ASS \k tags (duration in centiseconds, scaled)
                k_text = ""
                for w in chunk:
                    dur_seconds = (w["end"] - w["start"]) / speed
                    dur_cs = int(round(dur_seconds * 100))
                    if dur_cs <= 0: dur_cs = 10
                    k_text += f"{{\\k{dur_cs}}}{w['word']} "

                events.append(f"Dialogue: 0,{t_s},{t_e},Default,,0,0,0,,{k_text.strip()}")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(ass_header + "\n".join(events))

    return output_path

