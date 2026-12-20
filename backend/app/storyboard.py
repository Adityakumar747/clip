"""Non-destructive multi-take assemblies. Only already-imported local files are eligible."""
import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.workspace import root, uploaded, inspect_video, whisper_ready
from app.privacy import local_scope

router=APIRouter(prefix="/stories")
_pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix="clipstudio-story")
_lock=threading.RLock()
_SESSION=uuid.uuid4().hex


class NewStory(BaseModel):
    name:str=Field(default="New story",max_length=120)
    assets:list[str]=Field(min_length=2,max_length=30)
    style:Literal["interview","tutorial","launch","montage"]="interview"
    analyze:bool=True
    brief:str=Field(default="",max_length=450)


class Shot(BaseModel):
    asset:str
    start:float=Field(ge=0,allow_inf_nan=False)
    end:float=Field(gt=0,allow_inf_nan=False)
    role:Literal["Hook","Context","Proof","Result","CTA","Take","Cutaway"]="Take"
    transition:Literal["cut","fade","white","blur"]="cut"
    enabled:bool=True
    sound:bool=True
    locked:bool=False
    label:str=Field(default="",max_length=240)


class Change(BaseModel):
    version:int=Field(ge=1)
    shots:list[Shot]=Field(min_length=1,max_length=60)


class Version(BaseModel):
    version:int=Field(ge=1)


def folder(key):
    if not re.fullmatch("[a-f0-9]{16}",key):
        raise HTTPException(404,"Unknown storyboard.")
    return root()/"stories"/key


def _write(board):
    with _lock:
        base=folder(board["id"])
        base.mkdir(exist_ok=True,parents=True)
        board["session"]=_SESSION
        board["updated"]=int(time.time()*1000)
        tmp=base/"current.tmp"
        tmp.write_text(json.dumps(board,ensure_ascii=False),encoding="utf8")
        for attempt in range(6):
            try:
                os.replace(tmp,base/"current.json")
                break
            except PermissionError:
                if attempt==5:
                    raise
                time.sleep(.025*(attempt+1))


@router.get("")
def list_boards():
    summaries=[]
    for path in (root()/"stories").glob("*/current.json"):
        if path.is_symlink() or path.parent.is_symlink():
            continue
        try:
            with _lock:
                board=read(path.parent.name)
            summaries.append({k:board[k] for k in ("id","name","updated","status","version","style")})
        except (ValueError,KeyError,OSError):
            continue
    return sorted(summaries,key=lambda r:r["updated"],reverse=True)[:100]


@router.get("/{key}")
def read(key:str):
    path=folder(key)/"current.json"
    if not path.is_file():
        raise HTTPException(404,"Storyboard not found.")
    with _lock:
        board=json.loads(path.read_text(encoding="utf8"))
        if board.get("session")!=_SESSION and board["status"] in ("analyzing","rendering"):
            board.update(status="error",progress="Interrupted. Retry to continue with these files.")
        return board


def _path(name):
    return Path(uploaded(name).path)


def _speech(path):
    from app.pipeline.transcriber import get_whisper_model
    stat=path.stat()
    stamp=hashlib.sha256(f"{path.name}/{stat.st_size}/{stat.st_mtime_ns}/{os.getenv('LOCAL_WHISPER_MODEL','small')}".encode()).hexdigest()
    cache=root()/"stories"/(stamp+".json")
    if cache.is_file():
        return json.loads(cache.read_text(encoding="utf8"))
    with local_scope(True):
        result,_=get_whisper_model().transcribe(str(path),word_timestamps=True,
            beam_size=2,vad_filter=True,condition_on_previous_text=False)
        words=[dict(word=w.word.strip(),start=round(w.start,3),end=round(w.end,3))
               for line in result for w in line.words or [] if w.word.strip()]
    cache.write_text(json.dumps(words,ensure_ascii=False),encoding="utf8")
    return words


def classify(text,style):
    text=text.casefold()
    if re.search(r"\b(subscribe|comment|follow|like and|share this|save this)\b|कमेंट|फॉलो",text):
        return "CTA"
    if re.search(r"^(how |why |what |never |stop |kyun |kaise |क्यों|कैसे)|\?",text[:100]):
        return "Hook"
    if re.search(r"\b(finally|result|solution|therefore|in short|isliye)\b|नतीजा|इसलिए",text):
        return "Result"
    if re.search(r"\b(example|watch|demo|proof|step|dekho)\b|देखो|उदाहरण",text):
        return "Proof"
    return "Context" if text else "Take"


