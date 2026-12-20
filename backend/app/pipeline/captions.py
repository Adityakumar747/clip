import os
import math
from typing import List, Optional, Tuple, Dict, Any

def format_ass_time(seconds: float) -> str:
    """Converts seconds into ASS timestamp format h:mm:ss.cs"""
    seconds = max(0.0, float(seconds))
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
    },
    "neon_glow": {
        "font": "Montserrat ExtraBold",
        "fontsize": 76,
        "primary_color": "&H00FFFF00",    # Neon Cyan active word
        "secondary_color": "&H00FFFFFF",  # Crisp White base
        "outline_color": "&H00FFAA00",    # Subtle Cyan core border
        "back_color": "&H00000000",
        "bold": 1,
        "alignment": 2,                   # Bottom center
        "margin_v": 180,
        "border_style": 1,
        "outline": 3,
        "shadow": 0,
        "glow_enabled": True,
        "glow_color": "#00F0FF",
        "anim_mode": "karaoke",
    },
    "editorial_bold": {
        "font": "Plus Jakarta Sans",
        "fontsize": 88,
        "primary_color": "&H0024BFFB",    # Warm Amber-Gold (#FBBF24)
        "secondary_color": "&H00FFFFFF",
        "outline_color": "&H0018181B",
        "back_color": "&H66000000",
        "bold": 1,
        "alignment": 2,
        "margin_v": 195,
        "border_style": 1,
        "outline": 4,
        "shadow": 2,
        "chunk_size": 4,
        "anim_mode": "pop_bounce",
    },
    "bebas_impact": {
        "font": "Bebas Neue",
        "fontsize": 106,
        "primary_color": "&H0000E5FF",    # Crisp Gold
        "secondary_color": "&H00FFFFFF",
        "outline_color": "&H00000000",
        "back_color": "&H00000000",
        "bold": 1,
        "alignment": 5,
        "margin_v": 0,
        "border_style": 1,
        "outline": 6,
        "shadow": 4,
        "uppercase": True,
        "chunk_size": 2,
        "anim_mode": "pop_bounce",
    },
    "space_tech": {
        "font": "Space Grotesk",
        "fontsize": 70,
        "primary_color": "&H00F8BD38",    # Clean Sky Blue (#38BDF8)
        "secondary_color": "&H00FFFFFF",
        "outline_color": "&H000F172A",
        "back_color": "&H80000000",
        "bold": 1,
        "alignment": 2,
        "margin_v": 190,
        "border_style": 1,
        "outline": 4,
        "shadow": 2,
        "chunk_size": 4,
        "anim_mode": "word_reveal",
    },
    "hormozi_pop": {
        "font": "Montserrat ExtraBold",
        "fontsize": 82,
        "primary_color": "&H0015CCFA",    # Clean Gold-Yellow (#FACC15)
        "secondary_color": "&H00FFFFFF",
        "outline_color": "&H00000000",
        "back_color": "&H90000000",
        "bold": 1,
        "alignment": 5,                   # Center-lower punch
        "margin_v": 220,
        "border_style": 1,
        "outline": 6,
        "shadow": 4,
        "uppercase": True,
        "chunk_size": 3,
        "anim_mode": "pop_bounce",
    },
    "word_reveal": {
        "font": "Poppins Black",
        "fontsize": 74,
        "primary_color": "&H0000E5FF",    # Bright Gold/Yellow
        "secondary_color": "&H00FFFFFF",
        "outline_color": "&H00000000",
        "back_color": "&H80000000",
        "bold": 1,
        "alignment": 2,
        "margin_v": 200,
        "border_style": 1,
        "outline": 5,
        "shadow": 3,
        "chunk_size": 4,
        "anim_mode": "word_reveal",
    },
    "active_box": {
        "font": "Inter Bold",
        "fontsize": 70,
        "primary_color": "&H00FFFFFF",    # Active word white on colored pill
        "secondary_color": "&H00EAEAEA",
        "outline_color": "&H00E5464F",    # Indigo-Violet highlight border (BGR #4F46E5)
        "back_color": "&HB0000000",
        "bold": 1,
        "alignment": 2,
        "margin_v": 190,
        "border_style": 1,
        "outline": 4,
        "shadow": 2,
        "chunk_size": 4,
        "anim_mode": "active_highlight",
    },
    "impact_1word": {
        "font": "Anton",
        "fontsize": 118,
        "primary_color": "&H0000FFFF",    # Punch Yellow
        "secondary_color": "&H00FFFFFF",
        "outline_color": "&H00000000",
        "back_color": "&H00000000",
        "bold": 1,
        "alignment": 5,
        "margin_v": 0,
        "border_style": 1,
        "outline": 7,
        "shadow": 5,
        "uppercase": True,
        "chunk_size": 1,
        "anim_mode": "pop_bounce",
    },
    "neon_cyber": {
        "font": "Bangers",
        "fontsize": 86,
        "primary_color": "&H00FF00FF",    # Neon Magenta
        "secondary_color": "&H00FFFFFF",
        "outline_color": "&H00220022",
        "back_color": "&H00000000",
        "bold": 1,
        "alignment": 2,
        "margin_v": 190,
        "border_style": 1,
        "outline": 4,
        "shadow": 0,
        "glow_enabled": True,
        "glow_color": "#FF2EF5",
        "chunk_size": 3,
        "anim_mode": "pop_bounce",
    },
    "clean_creator": {
        "font": "Poppins Black",
        "fontsize": 94,
        "primary_color": "&H00FFFFFF",
        "secondary_color": "&H00D4D4D8",
        "outline_color": "&H00111111",
        "back_color": "&H66000000",
        "bold": 0,
        "alignment": 2,
        "margin_v": 315,
        "border_style": 1,
        "outline": 4,
        "shadow": 2,
        "chunk_size": 4,
        "anim_mode": "karaoke",
    },
}

