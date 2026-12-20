"""Local workspace features with compare-and-swap drafts and resumable imports."""
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import threading
import time
import uuid
from contextlib import closing
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.config import settings

router = APIRouter()
CHUNK = 8 * 1024**2
VIDEO = {".mp4", ".mkv", ".webm", ".m4v", ".avi", ".mov"}
locks = [threading.Lock() for _ in range(64)]


def root():
    path = Path(settings.STORAGE_DIR).resolve()
    path.mkdir(exist_ok=True, parents=True)
    return path


def depth_ready():
    path = Path(settings.RVM_MODEL_PATH or Path(__file__).resolve().parents[1]/"models"/"rvm.onnx")
    return path.is_file() and path.stat().st_size > 1024


def whisper_ready():
    from app.config import whisper_model_name
    name = whisper_model_name()
    if (Path(name)/"model.bin").is_file():
        return True
    try:
        from huggingface_hub import try_to_load_from_cache
        return isinstance(try_to_load_from_cache("Systran/faster-whisper-"+name,"model.bin"),str)
    except (ImportError,ValueError,OSError):
        return False


@router.get("/capabilities")
def capabilities():
    return dict(rvm=depth_ready(), local_whisper=whisper_ready(), groq=bool(settings.GROQ_API_KEY),
                gemini=bool(settings.GEMINI_API_KEY), pexels=bool(settings.PEXELS_API_KEY),
                max_upload_mb=settings.MAX_UPLOAD_MB, free_bytes=shutil.disk_usage(root()).free)


class Draft(BaseModel):
    version: int = Field(ge=0)
    draft: dict


