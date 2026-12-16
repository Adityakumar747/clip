import os
import cv2
import uuid
import subprocess
import logging
import numpy as np

logger = logging.getLogger(__name__)


def apply_depth_hook_text(
    video_path: str,
    hook_text: str,
    output_path: str,
    duration_sec: float = 2.5,
    text_color_bgr: tuple = (0, 255, 255),
) -> bool:
    """
    Moonshot-style 'Behind the Person' Depth Hook:
    Uses MediaPipe SelfieSegmentation to layer bold title text BEHIND the speaking subject
    during the first `duration_sec` seconds, then preserves the rest of the clip untouched.
    """
    if not hook_text or not os.path.exists(video_path):
        return False

    try:
        import mediapipe as mp
        selfie_seg = mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=1)
    except Exception as e:
        logger.warning(f"MediaPipe SelfieSegmentation unavailable for depth hook: {e}")
        return False

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return False

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    max_depth_frames = int(round(duration_sec * fps))

    temp_silent = output_path + f".silent_{uuid.uuid4().hex[:5]}.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(temp_silent, fourcc, fps, (w, h))

    words = hook_text.strip().upper().split()
    mid = max(1, len(words) // 2)
    line1 = " ".join(words[:mid]) if len(words) > 2 else hook_text.strip().upper()
    line2 = " ".join(words[mid:]) if len(words) > 2 else ""

    font = cv2.FONT_HERSHEY_DUPLEX
    font_scale = max(1.4, w / 520.0)
    thickness = max(3, int(w / 220))

    frame_idx = 0
    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            if frame_idx < max_depth_frames:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                res = selfie_seg.process(rgb)
                mask = (res.segmentation_mask > 0.55).astype(np.float32)
                mask_3c = np.repeat(mask[:, :, None], 3, axis=2)

                bg_with_text = frame.copy()
                y1 = int(h * 0.30)
                for l_idx, line in enumerate([l for l in (line1, line2) if l]):
                    (tw, th), _ = cv2.getTextSize(line, font, font_scale, thickness)
                    tx = max(20, (w - tw) // 2)
                    ty = y1 + l_idx * int(th * 1.35)
                    cv2.putText(bg_with_text, line, (tx, ty), font, font_scale, (0, 0, 0), thickness + 6, cv2.LINE_AA)
                    cv2.putText(bg_with_text, line, (tx, ty), font, font_scale, text_color_bgr, thickness, cv2.LINE_AA)

                composited = (frame * mask_3c + bg_with_text * (1.0 - mask_3c)).astype(np.uint8)
                writer.write(composited)
            else:
                writer.write(frame)

            frame_idx += 1
    finally:
        cap.release()
        writer.release()
        selfie_seg.close()

    # Re-encode with original audio stream
    cmd = [
        "ffmpeg", "-y",
        "-i", temp_silent,
        "-i", video_path,
        "-map", "0:v:0",
        "-map", "1:a?",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        "-crf", "20",
        "-c:a", "copy",
        output_path,
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        if os.path.exists(temp_silent):
            os.remove(temp_silent)
    except Exception:
        pass

    return res.returncode == 0 and os.path.exists(output_path)

