import cv2
import numpy as np
import logging
import os

logger = logging.getLogger(__name__)

# Absolute path to bundled cascade file (downloaded to backend root)
_CASCADE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "haarcascade_frontalface_default.xml")

def _mouth_motion(previous, current):
    """Measure local mouth movement, discounting motion shared with the upper face."""
    delta = cv2.absdiff(previous, current)
    lips = float(delta[29:42, 11:37].mean())
    head = float(delta[12:27, 8:40].mean())
    return max(0., lips - head)


def _track_faces(gray, faces, tracks, speaker, now, current):
    """Associate nearby faces across frames, requiring sustained evidence to switch."""
    live = [t for t in tracks if now - t["last"] <= .8]
    available = list(live)
    visible = []
    for x, y, w, h, *weights in sorted(faces, key=lambda f: -int(f[2]) * int(f[3])):
        cx, cy = x + w/2, y + h/2
        patch = cv2.resize(gray[y:y+h, x:x+w], (48, 48))
        distance = lambda t: abs(t["x"]-cx) + abs(t["y"]-cy)
        track = min(available, key=distance, default=None)
        if track is None or distance(track) > .8 * w:
            track = {"score": 0.0, "moving": 0}
            live.append(track)
        else:
            available = [other for other in available if other is not track]
            motion = _mouth_motion(track["patch"], patch)
            track["score"] = .62*track["score"] + .38*motion
            track["moving"] = track["moving"]+1 if motion > 3 else 0
        # Haar's final-stage weight is a margin, not a probability.
        track.update(x=cx, y=cy, patch=patch, last=now, weight=float(weights[0]) if weights else 3.)
        visible.append(track)
    if not visible:
        return live, current if current and now - current["last"] < 1 else None
    if not speaker:
        return live, visible[0]
    best = max(visible, key=lambda t: t["score"])
    if current and now - current["last"] < .45 and best["score"] < current["score"] * 1.25 + 2:
        return live, current
    return live, best


def _speaker_choice(tracks, previous, current, labels, speakers, now, has_turns):
    """Prefer verified speaker associations within the shot, fit when evidence conflicts."""
    visible = [v for v in tracks if v["last"] == now and v["weight"] >= 1.]
    if not visible or len(labels) > 1:
        return current, True
    if has_turns and not labels:
        if any(previous is v for v in visible):
            return previous, False
        return current, len(visible) > 1
    label = next(iter(labels), None)
    if label is not None and label in speakers:
        known = speakers[label]
        if any(known is v for v in visible):
            return known, False
        # The known speaker left the shot. Do not follow a listener's laughter.
        return current, True
    ranked = sorted(visible, key=lambda v: -v["score"])
    best = ranked[0]
    second = ranked[1]["score"] if len(ranked) > 1 else 0.
    strong = best["score"] > second * 1.4 + 2 and best["moving"] >= 2
    if label is not None and any(best is v for v in speakers.values()):
        return current, True
    if strong:
        if label is not None:
            speakers[label] = best
        return best, False
    if len(visible) == 1 and len(tracks) == 1 and label is None:
        return best, False
    return current, True


