"""Onset and tempo estimation on the actual music bed, in output seconds."""
import re
import subprocess
from pathlib import Path
from functools import lru_cache
import numpy as np
from app.config import settings

BED = Path(__file__).resolve().parents[2] / "assets/music/lofihiphop.ogg"


def music_file(name):
    if not name or name == "none":
        return None
    if name == "studio_lofi":
        return str(BED)
    directory = (Path(settings.STORAGE_DIR) / "uploaded_music").resolve()
    if not re.fullmatch(r"[a-f0-9]{8}_[^/\\:]+\.(wav|mp3|m4a|ogg|aac)", name, re.I):
        raise ValueError("Choose an uploaded audio file")
    path = (directory / name).resolve()
    if path.parent != directory or not path.is_file():
        raise ValueError("Music file unavailable. Upload again.")
    return str(path)


@lru_cache(maxsize=32)
def beat_grid(path, seconds):
    if not path:
        return ()
    data = subprocess.run(["ffmpeg","-v","error","-stream_loop","-1","-i",path,
                           "-t",str(min(seconds,600)),"-vn","-ac","1","-ar","8000","-f","f32le","-"],
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=45)
    samples = np.frombuffer(data.stdout,np.float32)
    if samples.size < 8000:
        return ()
    frames = np.lib.stride_tricks.sliding_window_view(samples,256)[::80]
    window = np.hanning(256)
    flux = []
    prev = np.zeros(129)
    for i in range(0,len(frames),500):
        spec = np.log1p(np.abs(np.fft.rfft(frames[i:i+500]*window)))
        flux.extend(np.maximum(0,np.diff(spec,axis=0,prepend=prev[None])).sum(axis=1))
        prev = spec[-1]
    env = np.array(flux)
    env[0] = 0
    env = np.maximum(0,env-np.percentile(env,70))
    if env.max() < .2:
        return ()
    peaks = np.where((env[1:-1]>=env[:-2]) & (env[1:-1]>env[2:]) &
                     (env[1:-1]>np.percentile(env,87)))[0]+1
    if len(peaks)<3:
        return ()
    period = max(range(33,86),key=lambda n: env[n:] @ env[:-n])
    phase = max(range(period),key=lambda i: env[i::period].sum())
    beats = []
    for i in range(phase,len(env),period):
        a,b = max(0,i-8),min(len(env),i+9)
        k = a+int(env[a:b].argmax())
        if env[k]>0:
            beats.append(round(k*.01+.016,3))
    return tuple(beats)


def snap(value, beats, tolerance=.18):
    at = min(beats,key=lambda t:abs(value-t),default=value)
    return at if abs(at-value)<=tolerance else value


def sync(plan, path, speed, duration):
    beats = beat_grid(path, max(5,int(duration)+2))
    plan["beat_count"] = len(beats)
    if not beats:
        return
    for key in ("zooms","sfx","broll"):
        for event in plan.get(key,[]):
            prop = "at" if key=="sfx" else "start"
            aligned = snap(event[prop]/speed,beats,.12 if key=="sfx" else .18)
            if aligned < duration and aligned * speed < event.get("end",duration*speed)-.05:
                event[prop] = round(aligned*speed,3)
    for title in plan.get("title_fx",[]):
        if title.get("auto_text"):
            title["start"] = min(duration-.1,snap(title["start"],beats))
    if plan["layers"].get("zooms") and not plan["zooms"]:
        last = -5
        for beat in beats:
            if beat-last>=5 and .4<beat<duration-1.1:
                plan["zooms"].append({"id":f"beat_{len(plan['zooms'])}","start":beat*speed,
                    "end":(beat+.85)*speed,"style":"punch","scale":1.075,"trigger":"Beat"})
                last = beat
                if len(plan["zooms"])>=12:
                    break
