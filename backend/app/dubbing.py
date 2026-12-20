"""Timed, on-device voiceovers rebuilt from source, with matching captions."""
from pathlib import Path
from typing import Literal
from tempfile import TemporaryDirectory
import os
import re
import subprocess
import time
from copy import deepcopy

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.pipeline.render import probe_media_info
from app.voice import installed, narrate_cues, voice_info

router = APIRouter()


class Line(BaseModel):
    start: float = Field(ge=0,allow_inf_nan=False)
    end: float = Field(gt=0,allow_inf_nan=False)
    text: str = Field(min_length=1,max_length=6000)
    speaker: Literal["A","B"] = "A"
    language: Literal["hi","en"] | None = None


class Dub(BaseModel):
    language: Literal["hi","en"]
    text: str = Field(default="", max_length=6000)
    lines: list[Line] = Field(default_factory=list,max_length=48)
    burn: bool = True
    music: bool = True
    sfx: bool = True
    allow_existing_text: bool | None = None


def _media(jid, index):
    from app import queue, studio
    src = studio.current(jid,index)
    job = queue.get_job(jid) or {}
    clip = queue._lookup(job.get("clips"), index)
    usable = bool(clip and clip.get("edit_plan") and queue.get_job_source_path(jid))
    return src, job, clip, usable


def _time(s):
    ms = round(s*1000)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"


def _seconds(s):
    h,m,t = s.replace(",",".").split(":")
    return int(h)*3600+int(m)*60+float(t)


def _phrases(path):
    lines = []
    if not path.exists():
        return lines
    for block in re.split(r"\n\s*\n",path.read_text(encoding="utf-8-sig").strip()):
        cells = block.splitlines()
        if len(cells)<3 or "-->" not in cells[1]:
            continue
        try:
            a,b = (_seconds(v.strip()) for v in cells[1].split("-->"))
        except ValueError:
            continue
        text = " ".join(cells[2:]).strip()
        if not text or a>=b:
            continue
        if lines and a-lines[-1]["end"]<.8 and (a<lines[-1]["end"] or
                (b-lines[-1]["start"]<=8 and lines[-1]["text"][-1] not in ".?!।")):
            lines[-1]["text"] += " "+text
            lines[-1]["end"] = max(lines[-1]["end"],b)
        else:
            lines.append(dict(start=a,end=b,text=text,speaker="A"))
    return lines


@router.get("/projects/{jid}/{index}/dub-lines")
def dub_lines(jid: str, index: int):
    video, _, clip, usable = _media(jid,index)
    duration = probe_media_info(str(video))["duration"]
    lines = _phrases(video.with_suffix(".srt"))
    plan = (clip or {}).get("edit_plan") or {}
    layers = plan.get("layers") or {}
    return dict(duration=duration,can_recompose=usable,lines=lines if len(lines)<=48 else [],
                voices=voice_info(),
                music=bool(usable and layers.get("music",True) and
                           (clip.get("custom_music_path") or clip.get("music_preset") not in (None,"","none"))),
                sfx=bool(usable and layers.get("sfx",True) and plan.get("sfx")))


def _run(args):
    done = subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-y",*args],capture_output=True)
    if done.returncode:
        raise HTTPException(422,"Could not mix this voiceover. Check the timing and installed voices.")


def _captions(text):
    """Respect sentence boundaries and keep longer captions readable."""
    words = text.translate(str.maketrans("", "", "{}\\<>")).split()
    group = []
    for word in words:
        group.append(word)
        if word.endswith((".", "!", "?", "।")) or len(group) == 6:
            yield " ".join(group)
            group = []
    if group:
        yield " ".join(group)


