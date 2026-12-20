"""Index only the opening a cutaway will actually show. No network or ASR."""
from collections import Counter
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from app.pipeline.object_search import ObjectSearch
from app.pipeline.visual_search import _colors


def _subjects(observations):
    # Require temporal corroboration for weaker detections, reject one-frame blips.
    result = {}
    for label in sorted({label for frame in observations for label in frame}):
        scores = [frame.get(label, 0) for frame in observations]
        peak = max(scores)
        if peak >= .72 or (peak >= .55 and sum(s >= .4 for s in scores) >= 2):
            result[label] = peak
    return result


def _actions(observations, objects, motion):
    cues = []
    if motion >= .035:
        cues.append("motion")
        if "keyboard" in objects:
            cues.append("typing")
        if "person" in objects and {"bicycle", "motorcycle"} & objects.keys():
            cues.append("riding")
    else:
        cues.append("steady")
    for label in ("laptop","bottle","handbag","backpack","cell phone","keyboard","cup","book","suitcase"):
        if label in objects:
            cues.append("product")
            if len(observations)>=4 and all(label not in f for f in observations[:2]) and all(
                    label in f for f in observations[-2:]):
                cues.append("reveal")
            break
    return cues


def inspect_clip(path):
    p = Path(path)
    st = p.stat()
    return _index(str(p), st.st_size, st.st_mtime_ns)


@lru_cache(maxsize=96)
def _index(path, size, timestamp):
    capture = cv2.VideoCapture(path)
    detector = ObjectSearch()
    observations, clarity, movement = [], [], []
    palette = Counter()
    previous = None
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        if not 1 <= fps <= 240:
            fps = 30
        stride = max(1,round(fps*.32))
        for n in range(round(2.4*fps)):
            if not capture.grab():
                break
            if n%stride:
                continue
            ok, frame = capture.retrieve()
            if not ok:
                break
            thumb = cv2.resize(frame,(160,90),interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(thumb,cv2.COLOR_BGR2GRAY)
            palette.update(_colors(thumb,gray))
            observations.append(detector.detect(frame) or {})
            sharpness = float(cv2.Laplacian(gray,cv2.CV_64F).var())
            clarity.append(min(1.,sharpness/180)*min(1.,float(gray.std())/26))
            if previous is not None:
                movement.append(float((cv2.absdiff(previous,gray)>24).mean()))
            previous = gray
    finally:
        capture.release()
    if not observations:
        raise ValueError("No readable video frames")
    objects = _subjects(observations)
    motion = round(float(np.median(movement)),3) if movement else 0.
    actions = _actions(observations,objects,motion)
    colors = [color for color,count in palette.most_common(3) if count>=len(observations)*.5]
    labels = sorted(objects,key=objects.get,reverse=True)
    return dict(objects=objects,actions=actions,colors=colors,motion=motion,
                quality=round(float(np.median(clarity)),3),samples=len(observations),
                tags=", ".join(labels+actions+colors)[:260])
