import os
import uuid
import json
import subprocess
import logging
from typing import List, Optional
from app.pipeline.filters import get_filter_ffmpeg_expr
from app.pipeline.captions import normalize_keep_segments

logger = logging.getLogger(__name__)


def probe_media_info(video_path: str) -> dict:
    """Probes duration and audio stream presence via ffprobe."""
    info = {"duration": 0.0, "has_audio": True}
    if not video_path or not os.path.exists(video_path):
        return info
    try:
        cmd = [
            "ffprobe", "-v", "quiet",
            "-print_format", "json",
            "-show_format", "-show_streams",
            video_path,
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode == 0 and res.stdout:
            data = json.loads(res.stdout)
            dur = float(data.get("format", {}).get("duration") or 0.0)
            streams = data.get("streams") or []
            has_audio = any(s.get("codec_type") == "audio" for s in streams)
            info["duration"] = round(dur, 3)
            info["has_audio"] = has_audio
            video = next((st for st in streams if st.get("codec_type") == "video"), {})
            info.update(width=video.get("width"), height=video.get("height"),
                        frame_rate=video.get("avg_frame_rate") or video.get("r_frame_rate"),
                        codec=video.get("codec_name"))
            if video.get("duration") not in ("N/A", None):
                info["video_duration"] = float(video["duration"])
    except Exception as e:
        logger.warning(f"ffprobe failed for {video_path}: {e}")
    return info


def _build_atempo_expr(speed_val: float) -> str:
    if speed_val > 2.0:
        return f"atempo=2.0,atempo={round(speed_val / 2.0, 4)}"
    if speed_val < 0.5:
        return f"atempo=0.5,atempo={round(speed_val / 0.5, 4)}"
    return f"atempo={speed_val}"


def _build_zoom_expr(zooms: List[dict], speed_val: float) -> str:
    """Builds an FFmpeg per-frame zoom factor expression from edit_plan zooms."""
    terms = []
    for z in zooms[:12]:
        zs = round(max(0.0, float(z.get("start", 0.0))) / speed_val, 3)
        ze = round(max(zs + 0.1, float(z.get("end", zs + 1.5))) / speed_val, 3)
        delta = round(max(0.02, min(0.35, float(z.get("scale", 1.12)) - 1.0)), 3)
        ease = min((ze-zs)/3, .08 if z.get("style") == "punch" else .22)
        terms.append(f"{delta}*clip(min(t-{zs},{ze}-t)/{ease:.5f},0,1)")
    if not terms:
        return ""
    factor = terms[0]
    for term in terms[1:]:
        factor = f"max({factor},{term})"
    return "1+" + factor


def output_dimensions(reframe: dict, quality: str) -> tuple[int, int]:
    """Scale fixed presets by the short edge. Source mode never invents pixels."""
    aspect = reframe.get("aspect_ratio", "9:16")
    if aspect not in ("9:16", "4:5", "1:1", "16:9"):
        raise ValueError("Choose a supported aspect ratio.")
    x, y = map(int, aspect.split(":"))
    if quality in ("best", "source", "original"):
        if reframe.get("fit") or reframe.get("screen"):
            # Letterbox within the source's longest dimension.
            edge = max(reframe["source_w"], reframe["source_h"])
            unit = edge / max(x, y)
        else:
            return int(reframe["crop_w"])//2*2, int(reframe["crop_h"])//2*2
    else:
        edge = {"4k":2160, "2160p":2160, "uhd":2160, "720p":720, "hd":720}.get(quality, 1080)
        unit = edge / min(x, y)
    return max(2, round(x*unit/2)*2), max(2, round(y*unit/2)*2)


def _layout(reframe, width, height, crop_x):
    """Split guest framing uses independent face centres. Screen mode preserves the entire slide."""
    def fit(w, h):
        return (f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x101319,setsar=1")
    if reframe.get("fit"):
        return [fit(width,height)]
    if not (reframe.get("split") or reframe.get("screen")):
        crop_y = reframe.get("crop_y_expression",reframe.get("crop_y",0))
        return [f"crop={reframe['crop_w']}:{reframe['crop_h']}:'{crop_x}':'{crop_y}'",
                f"scale={width}:{height}:flags=lanczos", "setsar=1"]
    src_w, src_h = reframe["source_w"], reframe["source_h"]
    screen = reframe.get("screen")
    stacked = height > width
    first = .66 if screen else .5
    a_w = width if stacked else int(width*first)//2*2
    a_h = int(height*first)//2*2 if stacked else height
    b_w, b_h = (width, height-a_h) if stacked else (width-a_w, height)
    def face(w, h, target):
        # Narrow the window near an edge rather than sliding the speaker off centre.
        target = max(0.0, min(1.0, target))
        room = max(.25, 2 * min(target, 1-target))
        crop_w = max(2, int(min(src_w/2, src_h*w/h, src_w*room))//2*2)
        crop_h = max(2, int(min(src_h, crop_w*h/w))//2*2)
        cx = max(0, min(src_w-crop_w, int(target*src_w-crop_w/2)))//2*2
        cy = (src_h-crop_h)//4*2
        return f"crop={crop_w}:{crop_h}:{cx}:{cy},scale={w}:{h},setsar=1"
    upper = fit(a_w,a_h) if screen else face(a_w,a_h,reframe.get("split_left_x",.25))
    lower = face(b_w,b_h,reframe.get("split_right_x",.75))
    stack = "vstack" if stacked else "hstack"
    return [f"split=2[personA][personB];[personA]{upper}[upper];"
            f"[personB]{lower}[lower];[upper][lower]{stack}=inputs=2"]


def _scene_layout(reframe, width, height, crop_x, keeps, overrides):
    """Map speech uncertainty to the edit clock and apply explicit layout pins last."""
    if len(overrides) > 8:
        raise ValueError("Choose at most eight framing overrides per clip.")
    duration = sum(b-a for a,b in keeps)
    scenes = []
    for raw in overrides:
        a,b = float(raw["start"]),float(raw["end"])
        if not 0 <= a < b <= duration+.01 or raw.get("mode") not in ("fit","split","screen","manual"):
            raise ValueError("Choose a valid framing range within the edited clip.")
        if any(max(a,x)<min(b,y) for x,y,_ in scenes):
            raise ValueError("Framing overrides cannot overlap.")
        scenes.append((a,b,raw))
    safe = []
    offset = 0.
    for a,b in keeps:
        for x,y in reframe.get("wide_intervals", []):
            if min(y,b) > max(x,a):
                safe.append((offset + max(x,a)-a, offset + min(y,b)-a))
        offset += b-a
    base = _layout(reframe, width, height, crop_x)
    if len(safe)>48:
        base = _layout(dict(reframe, fit=True), width, height, crop_x)
    elif safe:
        scenes.insert(0,(0.,duration,{"mode":"fit","intervals":safe}))
    if not scenes:
        return base
    labels = "".join(f"[pin{n}]" for n in range(len(scenes)))
    graph = [f"split={len(scenes)+1}[default]{labels}",
             f"[default]{','.join(base)}[view0]"]
    for i,(a,b,raw) in enumerate(scenes):
        def pin(key, default):
            val = float(raw.get(key, default))
            if not 0<=val<=1:
                raise ValueError("Invalid framing pin.")
            return val
        mode = raw["mode"]
        info = {**reframe,"split":False,"screen":False,"fit":False, mode:True,
                "split_left_x":pin("split_left_x",.25),
                "split_right_x":pin("crop_offset_x",.75) if mode=="screen" else pin("split_right_x",.75)}
        info.pop("crop_y_expression",None)
        left = int((info["source_w"]-info["crop_w"])*pin("crop_offset_x",.5))//2*2
        layout = ",".join(_layout(info,width,height,str(left)))
        for label in ("personA","personB","upper","lower"):
            layout = layout.replace(f"[{label}]",f"[{label}{i}]")
        windows = safe if i==0 and safe and len(safe)<=48 else [(a,b)]
        cond = "+".join(f"gte(t,{x:.5f})*lt(t,{y:.5f})" for x,y in windows)
        graph.extend([f"[pin{i}]{layout}[region{i}]",
                      f"[view{i}][region{i}]overlay=enable='{cond}'[view{i+1}]"])
    graph[-1] = graph[-1].removesuffix(f"[view{len(scenes)}]")
    return [";".join(graph)]


def _apply_broll_overlays(
    video_path: str,
    broll_events: List[dict],
    output_path: str,
    scale_w: int,
    scale_h: int,
    speed_val: float,
    encoder_preset: str,
    crf: str,
    ass_subtitle_path: str = "",
) -> bool:
    """Composites timed B-roll cutaways (fullscreen, card, split) under optional ASS captions."""
    valid_events = [
        ev for ev in (broll_events or [])
        if ev.get("filepath") and os.path.exists(str(ev["filepath"]))
    ]
    if not valid_events:
        return False

    inputs = ["-i", video_path]
    filter_parts = []
    cur_label = "[0:v]"
    in_idx = 1

    for idx, ev in enumerate(valid_events):
        bs = round(max(0.0, float(ev.get("start", 0.0))) / speed_val, 3)
        be = round(max(bs + .05, float(ev.get("end", bs * speed_val + 2.0)) / speed_val), 3)
        dur = round(be - bs, 3)
        layout = str(ev.get("layout") or "card").lower()
        inputs.extend(["-stream_loop", "-1", "-t", str(dur), "-i", str(ev["filepath"])])

        b_label = f"[b{idx}]"
        out_label = f"[v{idx}]"
        info = probe_media_info(str(ev["filepath"])) if layout=="fullscreen" and ev.get("role") else {}
        if (info.get("width") or 0) > (info.get("height") or 0) and scale_h>scale_w:
            # Preserve both edges of landscape diagrams in portrait exports.
            filter_parts.extend([
                f"[{in_idx}:v]setpts=PTS-STARTPTS+{bs}/TB,split=2[bg{idx}][fg{idx}]",
                f"[bg{idx}]scale={scale_w}:{scale_h}:force_original_aspect_ratio=increase,"
                f"crop={scale_w}:{scale_h},gblur=sigma=35,eq=brightness=-0.17[blur{idx}]",
                f"[fg{idx}]scale={scale_w}:-2,setsar=1[fit{idx}]",
                f"[blur{idx}][fit{idx}]overlay=0:(H-h)/2:shortest=1{b_label}",
                f"{cur_label}{b_label}overlay=0:0:enable='between(t,{bs},{be})':eof_action=pass{out_label}"
            ])
        elif layout == "fullscreen":
            filter_parts.append(
                f"[{in_idx}:v]scale={scale_w}:{scale_h}:force_original_aspect_ratio=increase,"
                f"crop={scale_w}:{scale_h},setpts=PTS-STARTPTS+{bs}/TB{b_label}"
            )
            filter_parts.append(
                f"{cur_label}{b_label}overlay=0:0:enable='between(t,{bs},{be})':eof_action=pass{out_label}"
            )
        elif layout == "split":
            half_h = scale_h // 2
            filter_parts.append(
                f"[{in_idx}:v]scale={scale_w}:{half_h}:force_original_aspect_ratio=increase,"
                f"crop={scale_w}:{half_h},setpts=PTS-STARTPTS+{bs}/TB{b_label}"
            )
            filter_parts.append(
                f"{cur_label}{b_label}overlay=0:0:enable='between(t,{bs},{be})':eof_action=pass{out_label}"
            )
        else:
            # Floating card layout centered in upper-middle third
            cw = int(scale_w * 0.78)
            ch = int(scale_h * 0.36)
            cx = (scale_w - cw) // 2
            cy = int(scale_h * 0.12)
            filter_parts.append(
                f"[{in_idx}:v]scale={cw}:{ch}:force_original_aspect_ratio=increase,"
                f"crop={cw}:{ch},setpts=PTS-STARTPTS+{bs}/TB{b_label}"
            )
            filter_parts.append(
                f"{cur_label}{b_label}overlay={cx}:{cy}:enable='between(t,{bs},{be})':eof_action=pass{out_label}"
            )
        cur_label = out_label
        in_idx += 1

    if ass_subtitle_path and os.path.exists(ass_subtitle_path):
        escaped_ass = ass_subtitle_path.replace("\\", "/").replace(":", "\\:")
        fonts_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "assets", "fonts"))
        if os.path.isdir(fonts_dir):
            escaped_fonts = fonts_dir.replace("\\", "/").replace(":", "\\:")
            filter_parts.append(f"{cur_label}subtitles='{escaped_ass}':fontsdir='{escaped_fonts}'[vfinal]")
        else:
            filter_parts.append(f"{cur_label}subtitles='{escaped_ass}'[vfinal]")
        cur_label = "[vfinal]"

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", cur_label,
        "-map", "0:a?",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", encoder_preset,
        "-crf", crf,
        "-c:a", "copy",
        output_path,
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        logger.warning(f"B-roll overlay failed: {res.stderr[:200]}")
        return False
    return os.path.exists(output_path)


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
    keep_segments: Optional[List[List[float]]] = None,
    end_card_thumbnail: Optional[str] = None,
    end_card_duration: float = 5.0,
    edit_plan: Optional[dict] = None,
    voice_path: Optional[str] = None,
    photo_ranges: Optional[List[List[float]]] = None,
    base_cache=None,
) -> str:
    """
    Renders clip using ffmpeg:
    1. Cuts source video between start_time and end_time (or concatenates keep_segments for middle cuts).
    2. Crops, fits, or arranges speakers on the requested canvas.
    3. Scales to a short-edge preset or uses the native crop dimensions.
    4. Applies color filter preset.
    5. Burns in ASS captions (pre-timed to match keep_segments and speed).
    6. Applies video & audio speed filter (setpts & atempo) if speed != 1.0.
    7. Optionally mixes background music matched to new duration.
    8. Outputs high-quality MP4 atomically to avoid locked-file corruption.
    """
    norm_segments = normalize_keep_segments(keep_segments, start_time, end_time)
    raw_duration = round(sum(e - s for s, e in norm_segments), 3)
    speed_val = max(0.25, min(4.0, float(speed or 1.0)))
    effective_duration = round(raw_duration / speed_val, 4)
    plan = edit_plan or {}
    plan_layers = plan.get("layers") or {}
    design = plan.get("design") if plan_layers.get("titles", True) else None
    if design and any(design.get(k) for k in ("cards", "keyword", "handle", "accent_word", "beats_fx")):
        design = dict(design, _source_ranges=photo_ranges or norm_segments)
    else:
        design = None
    titles = []
    if plan.get("title_fx") and plan_layers.get("titles", True):
        from app.pipeline.title_fx import TitleFX, model
        titles = [TitleFX.model_validate(item) for item in plan["title_fx"]]
        if len(titles)>5:
            raise ValueError("Choose at most five titles.")
        if any(item.start >= effective_duration for item in titles):
            raise ValueError("A title starts after the edited video ends. Move it earlier.")
        if any(item.behind or item.background != "original" for item in titles):
            model()  # Check dependency before any encoding.
    effects = plan.get("sfx") if plan_layers.get("sfx") else None
    if plan_layers.get("broll") and len(plan.get("broll") or [])>24:
        raise ValueError("Choose up to 24 cutaways per clip.")
    if any(float(ev["at"]) >= raw_duration for ev in effects or []):
        raise ValueError("Move the sound effect inside the edited video.")
    
    os.makedirs(os.path.dirname(output_mp4_path), exist_ok=True)
    temp_render_path = output_mp4_path + f".tmp_{uuid.uuid4().hex[:6]}.mp4"

    # Crop details
    from app.pipeline.reframe import crop_expression
    crop_x = crop_expression(reframe_info, norm_segments)
    if reframe_info.get("path") and "crop_y" in reframe_info["path"][0]:
        reframe_info = dict(reframe_info, crop_y_expression=crop_expression(reframe_info, norm_segments, axis="y"))

    # Resolution target
    q_clean = str(video_quality or "1080p").lower().strip()
    scale_w, scale_h = output_dimensions(reframe_info, q_clean)
    sharpen_filter = None
    if q_clean in ("4k", "2160p", "uhd"):
        encoder_preset, crf, audio_bitrate = "medium", "18", "192k"
        sharpen_filter = "unsharp=5:5:0.45:5:5:0.0"
    elif q_clean in ("720p", "hd"):
        encoder_preset, crf, audio_bitrate = "ultrafast", "23", "128k"
    elif q_clean in ("best", "source", "original"):
        encoder_preset, crf, audio_bitrate = "fast", "18", "192k"
    else:
        encoder_preset, crf, audio_bitrate = "fast", "20", "160k"
        sharpen_filter = "unsharp=5:5:0.3:5:5:0.0"

    filter_chains = _scene_layout(reframe_info, scale_w, scale_h, crop_x, norm_segments,
                                  plan.get("framing_scenes") or [])
    if sharpen_filter:
        filter_chains.append(sharpen_filter)

    # Layer 3: Punch-in zooms from edit_plan (if enabled)
    protect_screen = reframe_info.get("fit") or reframe_info.get("screen") or reframe_info.get("wide_intervals") or any(
        scene["mode"] in ("fit", "screen") for scene in plan.get("framing_scenes") or [])
    if not protect_screen and plan_layers.get("zooms") and plan.get("zooms"):
        z_expr = _build_zoom_expr(edit_plan["zooms"], 1.0)
        if z_expr:
            filter_chains.append(
                f"scale=w='2*ceil(iw*({z_expr})/2)':h=-2:eval=frame,"
                f"crop={scale_w}:{scale_h}:(iw-ow)/2:(ih-oh)/2,setsar=1"
            )

    # Color filter chain (if set)
    color_expr = get_filter_ffmpeg_expr(color_filter_key)
    if color_expr:
        filter_chains.append(color_expr)

    if edit_plan and plan_layers.get("transitions", False):
        for event in (edit_plan.get("transitions") or [])[:32]:
            if event.get("type") not in ("flash", "dip"):
                continue
            color = "white" if event["type"] == "flash" else "black"
            at = max(0, float(event["at"]))
            duration = max(.05, min(2., float(event.get("duration") or .2)))
            for i, alpha in enumerate((.25, .65, .9, .65, .25)):
                start = at + duration * i / 5
                end = at + duration * (i+1) / 5
                filter_chains.append(
                    f"drawbox=t=fill:color={color}@{alpha}:enable='gte(t,{start:.4f})*lt(t,{end:.4f})'"
                )

    # Caption times are already divided by speed, while zoom events use source time.
    if abs(speed_val - 1.0) > 0.01:
        filter_chains.append(f"setpts={round(1.0 / speed_val, 6)}*PTS")

    # Layer 2: Burned ASS captions (deferred after B-roll if B-roll overlays are active)
    captions_enabled = plan_layers.get("captions", True)
    defer_ass = ass_subtitle_path if (design and captions_enabled and ass_subtitle_path
                                      and os.path.isfile(ass_subtitle_path)) else None
    captions_enabled = captions_enabled and not defer_ass
    has_active_broll = bool(
        edit_plan
        and plan_layers.get("broll", False)
        and any(b.get("filepath") and os.path.exists(str(b.get("filepath"))) for b in (edit_plan.get("broll") or []))
    )
    if captions_enabled and not has_active_broll and ass_subtitle_path and os.path.exists(ass_subtitle_path):
        escaped_ass_path = ass_subtitle_path.replace("\\", "/").replace(":", "\\:")
        fonts_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "assets", "fonts"))
        if os.path.isdir(fonts_dir):
            escaped_fonts_dir = fonts_dir.replace("\\", "/").replace(":", "\\:")
            filter_chains.append(f"subtitles='{escaped_ass_path}':fontsdir='{escaped_fonts_dir}'")
        else:
            filter_chains.append(f"subtitles='{escaped_ass_path}'")
    elif captions_enabled and not has_active_broll and ass_subtitle_path:
        logger.warning(f"Subtitle file not found at {ass_subtitle_path}, rendering without burned subtitles.")



    vf_arg = ",".join(filter_chains)
    media_info = probe_media_info(source_video_path)
    has_audio = media_info.get("has_audio", True) and not voice_path

    clean_audio_on = bool(plan_layers.get("clean_audio", False)) if edit_plan else False
    audio_filters = []
    if has_audio and abs(speed_val - 1.0) > 0.01:
        audio_filters.append(_build_atempo_expr(speed_val))
    if has_audio and clean_audio_on:
        audio_filters.append("highpass=f=80,loudnorm=I=-14:TP=-1.5:LRA=11")

    if len(norm_segments) <= 1:
        seg_start, seg_end = norm_segments[0]
        seg_dur = round(seg_end - seg_start, 3)
        cmd = [
            "ffmpeg", "-y",
            "-ss", str(seg_start),
            "-t", str(seg_dur),
            "-i", source_video_path,
            "-vf", vf_arg,
        ]
        if audio_filters:
            cmd.extend(["-af", ",".join(audio_filters)])
    else:
        # Multi-segment cut & concat (e.g., user cut out a middle section on the timeline)
        # Fast-seek near first segment start so long videos don't decode from 0s
        seek_base = round(max(0.0, norm_segments[0][0] - 2.0), 3) if norm_segments[0][0] > 3.0 else 0.0
        fc_parts = []
        concat_inputs = []
        for idx, (seg_s, seg_e) in enumerate(norm_segments):
            rel_s = round(max(0.0, seg_s - seek_base), 3)
            rel_e = round(max(rel_s + 0.05, seg_e - seek_base), 3)
            fc_parts.append(f"[0:v]trim=start={rel_s}:end={rel_e},setpts=PTS-STARTPTS[v{idx}]")
            if has_audio:
                fc_parts.append(f"[0:a]atrim=start={rel_s}:end={rel_e},asetpts=PTS-STARTPTS[a{idx}]")
                concat_inputs.append(f"[v{idx}][a{idx}]")
            else:
                concat_inputs.append(f"[v{idx}]")

        n_segs = len(norm_segments)
        if has_audio:
            fc_parts.append(f"{''.join(concat_inputs)}concat=n={n_segs}:v=1:a=1[vcat][acat]")
        else:
            fc_parts.append(f"{''.join(concat_inputs)}concat=n={n_segs}:v=1:a=0[vcat]")

        fc_parts.append(f"[vcat]{vf_arg}[vout]")
        if has_audio:
            if audio_filters:
                fc_parts.append(f"[acat]{','.join(audio_filters)}[aout]")
            else:
                fc_parts.append("[acat]anull[aout]")

        filter_complex = ";".join(fc_parts)
        cmd = ["ffmpeg", "-y"]
        if seek_base > 0:
            cmd.extend(["-ss", str(seek_base)])
        cmd.extend([
            "-i", source_video_path,
            "-filter_complex", filter_complex,
            "-map", "[vout]",
        ])
        if has_audio:
            cmd.extend(["-map", "[aout]"])

    cmd.extend([
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        "-preset", encoder_preset,
        "-crf", crf,
    ])
    if has_audio:
        cmd.extend(["-c:a", "aac", "-b:a", audio_bitrate])
    else:
        cmd.append("-an")
    cmd.append(temp_render_path)

    logger.info(
        f"Running ffmpeg render command (speed={speed_val}x, quality={scale_w}x{scale_h}, "
        f"preset={encoder_preset}, crf={crf}) for {temp_render_path}"
    )
    from app.pipeline.base_cache import encode_base
    result = encode_base(cmd, source_video_path, base_cache if not captions_enabled or has_active_broll else None)

    if result.returncode != 0:
        logger.error(f"FFmpeg render error:\n{result.stderr}")
        if os.path.exists(temp_render_path):
            try:
                os.remove(temp_render_path)
            except Exception:
                pass
        raise RuntimeError(f"FFmpeg rendering failed: {result.stderr[:200]}")

    current_working_file = temp_render_path

    # Layer 4: Optional AI B-Roll overlays (with burned ASS captions on top)
    if has_active_broll and edit_plan:
        broll_output = output_mp4_path + f".broll_{uuid.uuid4().hex[:6]}.mp4"
        if _apply_broll_overlays(
            current_working_file,
            edit_plan.get("broll") or [],
            broll_output,
            scale_w=scale_w,
            scale_h=scale_h,
            speed_val=speed_val,
            encoder_preset=encoder_preset,
            crf=crf,
            ass_subtitle_path=ass_subtitle_path if captions_enabled else "",
        ):
            if os.path.exists(current_working_file):
                try:
                    os.remove(current_working_file)
                except Exception:
                    pass
            current_working_file = broll_output
        else:
            raise RuntimeError("Cutaway rendering failed. Disable B-roll and retry to retain captions.")

    # Keep audio atomic. Both silent sources and short replacement voices
    # receive a complete bed without clipping the last video frames.
    music_enabled = plan_layers.get("music", True) and bool(
        custom_music_path or music_preset not in ("none", "", None))
    if effects or music_enabled or voice_path:
        from app.pipeline.music import generate_music_track, mix_audio_layers
        from tempfile import TemporaryDirectory
        with TemporaryDirectory(dir=os.path.dirname(output_mp4_path)) as work:
            track = None
            mixed = os.path.join(work, "mix.mp4")
            try:
                if music_enabled:
                    track = generate_music_track(music_preset, effective_duration,
                                                 os.path.join(work, "bed.aac"),
                                                 music_volume, custom_music_path)
                    if not track:
                        raise RuntimeError("Selected music cannot be decoded.")
                mix_audio_layers(current_working_file, mixed, track, effects=effects,
                                 speed=speed_val, voice_path=voice_path)
                os.replace(mixed, current_working_file)
            except Exception:
                if os.path.exists(current_working_file):
                    os.remove(current_working_file)
                raise

    if titles or design:
        from app.pipeline.title_fx import composite
        title_path = output_mp4_path + f".title_{uuid.uuid4().hex[:8]}.mp4"
        try:
            options = dict(design=design, footage=source_video_path, duration=effective_duration,
                           subtitles=defer_ass) if design else {}
            composite(current_working_file, title_path, titles, **options)
        except Exception:
            if os.path.isfile(title_path):
                os.remove(title_path)
            raise
        finally:
            if os.path.isfile(current_working_file):
                os.remove(current_working_file)
        current_working_file = title_path

    # Optional: apply end-card promo thumbnail (blurred bg + pop-up + drop shadow) in last N seconds
    if end_card_thumbnail and os.path.exists(end_card_thumbnail):
        try:
            from app.pipeline.end_card import apply_end_card_promo
            current_working_file = apply_end_card_promo(
                current_working_file,
                end_card_thumbnail,
                promo_duration=float(end_card_duration or 5.0),
                canvas_w=scale_w,
                canvas_h=scale_h,
                encoder_preset=encoder_preset,
                crf=crf,
            )
        except Exception as ec_err:
            logger.warning(f"End-card promo skipped due to error: {ec_err}")

    # All render intermediates live on the destination volume.
    os.replace(current_working_file, output_mp4_path)

    return output_mp4_path
