import cv2
import numpy as np
import logging
import os

logger = logging.getLogger(__name__)

# Absolute path to bundled cascade file (downloaded to backend root)
_CASCADE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "haarcascade_frontalface_default.xml")

def compute_smart_reframe_path(video_path: str, start_time: float, end_time: float, target_aspect: float = 9/16) -> dict:
    """
    Computes smoothed crop coordinates for 9:16 vertical reframing.
    Uses OpenCV face detection with ~1s moving average smoothing.
    Falls back to center crop if face detection unavailable.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        logger.error(f"Cannot open video: {video_path}")
        return _center_crop_fallback(1920, 1080, target_aspect)

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    crop_h = height
    crop_w = int(crop_h * target_aspect)
    if crop_w > width:
        crop_w = width
        crop_h = int(crop_w / target_aspect)

    # Ensure even dimensions for ffmpeg compatibility
    crop_w = (crop_w // 2) * 2
    crop_h = (crop_h // 2) * 2

    # Load cascade from bundled path
    face_cascade = None
    if os.path.exists(_CASCADE_PATH):
        cascade = cv2.CascadeClassifier(_CASCADE_PATH)
        if not cascade.empty():
            face_cascade = cascade
            logger.info("Face cascade loaded successfully.")
        else:
            logger.warning(f"Cascade file loaded but empty: {_CASCADE_PATH}")
    else:
        logger.warning(f"Cascade file not found at: {_CASCADE_PATH}. Using center crop.")

    start_frame = int(start_time * fps)
    end_frame = int(end_time * fps)
    sample_interval = max(1, int(fps / 5))  # ~5fps sampling

    raw_centers = []
    last_known_center_x = width / 2.0

    for f_idx in range(start_frame, end_frame + 1, sample_interval):
        cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
        ret, frame = cap.read()
        if not ret:
            break
        detected_x = None
        if face_cascade is not None:
            try:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
                if len(faces) > 0:
                    largest = max(faces, key=lambda f: f[2] * f[3])
                    fx, fy, fw, fh = largest
                    detected_x = fx + fw / 2.0
            except Exception as e:
                logger.warning(f"Face detection error: {e}")
        if detected_x is not None:
            last_known_center_x = detected_x
        raw_centers.append(last_known_center_x)

    cap.release()

    if not raw_centers:
        return _center_crop_fallback(width, height, target_aspect)

    window = min(5, len(raw_centers))
    smoothed = np.convolve(raw_centers, np.ones(window) / window, mode='same')
    half_w = crop_w / 2.0
    crop_path = []
    for cx in smoothed:
        cx_clamped = max(half_w, min(width - half_w, cx))
        cx_val = int(cx_clamped - half_w)
        cx_even = (cx_val // 2) * 2
        cy_even = (((height - crop_h) // 2) // 2) * 2
        crop_path.append({
            "crop_x": max(0, min(width - crop_w, cx_even)),
            "crop_y": max(0, min(height - crop_h, cy_even)),
            "crop_w": crop_w,
            "crop_h": crop_h
        })

    avg_x = int(np.mean([p["crop_x"] for p in crop_path]))
    avg_y = int(np.mean([p["crop_y"] for p in crop_path]))
    
    avg_x_even = (max(0, min(width - crop_w, avg_x)) // 2) * 2
    avg_y_even = (max(0, min(height - crop_h, avg_y)) // 2) * 2

    return {
        "crop_x": avg_x_even,
        "crop_y": avg_y_even,
        "crop_w": crop_w,
        "crop_h": crop_h,
        "path": crop_path
    }

def get_center_crop(video_path: str, target_aspect: float = 9/16) -> dict:
    """Calculates 9:16 center crop coordinates for a given video file."""
    return get_manual_crop(video_path, offset_x=0.5, target_aspect=target_aspect)


def get_manual_crop(video_path: str, offset_x: float = 0.5, target_aspect: float = 9/16) -> dict:
    """Calculates 9:16 crop coordinates at a normalized horizontal offset (0.0=left, 0.5=center, 1.0=right)."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return _center_crop_fallback(1920, 1080, target_aspect, offset_x=offset_x)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080
    cap.release()
    return _center_crop_fallback(width, height, target_aspect, offset_x=offset_x)


def _center_crop_fallback(width: int, height: int, target_aspect: float, offset_x: float = 0.5) -> dict:
    crop_h = height
    crop_w = int(crop_h * target_aspect)
    if crop_w > width:
        crop_w = width
        crop_h = int(crop_w / target_aspect)
    crop_w = (crop_w // 2) * 2
    crop_h = (crop_h // 2) * 2

    ratio = max(0.0, min(1.0, float(offset_x)))
    max_x = max(0, width - crop_w)
    crop_x = (int(round(max_x * ratio)) // 2) * 2
    crop_y = (((height - crop_h) // 2) // 2) * 2

    return {
        "crop_x": max(0, min(max_x, crop_x)),
        "crop_y": max(0, crop_y),
        "crop_w": crop_w,
        "crop_h": crop_h,
        "path": []
    }