def _plan(board,analyze):
    try:
        ready=analyze and whisper_ready()
        if analyze and not ready:
            board["notice"]="Local Whisper is missing. Kept the file order and original sound."
        shots=[]
        repeats=set()
        for i,(name,info) in enumerate(board["assets"].items()):
            board["progress"]=f"Reading take {i+1} of {len(board['assets'])}"
            _write(board)
            words=[]
            if ready and info["has_audio"]:
                try:
                    words=_speech(_path(name))
                except Exception:
                    board["notice"]="Some speech could not be read. Check unlabelled takes."
            text=" ".join(w["word"] for w in words)
            info["words"]=words
            role=classify(text,board["style"])
            start,end=0,info["duration"]
            if words and analyze and board["style"]!="montage":
                start=max(0,words[0]["start"]-.14)
                end=min(end,words[-1]["end"]+.22)
                if end-start<.4:
                    start,end=0,info["duration"]
            repeat=len(words)>=6 and text.casefold() in repeats
            repeats.add(text.casefold())
            if not words and not info["has_audio"]:
                role="Cutaway"
            transition={"interview":"cut","tutorial":"cut","launch":"white","montage":"fade"}[board["style"]]
            label=("Repeated take · " if repeat else "")+(text[:180] or name[9:])
            shot=Shot(asset=name,start=round(start,3),end=round(end,3),role=role,transition=transition,
                      enabled=not repeat,label=label).model_dump()
            shots.append(shot)
        # Only reorder complete takes. A user can undo this as one change.
        original=list(shots)
        if analyze and board["style"]!="montage":
            order=(["Hook","Result","Context","Take","Proof","Cutaway","CTA"] if board["style"]=="launch"
                   else ["Hook","Context","Take","Proof","Cutaway","Result","CTA"])
            if board["style"]=="tutorial":
                order=["Hook","Context","Proof","Take","Cutaway","Result","CTA"]
            shots.sort(key=lambda s:order.index(s["role"]))
        if original!=shots:
            board["history"]=[original]
        board.update(status="ready",progress="Review the story order",shots=shots)
    except Exception as exc:
        board.update(status="error",progress="Could not inspect a take. Re-import the original files.",error=type(exc).__name__)
    _write(board)


@router.post("")
def create(body:NewStory):
    if len(set(body.assets))!=len(body.assets):
        raise HTTPException(422,"Select each take once. Duplicate it later on the timeline.")
    assets={name:inspect_video(_path(name)) for name in body.assets}
    if any(x["duration"]<.25 for x in assets.values()):
        raise HTTPException(422,"Each take must contain at least a quarter second of video.")
    board=dict(id=uuid.uuid4().hex[:16],name=body.name.strip() or "New story",brief=body.brief,
               style=body.style,analyze=body.analyze,assets=assets,status="analyzing",progress="Preparing takes",version=1,
               shots=[],history=[],result=None)
    _write(board)
    _pool.submit(_plan,board,body.analyze)
    return {"id":board["id"]}


def _check(key,version):
    board=read(key)
    if board["version"]!=version:
        raise HTTPException(409,"A newer edit is available. Reload this storyboard.")
    if board["status"] in ("analyzing","rendering"):
        raise HTTPException(409,"Wait for the current operation to finish.")
    return board


@router.post("/{key}/retry")
def retry(key:str,body:Version):
    with _lock:
        board=_check(key,body.version)
        if board["status"]!="error":
            raise HTTPException(409,"Only interrupted or failed tasks can be retried.")
        if board.get("shots"):
            return render(key,body)
        board.update(status="analyzing",progress="Reading takes")
        _write(board)
        _pool.submit(_plan,board,board.get("analyze",True))
        return {"status":"analyzing"}


def validate_shots(board,shots):
    if not any(s["enabled"] for s in shots):
        raise HTTPException(422,"Enable at least one take.")
    for s in shots:
        item=board["assets"].get(s["asset"])
        if not item or s["end"]>item["duration"]+.002 or s["end"]-s["start"]<.24:
            raise HTTPException(422,"Each shot needs a valid range of at least 0.24 seconds.")
        for boundary in (s["start"],s["end"]):
            if any(w["start"]+.015<boundary<w["end"]-.015 for w in item.get("words",[])):
                raise HTTPException(422,"A trim falls inside a word. Move it to a word boundary.")
    for i,old in enumerate(board["shots"]):
        if old["locked"] and (i>=len(shots) or {**shots[i],"locked":True}!=old):
            raise HTTPException(409,"Unlock the take in its own edit before changing or moving it.")