def hex_to_ass_color(hex_str: str, alpha: float = 1.0) -> str:
    """Converts a standard CSS #RRGGBB hex string and alpha (0.0 to 1.0) to ASS &HAABBGGRR."""
    cleaned = hex_str.lstrip("#")
    if len(cleaned) == 6:
        r = int(cleaned[0:2], 16)
        g = int(cleaned[2:4], 16)
        b = int(cleaned[4:6], 16)
    else:
        r, g, b = 255, 255, 255
    # ASS alpha: 0 is completely opaque (&H00), 255 is completely transparent (&HFF)
    ass_alpha = int(round((1.0 - max(0.0, min(1.0, float(alpha)))) * 255))
    return f"&H{ass_alpha:02X}{b:02X}{g:02X}{r:02X}"


def normalize_keep_segments(
    keep_segments: Optional[List[List[float]]],
    clip_start: float,
    clip_end: float,
) -> List[Tuple[float, float]]:
    """
    Normalizes multi-cut keep segments [(s1, e1), (s2, e2), ...] in source video seconds.
    Falls back to [(clip_start, clip_end)] if keep_segments is omitted or empty.
    """
    if not keep_segments:
        s = max(0.0, float(clip_start))
        e = max(s + 0.1, float(clip_end))
        return [(s, e)]

    cleaned: List[Tuple[float, float]] = []
    for seg in keep_segments:
        if not seg or len(seg) < 2:
            continue
        s = max(0.0, float(seg[0]))
        e = float(seg[1])
        if e - s >= 0.05:
            cleaned.append((round(s, 3), round(e, 3)))

    if not cleaned:
        s = max(0.0, float(clip_start))
        e = max(s + 0.1, float(clip_end))
        return [(s, e)]

    cleaned.sort(key=lambda x: x[0])
    merged: List[Tuple[float, float]] = [cleaned[0]]
    for s, e in cleaned[1:]:
        prev_s, prev_e = merged[-1]
        if s <= prev_e + 0.02:
            merged[-1] = (prev_s, max(prev_e, e))
        else:
            merged.append((s, e))
    return merged