def draft_operation(key, version=None, draft=None):
    if not re.fullmatch(r"[\w.:-]{1,140}",key):
        raise HTTPException(422,"Invalid draft name.")
    data = json.dumps(draft,ensure_ascii=False,allow_nan=False)
    if len(data.encode())>8*1024**2:
        raise HTTPException(413,"Draft too large. Store media separately.")
    with closing(sqlite3.connect(root()/"drafts.db",timeout=10)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS drafts (key TEXT PRIMARY KEY, version INTEGER, data TEXT, updated REAL)")
        old = conn.execute("SELECT version,data FROM drafts WHERE key=?",(key,)).fetchone() or (0,"null")
        if version is None:
            return dict(version=old[0],draft=json.loads(old[1]))
        if version != old[0]:
            raise HTTPException(409,"A newer draft exists. Reload it or save your copy separately.")
        conn.execute("INSERT OR REPLACE INTO drafts VALUES (?,?,?,?)",(key,version+1,data,time.time()))
        return dict(version=version+1,draft=draft)


@router.get("/drafts/{key}")
def get_draft(key:str):
    return draft_operation(key)


@router.put("/drafts/{key}")
def put_draft(key:str,body:Draft):
    return draft_operation(key,body.version,body.draft)


@router.delete("/drafts/{key}")
def forget_draft(key:str,version:int):
    return draft_operation(key,version)


@router.api_route("/uploaded/{name}",methods=["GET","HEAD"])
def uploaded(name:str):
    folder = root()/"uploaded_videos"
    path = folder/name
    if (not re.fullmatch(r"[a-f0-9]{8}_[^/\\:]+",name) or path.suffix.lower() not in VIDEO
            or path.resolve().parent!=folder or not path.is_file() or path.is_symlink()):
        raise HTTPException(404,"Upload no longer available. Select the original video.")
    return FileResponse(path)


def inspect_video(path):
    proc = subprocess.run(["ffprobe","-v","error","-protocol_whitelist","file","-show_entries",
        "stream=codec_type,width,height:format=duration","-of","json",str(path)],capture_output=True,timeout=60)
    info = json.loads(proc.stdout or b"{}")
    streams = info.get("streams",[])
    video = next((s for s in streams if s.get("codec_type")=="video"),{})
    duration = float(info.get("format",{}).get("duration",0))
    if not video.get("width") or not 0<duration<math.inf:
        raise HTTPException(422,"Choose a playable video with a known duration.")
    return dict(duration=duration,width=video["width"],height=video["height"],
                has_audio=any(s.get("codec_type")=="audio" for s in streams))


class ImportRequest(BaseModel):
    filename: str = Field(min_length=1,max_length=255)
    size: int = Field(gt=0)
    hashes: list[str] = Field(min_length=1,max_length=8192)


def paths(token):
    if not re.fullmatch("[0-9a-f]{64}",token):
        raise HTTPException(404,"Invalid import.")
    folder = root()/".transfers"
    folder.mkdir(exist_ok=True)
    return folder/(token+".json"),folder/(token+".part"),locks[int(token[:2],16)%len(locks)]


def save_meta(path,data):
    temp=path.with_suffix(".pending")
    temp.write_text(json.dumps(data),encoding="utf8")
    os.replace(temp,path)


def read_meta(path):
    if not path.is_file():
        raise HTTPException(404,"Start the upload again.")
    return json.loads(path.read_text(encoding="utf8"))


@router.post("/transfers")
def start_transfer(body:ImportRequest):
    if body.size > settings.MAX_UPLOAD_MB*1024**2:
        raise HTTPException(413,f"Limit {settings.MAX_UPLOAD_MB} MB. Split the recording or raise MAX_UPLOAD_MB locally.")
    if (Path(body.filename).suffix.lower() not in VIDEO or re.search(r'[/\\:\x00-\x1f]',body.filename)
            or len(body.hashes)!=math.ceil(body.size/CHUNK)
            or not all(re.fullmatch("[0-9a-f]{64}",h) for h in body.hashes)):
        raise HTTPException(422,"Invalid video name or chunk list.")
    token=hashlib.sha256(body.model_dump_json().encode()).hexdigest()
    meta,part,lock=paths(token)
    with lock:
        state=read_meta(meta) if meta.is_file() else {}
        if state.get("result") and Path(state["result"]["video_path"]).is_file():
            return dict(id=token,offset=body.size,result=state["result"])
        offset=part.stat().st_size if part.is_file() else 0
        if offset!=body.size and offset%CHUNK:
            offset-=offset%CHUNK
            with part.open("rb+") as f:
                f.truncate(offset)
        if shutil.disk_usage(root()).free < body.size-offset+64*1024**2:
            raise HTTPException(507,"Not enough free space for this import.")
        save_meta(meta,body.model_dump())
        return dict(id=token,offset=offset)


def append_chunk(token,offset,data):
    meta,part,lock=paths(token)
    with lock:
        state=read_meta(meta)
        expected=part.stat().st_size if part.exists() else 0
        if state.get("result") or offset!=expected or offset>=state["size"]:
            raise HTTPException(409,"Upload changed. Select the file to resume.")
        if len(data)!=min(CHUNK,state["size"]-offset) or hashlib.sha256(data).hexdigest()!=state["hashes"][offset//CHUNK]:
            raise HTTPException(422,"Chunk failed integrity check. Retry the upload.")
        with part.open("ab") as f:
            f.write(data)
        return {"offset":offset+len(data)}


@router.put("/transfers/{token}")
async def put_chunk(token:str,offset:int,request:Request):
    data=bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>CHUNK:
            raise HTTPException(413,"Chunk too large.")
        data.extend(chunk)
    return await run_in_threadpool(append_chunk,token,offset,data)


@router.post("/transfers/{token}/finish")
def finish_transfer(token:str):
    meta,part,lock=paths(token)
    with lock:
        state=read_meta(meta)
        if state.get("result"):
            return state["result"]
        if not part.exists() or part.stat().st_size!=state["size"]:
            raise HTTPException(409,"Incomplete upload. Reselect this file to resume.")
        with part.open("rb") as stream:
            for i,digest in enumerate(state["hashes"]):
                if hashlib.sha256(stream.read(CHUNK)).hexdigest()!=digest:
                    with part.open("rb+") as f:
                        f.truncate(i*CHUNK)
                    raise HTTPException(409,"Corrupted chunk. Reselect the video to resume.")
        info=inspect_video(part)
        folder=root()/"uploaded_videos"
        folder.mkdir(exist_ok=True)
        dest=folder/(uuid.uuid4().hex[:8]+"_"+state["filename"][-100:])
        os.replace(part,dest)
        result=dict(**info,filename=dest.name,video_path=str(dest),size_bytes=state["size"])
        save_meta(meta,{"result":result})
        return result
