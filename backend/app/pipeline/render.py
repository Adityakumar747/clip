import os
import uuid
import json
import shutil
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
        terms.append(f"if(between(t,{zs},{ze}),{delta},0)")
    if not terms:
        return ""
    return "1+" + "+".join(terms)


def _mix_sfx_into_video(video_path: str, sfx_events: List[dict], output_path: str, speed_val: float = 1.0) -> bool:
    """Mixes timed SFX hits from sfx_library into the rendered clip without re-encoding video."""
    if not sfx_events:
        return False
    from app.pipeline.sfx_library import ensure_sfx_assets
    sfx_map = ensure_sfx_assets()

    inputs = ["-i", video_path]
    filter_parts = []
    mix_labels = ["[0:a]"]
    valid_idx = 1

    for ev in sfx_events[:12]:
        s_type = str(ev.get("type") or "whoosh").lower()
        wav_path = sfx_map.get(s_type) or sfx_map.get("whoosh")
        if not wav_path or not os.path.exists(wav_path):
            continue
        at_ms = max(0, int(round((float(ev.get("at", 0.0)) / speed_val) * 1000)))
        vol = max(0.05, min(1.0, float(ev.get("volume", 0.32))))
        inputs.extend(["-i", wav_path])
        filter_parts.append(f"[{valid_idx}:a]volume={vol},adelay={at_ms}|{at_ms}[sfx{valid_idx}]")
        mix_labels.append(f"[sfx{valid_idx}]")
        valid_idx += 1

    if valid_idx == 1:
        return False

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={valid_idx}:duration=first:dropout_transition=2:normalize=0[aout]"
    )
    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "160k",
        output_path,
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        logger.warning(f"SFX mixing failed: {res.stderr[:200]}")
        return False
    return os.path.exists(output_path)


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
        ev for ev in (broll_events or [])[:4]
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
        be = round(max(bs + 0.5, float(ev.get("end", bs + 2.0))) / speed_val, 3)
        dur = round(be - bs, 3)
        layout = str(ev.get("layout") or "card").lower()
        inputs.extend(["-stream_loop", "-1", "-t", str(dur), "-i", str(ev["filepath"])])

        b_label = f"[b{idx}]"
        out_label = f"[v{idx}]"
        if layout == "fullscreen":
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
) -> str:
    """
    Renders clip using ffmpeg:
    1. Cuts source video between start_time and end_time (or concatenates keep_segments for middle cuts).
    2. Crops to 9:16 vertical ratio using crop parameters.
    3. Scales to target vertical resolution (4K: 2160x3840, 1080p: 1080x1920, 720p: 720x1280).
    4. Applies color filter preset.
    5. Burns in ASS captions (pre-timed to match keep_segments and speed).
    6. Applies video & audio speed filter (setpts & atempo) if speed != 1.0.
    7. Optionally mixes background music matched to new duration.
    8. Outputs high-quality MP4 atomically to avoid locked-file corruption.
    """
    norm_segments = normalize_keep_segments(keep_segments, start_time, end_time)
    raw_duration = round(sum(e - s for s, e in norm_segments), 3)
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

    # Layer 3: Punch-in zooms from edit_plan (if enabled)
    plan_layers = (edit_plan or {}).get("layers") or {}
    if edit_plan and plan_layers.get("zooms", False) and edit_plan.get("zooms"):
        z_expr = _build_zoom_expr(edit_plan["zooms"], speed_val)
        if z_expr:
            filter_chains.append(
                f"crop=w='iw/({z_expr})':h='ih/({z_expr})':x='(iw-ow)/2':y='(ih-oh)/2',scale={scale_w}:{scale_h}:flags=lanczos"
            )

    # Color filter chain (if set)
    color_expr = get_filter_ffmpeg_expr(color_filter_key)
    if color_expr:
        filter_chains.append(color_expr)

    # Layer 2: Burned ASS captions (deferred after B-roll if B-roll overlays are active)
    captions_enabled = plan_layers.get("captions", True) if edit_plan else True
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
    else:
        logger.warning(f"Subtitle file not found at {ass_subtitle_path}, rendering without burned subtitles.")

    # Video speed filter (setpts)
    if abs(speed_val - 1.0) > 0.01:
        filter_chains.append(f"setpts={round(1.0 / speed_val, 6)}*PTS")

    vf_arg = ",".join(filter_chains)
    media_info = probe_media_info(source_video_path)
    has_audio = media_info.get("has_audio", True)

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

    # Layer 6: Optional auto SFX mixing from edit_plan
    if has_audio and edit_plan and plan_layers.get("sfx", False) and edit_plan.get("sfx"):
        sfx_output = output_mp4_path + f".sfx_{uuid.uuid4().hex[:6]}.mp4"
        if _mix_sfx_into_video(current_working_file, edit_plan["sfx"], sfx_output, speed_val=speed_val):
            if os.path.exists(current_working_file):
                try:
                    os.remove(current_working_file)
                except Exception:
                    pass
            current_working_file = sfx_output

    # Layer 7: Optional background music
    music_enabled = plan_layers.get("music", True) if edit_plan else True
    if music_enabled and ((music_preset and music_preset != "none") or custom_music_path):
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