def map_source_time_to_edited(t: float, norm_segments: List[Tuple[float, float]]) -> Optional[float]:
    """Maps a timestamp in the source video to the concatenated edited timeline."""
    acc = 0.0
    for s, e in norm_segments:
        if s <= t <= e:
            return acc + (t - s)
        acc += (e - s)
    return None


def map_source_interval_to_edited(
    start: float,
    end: float,
    norm_segments: List[Tuple[float, float]],
) -> List[Tuple[float, float]]:
    """
    Intersects a source interval [start, end] with kept segments and returns
    the corresponding intervals on the concatenated edited timeline.
    """
    mapped: List[Tuple[float, float]] = []
    acc = 0.0
    for seg_s, seg_e in norm_segments:
        inter_s = max(start, seg_s)
        inter_e = min(end, seg_e)
        if inter_e > inter_s + 0.02:
            mapped.append((acc + (inter_s - seg_s), acc + (inter_e - seg_s)))
        acc += (seg_e - seg_s)
    return mapped


def extract_editable_captions(
    transcript_segments: list,
    range_start: float,
    range_end: float,
    chunk_size: int = 4,
) -> List[Dict[str, Any]]:
    """
    Extracts editable caption blocks with word-level timings from transcript segments
    inside [range_start, range_end]. Used to populate the timeline caption editor.
    """
    captions: List[Dict[str, Any]] = []
    idx = 0
    c_size = max(1, min(8, int(chunk_size or 4)))

    for seg in transcript_segments or []:
        words = seg.get("words") or []
        if not words:
            if seg["end"] >= range_start and seg["start"] <= range_end:
                text = (seg.get("text") or "").strip()
                if text:
                    captions.append({
                        "id": f"cap_{idx}",
                        "start": round(float(seg["start"]), 2),
                        "end": round(float(seg["end"]), 2),
                        "text": text,
                        "enabled": True,
                        "words": [],
                    })
                    idx += 1
            continue

        filtered_words = [
            w for w in words
            if w.get("end", 0) >= range_start and w.get("start", 0) <= range_end and (w.get("word") or "").strip()
        ]
        for i in range(0, len(filtered_words), c_size):
            chunk = filtered_words[i:i + c_size]
            c_start = round(float(chunk[0]["start"]), 2)
            c_end = round(max(c_start + 0.1, float(chunk[-1]["end"])), 2)
            text = " ".join((w.get("word") or "").strip() for w in chunk).strip()
            if not text:
                continue
            captions.append({
                "id": f"cap_{idx}",
                "start": c_start,
                "end": c_end,
                "text": text,
                "enabled": True,
                "words": [
                    {
                        "word": (w.get("word") or "").strip(),
                        "start": round(float(w["start"]), 2),
                        "end": round(float(w["end"]), 2),
                    }
                    for w in chunk
                ],
            })
            idx += 1

    return captions


