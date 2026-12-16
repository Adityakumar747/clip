import os
import uuid
import shutil
import logging
import subprocess
from typing import Optional
from PIL import Image, ImageDraw, ImageFilter

logger = logging.getLogger(__name__)


def generate_promo_card_png(
    thumbnail_path: str,
    output_png_path: str,
    canvas_w: int = 1080,
    canvas_h: int = 1920,
) -> Optional[str]:
    """
    Creates a crisp RGBA PNG card from the user's thumbnail image with:
    - Smooth antialiased rounded corners
    - Subtle light rim border
    - Soft multi-layer Gaussian drop shadow
    Returns output_png_path on success, or None if thumbnail is invalid.
    """
    if not thumbnail_path or not os.path.exists(thumbnail_path):
        return None

    try:
        img = Image.open(thumbnail_path).convert("RGBA")
        src_w, src_h = img.size
        if src_w <= 0 or src_h <= 0:
            return None

        # Target card width ~82% of vertical frame width
        card_w = max(240, int(round(canvas_w * 0.82)))
        aspect = src_h / float(src_w)
        card_h = int(round(card_w * aspect))

        # Clamp height for very tall/square thumbnails so it fits comfortably
        max_card_h = int(round(canvas_h * 0.52))
        if card_h > max_card_h:
            card_h = max_card_h
            card_w = max(200, int(round(card_h / aspect)))

        # Make dimensions even
        card_w = (card_w // 2) * 2
        card_h = (card_h // 2) * 2

        thumb_resized = img.resize((card_w, card_h), Image.Resampling.LANCZOS)

        # Antialiased rounded corner mask (4x supersampling)
        radius = max(14, int(round(card_w * 0.032)))
        scale_ss = 4
        mask_hi = Image.new("L", (card_w * scale_ss, card_h * scale_ss), 0)
        draw_hi = ImageDraw.Draw(mask_hi)
        draw_hi.rounded_rectangle(
            [0, 0, card_w * scale_ss - 1, card_h * scale_ss - 1],
            radius=radius * scale_ss,
            fill=255,
        )
        mask = mask_hi.resize((card_w, card_h), Image.Resampling.LANCZOS)

        rounded_thumb = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
        rounded_thumb.paste(thumb_resized, (0, 0), mask)

        # Subtle crisp glass rim border around the card
        border_w = max(2, int(round(canvas_w * 0.003)))
        rim = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
        rim_draw = ImageDraw.Draw(rim)
        rim_draw.rounded_rectangle(
            [border_w // 2, border_w // 2, card_w - 1 - border_w // 2, card_h - 1 - border_w // 2],
            radius=radius,
            outline=(255, 255, 255, 165),
            width=border_w,
        )
        rounded_thumb = Image.alpha_composite(rounded_thumb, rim)

        # Padded shadow canvas for soft drop shadow
        blur_rad = max(14, int(round(canvas_w * 0.032)))
        offset_y = max(8, int(round(canvas_w * 0.018)))
        pad = blur_rad * 2 + offset_y
        total_w = ((card_w + pad * 2) // 2) * 2
        total_h = ((card_h + pad * 2) // 2) * 2

        shadow_layer = Image.new("RGBA", (total_w, total_h), (0, 0, 0, 0))
        s_draw = ImageDraw.Draw(shadow_layer)
        s_draw.rounded_rectangle(
            [pad, pad + offset_y, pad + card_w, pad + offset_y + card_h],
            radius=radius,
            fill=(0, 0, 0, 210),
        )
        shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=blur_rad))

        # Tight subtle ambient shadow closer to card
        tight_shadow = Image.new("RGBA", (total_w, total_h), (0, 0, 0, 0))
        t_draw = ImageDraw.Draw(tight_shadow)
        t_draw.rounded_rectangle(
            [pad, pad + max(3, offset_y // 3), pad + card_w, pad + max(3, offset_y // 3) + card_h],
            radius=radius,
            fill=(0, 0, 0, 140),
        )
        tight_shadow = tight_shadow.filter(ImageFilter.GaussianBlur(radius=max(6, blur_rad // 3)))

        composed = Image.alpha_composite(shadow_layer, tight_shadow)
        composed.paste(rounded_thumb, (pad, pad), rounded_thumb)

        os.makedirs(os.path.dirname(os.path.abspath(output_png_path)), exist_ok=True)
        composed.save(output_png_path, "PNG")
        return output_png_path
    except Exception as e:
        logger.warning(f"Failed to generate promo card PNG from {thumbnail_path}: {e}")
        return None


def apply_end_card_promo(
    video_path: str,
    thumbnail_path: str,
    promo_duration: float = 5.0,
    canvas_w: int = 1080,
    canvas_h: int = 1920,
    encoder_preset: str = "fast",
    crf: str = "20",
) -> str:
    """
    Overlays a smooth pop-up thumbnail card with drop shadow onto a smoothly blurred
    background during the final `promo_duration` seconds of `video_path` (in-place atomic update).
    """
    if not thumbnail_path or not os.path.exists(thumbnail_path) or not os.path.exists(video_path):
        return video_path

    # Probe exact video duration
    total_dur = 0.0
    has_audio = True
    try:
        import json
        probe = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", video_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if probe.returncode == 0 and probe.stdout:
            info = json.loads(probe.stdout)
            total_dur = float(info.get("format", {}).get("duration") or 0.0)
            streams = info.get("streams") or []
            has_audio = any(s.get("codec_type") == "audio" for s in streams)
            for s in streams:
                if s.get("codec_type") == "video" and s.get("width") and s.get("height"):
                    canvas_w = int(s["width"])
                    canvas_h = int(s["height"])
                    break
    except Exception as pe:
        logger.warning(f"ffprobe failed during end_card: {pe}")

    if total_dur < 2.0:
        logger.info("Clip shorter than 2s; skipping end-card promo.")
        return video_path

    # Use requested promo_duration (default 5s), safely bounded for short clips
    eff_promo = min(float(promo_duration or 5.0), total_dur - 1.0 if total_dur >= 6.0 else total_dur * 0.45)
    eff_promo = round(max(1.2, eff_promo), 3)
    promo_start = round(max(0.0, total_dur - eff_promo), 3)
    anim_dur = round(min(0.40, eff_promo * 0.35), 3)
    slide_px = max(24, int(round(canvas_h * 0.032)))

    card_png = video_path + f".card_{uuid.uuid4().hex[:6]}.png"
    out_tmp = video_path + f".promo_{uuid.uuid4().hex[:6]}.mp4"

    if not generate_promo_card_png(thumbnail_path, card_png, canvas_w=canvas_w, canvas_h=canvas_h):
        return video_path

    try:
        # Smoothly transition background to subtle ~10% dark tint + ultra-light softness (background remains clearly visible)
        # and pop-up the card lower (65% height) with smooth scale+slide+fade
        filter_complex = (
            f"[0:v]split[vraw][vforblur];"
            f"[vforblur]gblur=sigma=1.2,drawbox=x=0:y=0:w=iw:h=ih:color=black@0.10:t=fill,format=yuva420p,"
            f"fade=t=in:st={promo_start}:d={anim_dur}:alpha=1[vblur];"
            f"[vraw][vblur]overlay=0:0:enable='gte(t,{promo_start})'[vbg];"
            f"[1:v]format=rgba,fade=t=in:st=0:d={anim_dur}:alpha=1,"
            f"scale=w='trunc(iw*(0.76+0.24*(1-pow(1-min(1,t/{anim_dur}),3)))/2)*2':h=-2:eval=frame:flags=bilinear,"
            f"setpts=PTS-STARTPTS+{promo_start}/TB[ov];"
            f"[vbg][ov]overlay=x='(W-w)/2':y='H*0.65-h/2+{slide_px}*pow(1-min(1,max(0,t-{promo_start})/{anim_dur}),3)':"
            f"enable='gte(t,{promo_start})':eof_action=pass[vout]"
        )

        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-loop", "1", "-t", str(eff_promo + 0.2), "-i", card_png,
            "-filter_complex", filter_complex,
            "-map", "[vout]",
        ]
        if has_audio:
            cmd.extend(["-map", "0:a", "-c:a", "copy"])
        else:
            cmd.append("-an")

        cmd.extend([
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            "-preset", encoder_preset,
            "-crf", crf,
            out_tmp,
        ])

        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode != 0:
            logger.error(f"End-card FFmpeg error: {res.stderr[-400:]}")
            return video_path

        try:
            os.replace(out_tmp, video_path)
        except Exception:
            shutil.copy2(out_tmp, video_path)
            os.remove(out_tmp)
        return video_path
    finally:
        for tmp_f in (card_png, out_tmp):
            if os.path.exists(tmp_f):
                try:
                    os.remove(tmp_f)
                except Exception:
                    pass