def compute_smart_reframe_path(video_path: str, start_time: float, end_time: float,
                               target_aspect: float = 9/16, active_speaker: bool = False,
                               speech_segments=None) -> dict:
    """Combine visible mouth motion, shot boundaries and transcribed speech turns.

    For an ambiguous two-person shot keep a safe, full view. A cut discards
    the previous face association instead of panning across unrelated shots.
    """
    cap = cv2.VideoCapture(video_path)
    try:
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080
        result = _center_crop_fallback(width, height, target_aspect)
        vertical = height - result["crop_h"] > width - result["crop_w"]
        dimension = height if vertical else width
        extent = result["crop_h" if vertical else "crop_w"]
        margin = dimension - extent
        if margin <= 2:
            return result
        if not cap.isOpened():
            if active_speaker:
                result["wide_intervals"] = [[start_time,end_time]]
            return result
        xml = _CASCADE_PATH if os.path.isfile(_CASCADE_PATH) else os.path.join(
            cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        detector = cv2.CascadeClassifier(xml)
        if detector.empty():
            if active_speaker:
                result["wide_intervals"] = [[start_time,end_time]]
            return result
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        step = max(1, round(fps / 5))
        cap.set(cv2.CAP_PROP_POS_MSEC, start_time * 1000)
        scale = min(1., 576/max(width,height))
        size = max(1, round(width*scale)), max(1, round(height*scale))
        tracks, current, center = [], None, None
        reference = None
        speakers = {}
        uncertain = []
        # Segment speaker IDs are optional. Word timestamps keep silent head
        # movements from causing a switch even on non-diarized transcripts.
        turns = []
        for segment in speech_segments or []:
            for word in segment.get("words") or [segment]:
                a = float(word.get("start", segment["start"]))
                b = float(word.get("end", segment["end"]))
                if a <= end_time and b >= start_time:
                    turns.append((a-.12, b+.12, word.get("speaker",segment.get("speaker"))))
        turns.sort(key=lambda v:v[0])
        first = 0
        for frame in range(max(1, round((end_time - start_time) * fps))):
            if not cap.grab():
                break
            if frame % step:
                continue
            ok, image = cap.retrieve()
            if not ok:
                break
            thumb = cv2.resize(image, size)
            gray = cv2.cvtColor(thumb, cv2.COLOR_BGR2GRAY)
            boxes, _, weights = detector.detectMultiScale3(
                gray, scaleFactor=1.12, minNeighbors=5, minSize=(26, 26), outputRejectLevels=True)
            faces = [(*box, weight) for box,weight in zip(boxes,np.asarray(weights).ravel())]
            now = start_time + frame/fps
            shot = cv2.resize(gray, (32,18))
            if reference is not None and cv2.absdiff(shot,reference).mean()>42:
                tracks, current, center, speakers = [], None, None, {}
            reference = shot
            while first<len(turns) and turns[first][1]<now:
                first += 1
            labels = set()
            j = first
            while j<len(turns) and turns[j][0]<=now:
                if turns[j][1]>=now:
                    labels.add(turns[j][2])
                j += 1
            previous = current
            tracks, current = _track_faces(gray, faces, tracks, active_speaker, now, current)
            if active_speaker:
                current, wide = _speaker_choice(tracks,previous,current,labels,speakers,now,bool(turns))
                if wide:
                    if uncertain and now-uncertain[-1][1]<.35:
                        uncertain[-1][1] = now+step/fps
                    else:
                        uncertain.append([now, now+step/fps])
            target = float(current["y" if vertical else "x"] / size[int(vertical)] * dimension) if current else dimension / 2
            if center is None or abs(center-target) > dimension * .22:
                center = target
            elif abs(center-target) > dimension * .015:
                center += .42 * (target-center)
            offset = int(max(0, min(margin, center - extent/2))) // 2 * 2
            result["path"].append({"time": round(now, 3), "crop_x": 0, "crop_y": offset}
                                  if vertical else {"time": round(now, 3), "crop_x": offset})
        if active_speaker:
            result["wide_intervals"] = [[a,min(b,end_time)] for a,b in uncertain]
            if not result["path"]:
                result["wide_intervals"] = [[start_time,end_time]]
        if result["path"]:
            result["crop_x"] = result["path"][0]["crop_x"]
        return result
    except cv2.error:
        logger.warning("Face tracking unavailable. Falling back to safe framing.")
        if active_speaker:
            result["wide_intervals"] = [[start_time,end_time]]
        return result
    finally:
        cap.release()


def crop_expression(reframe, keeps, axis="x"):
    """Remap absolute samples through cuts, then interpolate moves in the FFmpeg crop filter."""
    path = reframe.get("path") or []
    coordinate = "crop_" + axis
    if not path or "time" not in path[0] or coordinate not in path[0]:
        return str(reframe.get(coordinate,0))
    extent = reframe["crop_w" if axis=="x" else "crop_h"]
    times = np.array([p["time"] for p in path])
    positions = np.array([p[coordinate] for p in path])
    points = []
    elapsed = 0.
    for start, end in keeps:
        points.append((elapsed, round(float(np.interp(start, times, positions)))))
        points.extend((elapsed + p["time"] - start, p[coordinate]) for p in path if start < p["time"] < end)
        elapsed += end - start
        points.append((elapsed, round(float(np.interp(end, times, positions)))))
    # Bound filter expression length on Windows even when editing a long recording.
    samples = points[::max(1, (len(points)+139)//140)]
    if samples[-1] != points[-1]:
        samples.append(points[-1])
    parts = [str(samples[0][1])]
    last = samples[0][1]
    for (start, _), (end, x) in zip(samples, samples[1:]):
        if abs(x-last) < max(2, extent*.015):
            continue
        delta = x-last
        if end-start < .01 or abs(delta) > extent*.6:
            parts.append(f"{delta:+d}*gte(t,{end:.3f})")
        else:
            parts.append(f"{delta:+d}*clip((t-{start:.3f})/{end-start:.3f},0,1)")
        last = x
    return "".join(parts)


def get_center_crop(video_path: str, target_aspect: float = 9/16) -> dict:
    """Calculates target center crop coordinates for a given video file."""
    return get_manual_crop(video_path, offset_x=0.5, target_aspect=target_aspect)


def get_manual_crop(video_path: str, offset_x: float = 0.5, target_aspect: float = 9/16) -> dict:
    """Calculates target crop coordinates at a normalized horizontal offset (0.0=left, 0.5=center, 1.0=right)."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        cap.release()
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
        "source_w": width,
        "source_h": height,
        "path": []
    }