def _build_ass_style_config(style_key: str, custom_style: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Resolves final ASS style config by merging custom overrides onto preset defaults."""
    base = dict(STYLE_PRESETS.get(style_key, STYLE_PRESETS["bold_karaoke_yellow"]))
    if not custom_style:
        return base

    if custom_style.get("font_family"):
        base["font"] = str(custom_style["font_family"])
    if custom_style.get("font_size") is not None:
        base["fontsize"] = max(24, min(140, int(custom_style["font_size"])))
    if custom_style.get("primary_color"):
        base["primary_color"] = hex_to_ass_color(str(custom_style["primary_color"]), 1.0)
    if custom_style.get("secondary_color"):
        base["secondary_color"] = hex_to_ass_color(str(custom_style["secondary_color"]), 1.0)
    if custom_style.get("outline_color"):
        base["outline_color"] = hex_to_ass_color(str(custom_style["outline_color"]), 1.0)
    if custom_style.get("outline_width") is not None:
        base["outline"] = max(0, min(20, int(custom_style["outline_width"])))

    if "box_enabled" in custom_style:
        box_on = bool(custom_style["box_enabled"])
        base["border_style"] = 3 if box_on else 1
        box_color = str(custom_style.get("box_color") or "#000000")
        box_alpha = float(custom_style.get("box_opacity", 0.7)) if box_on else 0.0
        base["back_color"] = hex_to_ass_color(box_color, box_alpha)

    pos = custom_style.get("position")
    if pos == "bottom":
        base["alignment"] = 2
        base["margin_v"] = 180
    elif pos == "center":
        base["alignment"] = 5
        base["margin_v"] = 0
    elif pos == "top":
        base["alignment"] = 8
        base["margin_v"] = 140

    if "glow_enabled" in custom_style:
        base["glow_enabled"] = bool(custom_style["glow_enabled"])
    if custom_style.get("glow_color"):
        base["glow_color"] = str(custom_style["glow_color"])
    elif "glow_color" not in base:
        base["glow_color"] = str(custom_style.get("primary_color") or "#00F0FF")

    return base


def _resolve_caption_words(cap: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Returns word timings for an edited caption block. If the user edited the text
    and word count changed, evenly distributes timings across [start, end].
    """
    text = (cap.get("text") or "").strip()
    if not text:
        return []
    tokens = text.split()
    orig_words = cap.get("words") or []
    c_start = float(cap["start"])
    c_end = max(c_start + 0.1, float(cap["end"]))

    if (orig_words and len(orig_words) == len(tokens)
            and abs(float(orig_words[0]["start"]) - c_start) < .02
            and abs(float(orig_words[-1]["end"]) - c_end) < .02):
        return [
            {
                "word": tok,
                "start": float(orig_words[i]["start"]),
                "end": float(orig_words[i]["end"]),
            }
            for i, tok in enumerate(tokens)
        ]

    step = (c_end - c_start) / max(1, len(tokens))
    return [
        {
            "word": tok,
            "start": c_start + i * step,
            "end": c_start + (i + 1) * step,
        }
        for i, tok in enumerate(tokens)
    ]


def caption_groups(mapped, size):
    """Keep a rushed final syllable with the preceding phrase rather than flashing it."""
    for i in range(0,len(mapped),size):
        chunk=mapped[i:i+size]
        if size>=2 and len(mapped)==i+size+1:
            a,b,word=mapped[-1]
            if b-a<.29 and a-chunk[-1][1]<.15 and len(word)<=9:
                yield chunk+[mapped[-1]]
                return
        yield chunk


def generate_ass_subtitles(
    segments: list,
    clip_start: float,
    clip_end: float,
    output_path: str,
    style_key: str = "bold_karaoke_yellow",
    hook_text: str = "",
    video_speed: float = 1.0,
    keep_segments: Optional[List[List[float]]] = None,
    custom_style: Optional[Dict[str, Any]] = None,
    custom_captions: Optional[List[Dict[str, Any]]] = None,
    show_hook_overlay: bool = False,
    srt_output_path: Optional[str] = None,
) -> str:
    """
    Generates an Advanced SubStation Alpha (.ass) subtitle file.
    Includes word-by-word karaoke style highlighting and opening hook text overlay.
    Supports:
    - video_speed scaling (e.g. 1.25x, 1.5x, 2.0x)
    - keep_segments (multi-cut edited timeline segments in source seconds)
    - custom_style overrides (font, size, colors, box, position, chunk_size)
    - custom_captions (user-edited caption text/toggles)
    """
    speed = max(0.25, min(4.0, float(video_speed or 1.0)))
    norm_segments = normalize_keep_segments(keep_segments, clip_start, clip_end)
    total_raw_dur = sum(e - s for s, e in norm_segments)

    preset = _build_ass_style_config(style_key, custom_style)
    if not (custom_style or {}).get("font_family") and any(
            any("ँ"<=c<="ॿ" for c in s.get("text","")) for s in (custom_captions or segments)):
        preset.update(font="Noto Sans Devanagari",bold=-1,fontsize=max(84,preset["fontsize"]))
    border_style = preset.get("border_style", 1)
    outline = preset.get("outline", 4)
    shadow = preset.get("shadow", 0)
    glow_enabled = bool(preset.get("glow_enabled", False))
    glow_ass = hex_to_ass_color(str(preset.get("glow_color") or "#00F0FF"), 0.78)
    chunk_size = int(
        (custom_style or {}).get("chunk_size")
        or preset.get("chunk_size")
        or (1 if style_key in ("big_center_word", "impact_1word") else 4)
    )
    chunk_size = max(1, min(8, chunk_size))
    anim_mode = str(preset.get("anim_mode") or "karaoke")
    use_upper = bool(preset.get("uppercase", False))

    ass_header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{preset['font']},{preset['fontsize']},{preset['primary_color']},{preset['secondary_color']},{preset['outline_color']},{preset['back_color']},{preset['bold']},0,0,0,100,100,0,0,{border_style},{outline},{shadow},{preset['alignment']},50,50,{preset['margin_v']},1
Style: GlowHalo,{preset['font']},{preset['fontsize']},&HFF000000,&HFF000000,{glow_ass},&HFF000000,{preset['bold']},0,0,0,100,100,0,0,1,16,0,{preset['alignment']},50,50,{preset['margin_v']},1
Style: HookStyle,Arial,72,&H0000FFFF,&H00FFFFFF,&H00000000,&HCC000000,1,0,0,0,100,100,0,0,3,14,0,8,60,60,260,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events = []
    cues = []

    def _emit_dialogue(t_s: str, t_e: str, plain_text: str, karaoke_text: str):
        if glow_enabled:
            events.append(f"Dialogue: 0,{t_s},{t_e},GlowHalo,,0,0,0,,{{\\1a&HFF&\\3c{glow_ass}\\bord16\\blur18}}{plain_text}")
            events.append(f"Dialogue: 1,{t_s},{t_e},Default,,0,0,0,,{{\\blur1}}{karaoke_text}")
        else:
            events.append(f"Dialogue: 0,{t_s},{t_e},Default,,0,0,0,,{karaoke_text}")

    # Optional opening Hook overlay (disabled by default per user preference)
    if show_hook_overlay and hook_text:
        hook_raw_dur = min(2.5, total_raw_dur)
        hook_scaled_end = hook_raw_dur / speed
        t_start = format_ass_time(0.0)
        t_end = format_ass_time(hook_scaled_end)
        events.append(f"Dialogue: 2,{t_start},{t_end},HookStyle,,0,0,0,,🔥 {hook_text.upper()}")

    def _emit_mapped_words(word_list: List[Dict[str, Any]], group_size: int):
        # Collect words overlapping any kept segment, remapped to edited timeline
        mapped_words: List[Dict[str, Any]] = []
        acc = 0.0
        for seg_s, seg_e in norm_segments:
            for w in word_list:
                ws = float(w["start"])
                we = float(w["end"])
                if we > seg_s + 0.01 and ws < seg_e - 0.01:
                    cs = max(ws, seg_s)
                    ce = min(we, seg_e)
                    if ce > cs:
                        mapped_words.append({
                            "word": w["word"],
                            "start": acc + (cs - seg_s),
                            "end": acc + (ce - seg_s),
                        })
            acc += (seg_e - seg_s)

        if not mapped_words:
            return

        entries=[(w["start"]/speed,w["end"]/speed,w["word"]) for w in mapped_words]
        offset=0
        for group in caption_groups(entries,group_size):
            chunk=mapped_words[offset:offset+len(group)]
            offset+=len(group)
            c_start = max(0.0, chunk[0]["start"] / speed)
            c_end = chunk[-1]["end"] / speed
            if c_end <= c_start:
                c_end = c_start + (0.5 / speed)

            text = " ".join(str(w["word"]).strip() for w in chunk)
            cues.append((c_start, c_end, text))
            for w in chunk:
                w["word"] = str(w["word"]).strip().replace("{", "｛").replace("}", "｝").replace("\\", "＼")
            if anim_mode == "pop_bounce":
                for active_idx, aw in enumerate(chunk):
                    w_s = max(0.0, aw["start"] / speed)
                    w_e = max(w_s + (0.08 / speed), aw["end"] / speed)
                    if active_idx + 1 < len(chunk):
                        w_e = max(w_e, chunk[active_idx + 1]["start"] / speed)
                    parts = []
                    plain_words = []
                    for j, w in enumerate(chunk):
                        w_txt = w["word"].upper() if use_upper else w["word"]
                        plain_words.append(w_txt)
                        if j == active_idx:
                            parts.append(
                                f"{{\\1c{preset['primary_color']}\\fscx118\\fscy118\\t(0,90,\\fscx106\\fscy106)}}{w_txt}{{\\r}}"
                            )
                        else:
                            parts.append(f"{{\\1c{preset['secondary_color']}}}{w_txt}")
                    _emit_dialogue(format_ass_time(w_s), format_ass_time(w_e), " ".join(plain_words), " ".join(parts))
            elif anim_mode == "active_highlight":
                for active_idx, aw in enumerate(chunk):
                    w_s = max(0.0, aw["start"] / speed)
                    w_e = max(w_s + (0.08 / speed), aw["end"] / speed)
                    if active_idx + 1 < len(chunk):
                        w_e = max(w_e, chunk[active_idx + 1]["start"] / speed)
                    parts = []
                    plain_words = []
                    for j, w in enumerate(chunk):
                        w_txt = w["word"].upper() if use_upper else w["word"]
                        plain_words.append(w_txt)
                        if j == active_idx:
                            parts.append(f"{{\\1c{preset['primary_color']}\\3c{preset['outline_color']}\\bord9}}{w_txt}{{\\r}}")
                        else:
                            parts.append(f"{{\\1c{preset['secondary_color']}}}{w_txt}")
                    _emit_dialogue(format_ass_time(w_s), format_ass_time(w_e), " ".join(plain_words), " ".join(parts))
            elif anim_mode == "word_reveal":
                for active_idx, aw in enumerate(chunk):
                    w_s = max(0.0, aw["start"] / speed)
                    w_e = chunk[active_idx + 1]["start"] / speed if active_idx + 1 < len(chunk) else c_end
                    w_e = max(w_s + (0.08 / speed), w_e)
                    parts = []
                    plain_words = []
                    for j in range(active_idx + 1):
                        w_txt = chunk[j]["word"].upper() if use_upper else chunk[j]["word"]
                        plain_words.append(w_txt)
                        if j == active_idx:
                            parts.append(f"{{\\1c{preset['primary_color']}}}{w_txt}{{\\r}}")
                        else:
                            parts.append(f"{{\\1c{preset['secondary_color']}}}{w_txt}")
                    _emit_dialogue(format_ass_time(w_s), format_ass_time(w_e), " ".join(plain_words), " ".join(parts))
            else:
                t_s = format_ass_time(c_start)
                t_e = format_ass_time(c_end)

                k_text = ""
                plain_words = []
                for w in chunk:
                    dur_seconds = (w["end"] - w["start"]) / speed
                    dur_cs = int(round(dur_seconds * 100))
                    if dur_cs <= 0:
                        dur_cs = 10
                    w_txt = w["word"].upper() if use_upper else w["word"]
                    k_text += f"{{\\k{dur_cs}}}{w_txt} "
                    plain_words.append(w_txt)

                _emit_dialogue(t_s, t_e, " ".join(plain_words), k_text.strip())

    if custom_captions is not None:
        for cap in custom_captions:
            if cap.get("enabled", True):
                words = _resolve_caption_words(cap)
                _emit_mapped_words(words, max(1, len(words)))
    else:
        for seg in segments or []:
            if seg["end"] <= norm_segments[0][0] or seg["start"] >= norm_segments[-1][1]:
                continue
            words = seg.get("words") or _resolve_caption_words(seg)
            _emit_mapped_words(words, chunk_size)

    if srt_output_path:
        def clock(seconds):
            milliseconds = round(seconds * 1000)
            minutes, ms = divmod(milliseconds, 60000)
            hours, minutes = divmod(minutes, 60)
            seconds, ms = divmod(ms, 1000)
            return f"{hours:02d}:{minutes:02d}:{seconds:02d},{ms:03d}"

        with open(srt_output_path, "w", encoding="utf-8") as subtitles:
            for i, (start, end, text) in enumerate(sorted(cues), 1):
                subtitles.write(f"{i}\n{clock(start)} --> {clock(end)}\n{text}\n\n")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(ass_header + "\n".join(events))

    return output_path


def generate_custom_ass_subtitles(
    words: list,
    output_path: str,
    hook_text: str = "",
    font_family: str = "Arial Black",
    font_size: int = 72,
    primary_color: str = "#FFE600",
    secondary_color: str = "#FFFFFF",
    outline_color: str = "#000000",
    outline_width: int = 4,
    box_enabled: bool = False,
    box_color: str = "#000000",
    box_opacity: float = 0.7,
    position: str = "bottom",
    chunk_size: int = 3,
    show_hook_overlay: bool = False,
) -> str:
    """
    Generates a customized ASS subtitle file with user-defined fonts, colors,
    box background, opacity, and hook overlays.
    """
    alignment = 2 if position == "bottom" else (5 if position == "center" else 8)
    margin_v = 180 if position == "bottom" else (0 if position == "center" else 120)
    border_style = 3 if box_enabled else 1
    
    pri_ass = hex_to_ass_color(primary_color, alpha=1.0)
    sec_ass = hex_to_ass_color(secondary_color, alpha=1.0)
    out_ass = hex_to_ass_color(outline_color, alpha=1.0)
    back_ass = hex_to_ass_color(box_color, alpha=box_opacity if box_enabled else 0.0)

    ass_header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: CustomDefault,{font_family},{font_size},{pri_ass},{sec_ass},{out_ass},{back_ass},1,0,0,0,100,100,0,0,{border_style},{outline_width},2,{alignment},50,50,{margin_v},1
Style: HookStyle,{font_family},76,&H0000FFFF,&H00FFFFFF,&H00000000,&HCC000000,1,0,0,0,100,100,0,0,3,14,0,8,60,60,260,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []

    # Optional opening Hook overlay (disabled by default per user preference)
    if show_hook_overlay and hook_text:
        events.append(f"Dialogue: 1,0:00:00.00,0:00:02.50,HookStyle,,0,0,0,,🔥 {hook_text.upper()}")

    # Group words into chunks
    if words:
        c_size = max(1, min(6, chunk_size))
        for i in range(0, len(words), c_size):
            chunk = words[i:i + c_size]
            c_start = max(0.0, chunk[0]["start"])
            c_end = max(c_start + 0.3, chunk[-1]["end"])

            t_s = format_ass_time(c_start)
            t_e = format_ass_time(c_end)

            k_text = ""
            for w in chunk:
                dur_cs = int(round((w["end"] - w["start"]) * 100))
                if dur_cs <= 0:
                    dur_cs = 12
                k_text += f"{{\\k{dur_cs}}}{w['word']} "

            events.append(f"Dialogue: 0,{t_s},{t_e},CustomDefault,,0,0,0,,{k_text.strip()}")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(ass_header + "\n".join(events))

    return output_path