def _synthesize(folder, language, lines, duration):
    """Render short speech windows independently. Keep pauses in place."""
    voice = folder/"voice.wav"
    args = ["-f","lavfi","-i",f"anullsrc=r=24000:cl=mono:d={duration}"]
    filters = []
    labels = ["[0:a]"]
    subtitles = []
    warnings = set()
    for i,line in enumerate(lines,1):
        src = folder/f"say{i}.wav"
        lang = line.language or language
        fallback = line.speaker == "B" and not installed(lang, "B")
        if fallback:
            label = "English" if lang == "en" else "Hindi"
            warnings.add(f"{label} voice B is missing. This copy uses a lower pitch of A.")
        captions = list(_captions(line.text))
        if not captions or any(not any(c.isalnum() for c in cue) for cue in captions):
            raise HTTPException(422,f"Enter words for line {i}.")
        try:
            ends = narrate_cues(captions,lang,src,"A" if fallback else line.speaker)
        except ValueError as exc:
            raise HTTPException(422,f"Check the text on line {i}.") from exc
        except (RuntimeError,ImportError,OSError) as exc:
            raise HTTPException(503,"Install Piper and the selected local voice model first.") from exc
        spoken = ends[-1]
        slot = min(duration,line.end)-line.start
        pitch = .88 if fallback else 1.
        tempo = max(1.,spoken/slot)/pitch
        if tempo*pitch>1.65:
            raise HTTPException(422,f"Line {i} needs at least {spoken/1.65:.2f} seconds. Shorten the script or extend its ending.")
        args.extend(["-i",str(src)])
        lower = "asetrate=21120,aresample=24000," if fallback else ""
        filters.append(f"[{i}:a]aresample=24000,{lower}atempo={tempo:.6f},"
                       f"apad,atrim=duration={slot:.5f},adelay={round(line.start*1000)}:all=1[s{i}]")
        labels.append(f"[s{i}]")
        a = line.start
        for content, end in zip(captions, ends):
            b = line.start+min(slot,end/(tempo*pitch))
            subtitles.append(f"{len(subtitles)+1}\n{_time(a)} --> {_time(b)}\n{content}\n")
            a = b
    filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0[out]")
    _run([*args,"-filter_complex",";".join(filters),"-map","[out]","-c:a","pcm_s16le",str(voice)])
    srt = folder/"captions.srt"
    srt.write_text("\n".join(subtitles),encoding="utf8")
    return voice, srt, warnings


@router.post("/projects/{jid}/{index}/dub")
def dub(jid: str, index: int, body: Dub):
    from app.queue import render_clean_copy
    video, job, clip, usable = _media(jid,index)
    duration = probe_media_info(str(video))["duration"]
    if duration <= 0 or (not body.lines and not body.text.strip()):
        raise HTTPException(422,"Enter a voiceover script and choose a rendered clip.")
    # Legacy script-only clients have always allowed an audio-only replacement.
    if not usable and (body.allow_existing_text is False or (body.lines and not body.allow_existing_text)):
        raise HTTPException(409,"Original media unavailable. Confirm that existing text may remain on screen.")
    lines = body.lines or [Line(start=0,end=duration,text=body.text)]
    if sum(len(v.text) for v in lines)>6000:
        raise HTTPException(422,"Keep the combined voiceover under 6000 characters.")
    last = 0.
    for i,line in enumerate(lines,1):
        if not line.text.strip() or line.start<last or line.end>duration+.05 or min(line.end,duration)-line.start<.15:
            raise HTTPException(422,f"Check line {i}. Keep its speech within the video and clear of adjacent lines.")
        last = line.end
    history = video.parent/"history"
    history.mkdir(exist_ok=True)
    name = f"{index}_{time.time_ns()}_{body.language}"
    out = history/(name+".mp4")
    with TemporaryDirectory(dir=history) as tmp:
        folder = Path(tmp)
        voice, srt, warnings = _synthesize(folder,body.language,lines,duration)
        target = folder/"dub.mp4"
        try:
            if usable:
                copy = deepcopy(clip)
                layers = copy["edit_plan"].setdefault("layers",{})
                if not body.music:
                    layers["music"] = False
                if not body.sfx:
                    layers["sfx"] = False
                render_clean_copy(job,copy,target,voice_path=voice,subtitles_path=srt if body.burn else None)
            else:
                warnings.add("Original edit unavailable. Existing text remains on screen and the entire audio track was replaced.")
                _run(["-i",str(video),"-i",str(voice),"-map","0:v:0","-map","1:a:0",
                      "-c:v","copy","-c:a","aac","-movflags","+faststart",str(target)])
        except (ValueError,RuntimeError) as exc:
            raise HTTPException(422,str(exc)) from exc
        os.replace(target,out)
        os.replace(srt,out.with_suffix(".srt"))
    base = f"/api/projects/{jid}/history/{name}"
    return dict(url=base+".mp4",srt_url=base+".srt",warning=" ".join(sorted(warnings)) or None)


@router.post("/projects/{jid}/{index}/clean")
def clean(jid: str, index: int):
    from app.queue import render_clean_copy
    video,job,clip,usable = _media(jid,index)
    if not usable:
        raise HTTPException(409,"A clean master requires the original media and saved edit.")
    history = video.parent/"history"
    history.mkdir(exist_ok=True)
    name = f"{index}_{time.time_ns()}_clean.mp4"
    try:
        with TemporaryDirectory(dir=history) as tmp:
            master = render_clean_copy(job,clip,Path(tmp)/"clean.mp4")
            os.replace(master,history/name)
    except (ValueError,RuntimeError) as exc:
        raise HTTPException(422,str(exc)) from exc
    return dict(url=f"/api/projects/{jid}/history/{name}")
