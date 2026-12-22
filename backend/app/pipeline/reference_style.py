"""Local, bounded estimates of a reference's palette, title lane and edit rhythm."""
import math
from pathlib import Path
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.config import settings  # Adds the project's FFmpeg directory to PATH.


_SIZE = 216
_FPS = 3
_WINDOW = 8
_MAX_WINDOWS = 4


def _samples(path):
    if not path.is_file():
        raise ValueError("Reference file unavailable.")
    if path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp"):
        with Image.open(path) as image:
            if image.width * image.height > 32_000_000:
                raise ValueError("Choose a reference image under 32 megapixels.")
            thumb = ImageOps.exif_transpose(image).convert("RGB").resize((_SIZE, _SIZE))
            yield [np.array(thumb)]
        return
    # Disallow playlists and remote inputs. Never decode an entire long project.
    shared = ["-v","error","-protocol_whitelist","file","-format_whitelist","mov,matroska,avi"]
    probe = subprocess.run(["ffprobe",*shared,"-show_entries","format=duration",
                            "-of","default=nk=1:nw=1",str(path)],
                           capture_output=True,check=True,timeout=8)
    duration = float(probe.stdout.strip() or 0)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Reference has no duration.")
    n = min(_MAX_WINDOWS, max(1,math.ceil(duration/_WINDOW)))
    span = min(_WINDOW,duration/n)
    for start in np.linspace(0,duration-span,n):
        proc = subprocess.run(["ffmpeg","-nostdin",*shared,"-threads","2","-ss",f"{start:.4f}",
                               "-i",str(path),"-map","0:v:0","-t",f"{span:.4f}",
                               "-vf",f"fps={_FPS}:round=up,scale={_SIZE}:{_SIZE}:flags=area",
                               "-frames:v",str(_WINDOW*_FPS),"-pix_fmt","rgb24","-f","rawvideo","-"],
                              capture_output=True,timeout=15,check=True)
        if proc.stdout:
            yield np.frombuffer(proc.stdout,np.uint8).reshape(-1,_SIZE,_SIZE,3)


def _lane(gray):
    # High contrast, similarly sized connected components aligned in horizontal rows.
    gradient = cv2.morphologyEx(gray,cv2.MORPH_GRADIENT,np.ones((3,3),np.uint8))
    lines = cv2.morphologyEx((gradient>75).astype(np.uint8),cv2.MORPH_CLOSE,np.ones((2,7),np.uint8))
    score = np.zeros(2)
    for x,y,w,h,_ in cv2.connectedComponentsWithStats(lines)[2][1:]:
        if not (4<=h<=40 and w>=max(28,h*2.3)):
            continue
        region = gradient[y:y+h,x:x+w]>75
        density = region.mean()
        if .12<density<.93 and np.count_nonzero(np.diff(region,axis=1))/h>=5:
            center = y+h/2
            if center<_SIZE*.4 or center>_SIZE*.58:
                score[int(center>_SIZE*.5)] += w*math.sqrt(h)
    return score


def _hex(rgb):
    return "#"+"".join(f"{int(c):02x}" for c in rgb)


def _palette(frames):
    pixels = np.concatenate([f[::3,::3].reshape(-1,3) for f in frames])
    corners = np.concatenate([f[np.r_[0:22,194:216]][:,np.r_[0:22,194:216]].reshape(-1,3)
                              for f in frames])
    def dominant(region, weights=None):
        quant = region.astype(np.int32)//32
        ids = quant @ np.array([64,8,1])
        mode = np.bincount(ids,weights=weights).argmax()
        return np.median(region[ids==mode],axis=0)
    background = dominant(corners)
    light = background @ np.array([.213,.715,.072]) >= 136
    hsv = cv2.cvtColor(pixels.reshape(-1,1,3),cv2.COLOR_RGB2HSV)[:,0]
    distance = np.linalg.norm(pixels-background,axis=1)
    eligible = (hsv[:,1]>85)&(hsv[:,2]>85)&(distance>92)
    if eligible.sum()>=len(pixels)*.002:
        strength = hsv[eligible,1].astype(float)*hsv[eligible,2]
        accent = _hex(dominant(pixels[eligible],strength**1.4))
    else:
        accent = "#cf2048" if light else "#ffd34d"
    return accent,_hex(background),light


def _measure(groups):
    frames,intervals,motions = [],[],[]
    lanes = np.zeros(2)
    cuts = 0
    elapsed = 0.
    for group in groups:
        last_cut = -10
        prev = prev_hist = None
        for i,frame in enumerate(group):
            frames.append(frame)
            gray = cv2.cvtColor(frame,cv2.COLOR_RGB2GRAY)
            lanes += _lane(gray)
            hist = cv2.calcHist([frame],[0,1,2],None,[8,8,8],[0,256]*3)
            hist /= hist.sum()
            if prev is not None:
                elapsed += 1/_FPS
                delta = cv2.absdiff(gray,prev)
                change = cv2.compareHist(hist,prev_hist,cv2.HISTCMP_BHATTACHARYYA)
                motion = float((delta>32).mean())
                if i-last_cut>=2 and (change>.63 or (change>.39 and motion>.42)):
                    if last_cut>=0:
                        intervals.append((i-last_cut)/_FPS)
                    last_cut=i
                    cuts+=1
                else:
                    motions.append(motion)
            prev,prev_hist = gray,hist
    if not frames:
        raise ValueError("No readable reference frames.")
    accent,background,light = _palette(frames)
    density = cuts/max(elapsed,1)
    pace = (float(np.median(intervals)) if len(intervals)>=2 else
            elapsed/cuts if cuts else 2.8 if len(frames)==1 else min(5,max(2.8,elapsed)))
    energy = min(1.,.9*density+1.7*(float(np.median(motions)) if motions else 0))
    if len(frames)==1:
        energy = .4  # Neutral starting point until the user sets motion intensity.
    family = "punch" if energy>=.64 else "paper" if light else "noir"
    return dict(accent=accent,background=background,pace=round(max(1.2,min(5.,pace)),2),
                contrast="light" if light else "dark",
                type_position="upper" if lanes[0]>1.15*lanes[1]+70 else "lower",
                energy=round(energy,3),family=family,samples=len(frames),cuts=cuts)


def analyze(path):
    """Estimate style from a local file. Cut count applies only to sampled windows."""
    try:
        return _measure(_samples(Path(path).resolve()))
    except (OSError,subprocess.SubprocessError,Image.DecompressionBombError,cv2.error,ValueError) as exc:
        raise ValueError("Choose a readable reference image or video.") from exc