@router.put("/{key}")
def save(key:str,body:Change):
    with _lock:
        board=_check(key,body.version)
        shots=[s.model_dump() for s in body.shots]
        validate_shots(board,shots)
        if shots!=board["shots"]:
            board["history"]=(board["history"]+[board["shots"]])[-20:]
            board.pop("timeline",None)
            board.update(shots=shots,version=board["version"]+1,result=None,status="ready",progress="Saved")
            _write(board)
        return board


@router.post("/{key}/undo")
def undo(key:str,body:Version):
    with _lock:
        board=_check(key,body.version)
        if not board["history"]:
            raise HTTPException(409,"No earlier version.")
        board.pop("timeline",None)
        board.update(shots=board["history"].pop(),version=board["version"]+1,result=None,status="ready",progress="Restored")
        _write(board)
        return board


def _ff(args,cwd):
    proc=subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-y",*args],cwd=cwd,
                        stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=3600)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode(errors="replace")[-350:])


def _render(board):
    import logging
    key=board["id"]
    try:
        timeline=[]
        active=[s for s in board["shots"] if s["enabled"]]
        with tempfile.TemporaryDirectory(dir=folder(key)) as temp:
            base=Path(temp)
            for i,s in enumerate(active):
                board["progress"]=f"Composing shot {i+1} of {len(active)}"
                _write(board)
                duration=round((s["end"]-s["start"])*30)/30
                source=_path(s["asset"])
                args=["-ss",str(s["start"]),"-protocol_whitelist","file","-i",str(source)]
                sound=s["sound"] and board["assets"][s["asset"]]["has_audio"]
                if not sound:
                    args+=["-f","lavfi","-i","anullsrc=r=48000:cl=stereo"]
                vf="fps=30,scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=0x141416,setsar=1,format=yuv420p"
                if i and s["transition"]!="cut":
                    if s["transition"]=="blur":
                        vf+=",gblur=sigma=9:enable='lt(t,.09)'"
                    else:
                        color="white" if s["transition"]=="white" else "black"
                        vf+=",fade=t=in:st=0:d=0.14:color="+color
                af=f"aresample=48000,apad,atrim=duration={duration},afade=t=in:d=0.03,afade=t=out:st={duration-.03}:d=0.03"
                _ff([*args,"-t",str(duration),"-map","0:v:0","-map","0:a:0" if sound else "1:a:0",
                     "-vf",vf,"-af",af,"-c:v","libx264","-preset","veryfast","-crf","18","-threads","4",
                     "-c:a","pcm_s16le","-ar","48000","-ac","2",f"{i}.mkv"],temp)
                timeline.append(dict(**s,offset=round(sum(x["duration"] for x in timeline),5),duration=duration))
            (base/"takes.txt").write_text("".join(f"file '{i}.mkv'\n" for i in range(len(active))),encoding="ascii")
            _ff(["-f","concat","-safe","1","-i","takes.txt","-c:v","copy","-c:a","aac","-b:a","192k",
                 "-movflags","+faststart","master.mp4"],temp)
            info=inspect_video(base/"master.mp4")
            if abs(info["duration"]-sum(x["duration"] for x in timeline))>.12:
                raise ValueError("Assembly duration mismatch")
            dest=root()/"uploaded_videos"/(uuid.uuid4().hex[:8]+"_story.mp4")
            os.replace(base/"master.mp4",dest)
            result=dict(**info,filename=dest.name,video_path=str(dest),size_bytes=dest.stat().st_size)
            board.update(status="done",progress="Ready for Auto Edit",timeline=timeline,result=result)
            (folder(key)/f"v{board['version']}.json").write_text(json.dumps({"timeline":timeline,"result":result}),encoding="utf8")
    except Exception as exc:
        logging.getLogger(__name__).warning("Story render failed: %s",exc)
        board.update(status="error",progress="Could not assemble these ranges. Check the source files, time ranges and free space.")
    _write(board)


@router.post("/{key}/render")
def render(key:str,body:Version):
    with _lock:
        board=_check(key,body.version)
        validate_shots(board,board["shots"])
        if board.get("result") and Path(board["result"]["video_path"]).is_file():
            return {"status":"done"}
        board.update(status="rendering",progress="Preparing master")
        _write(board)
        _pool.submit(_render,board)
        return {"status":"rendering"}
