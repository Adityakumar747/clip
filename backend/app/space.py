"""Workspace accounting and opt-in cleanup of expired, unreferenced cache files."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import time
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.workspace import paths, read_meta, root

router=APIRouter(prefix="/storage")
WEEK=7*86400


def stale(token,remove=False):
    meta,part,lock=paths(token)
    with lock:
        if (not part.is_file() or not meta.is_file() or part.is_symlink() or meta.is_symlink()
                or part.resolve().parent!=root()/".transfers"):
            return 0
        try:
            stat=part.stat()
            if max(stat.st_mtime,meta.stat().st_mtime)>time.time()-WEEK or read_meta(meta).get("result"):
                return 0
            if remove:
                part.unlink()
                meta.unlink(missing_ok=True)
            return stat.st_size
        except (OSError,ValueError,AttributeError):
            return 0


def _review_refs(base):
    path = base / "reviews.db"
    if not path.is_file() or path.is_symlink():
        return {}
    try:
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
            rows = db.execute("""SELECT s.id,s.job,s.clip,s.expires,s.revoked,
                EXISTS(SELECT 1 FROM approval_gates WHERE share=s.id),
                EXISTS(SELECT 1 FROM notes WHERE share=s.id AND decision='Approved')
                FROM shares s""")
            return {sid: (job,clip,expires,revoked,required,approved)
                    for sid,job,clip,expires,revoked,required,approved in rows}
    except sqlite3.Error:
        return {}  # Unknown references are always protected.


def _cache_file(base,path,stat,refs):
    """Only exact, generated cache paths can be offered. Client sends opaque IDs."""
    relative = path.relative_to(base)
    if len(relative.parts)!=2 or path.resolve()!=path or stat.st_nlink!=1:
        return None
    group,name = relative.parts
    job = group
    blocked = []
    if group=="review_media" and re.fullmatch(r"[a-f0-9]{32}\.mp4",name):
        kind = "Review copy"
        ref = refs.get(path.stem)
        if not ref:
            job = None
            blocked.append("Unknown review reference")
        else:
            job,clip,expires,revoked,required,approved = ref
            if required or approved:
                blocked.append("Approval record")
            if not revoked and expires>time.time():
                blocked.append("Active invitation")
    elif re.fullmatch(r"[a-f0-9]{8}",job) and (
            re.fullmatch(r"clip_\d+\.mp4\.tmp_[a-f0-9]{6}\.mp4",name)
            or re.fullmatch(r"all_clips_"+job+r"\.zip\.[a-f0-9]{32}",name)
            or name=="editor.mp4"):
        kind = "Preview cache" if name=="editor.mp4" else "Interrupted export"
        try:
            meta = path.parent / "job.json"
            data = json.loads(meta.read_text(encoding="utf-8-sig"))
            if meta.is_symlink() or data.get("status") not in {"done","error","cancelled"}:
                blocked.append("Project in use")
            if name in json.dumps(data):
                blocked.append("Project reference")
            if name=="editor.mp4":
                source = Path(data.get("_source_path") or path.parent/"source.mp4")
                if not source.is_file() or source.stat().st_mtime_ns<=stat.st_mtime_ns:
                    blocked.append("Needed for playback")
        except (OSError,ValueError,AttributeError,TypeError):
            blocked.append("Cannot verify project")
    else:
        return None
    if stat.st_mtime>time.time()-WEEK:
        blocked.append("Less than 7 days old")
    token=hashlib.sha256(f"{relative}:{stat.st_ino}:{stat.st_mtime_ns}:{stat.st_size}".encode()).hexdigest()
    return dict(id=token,project=job,name=name,kind=kind,bytes=stat.st_size,protected_by=blocked)


@router.get("")
def report():
    return _scan()


def _scan(remove=frozenset()):
    base=root()
    totals={}
    jobs={}
    old={}
    caches=[]
    renders={}
    recovered=0
    refs=_review_refs(base)
    for where,dirs,files in os.walk(base,followlinks=False):
        here=Path(where)
        dirs[:]=[d for d in dirs if not (here/d).is_symlink() and not getattr(here/d,"is_junction",lambda:False)()]
        for filename in files:
            path=here/filename
            try:
                if path.is_symlink():
                    continue
                stat=path.stat()
                size=stat.st_size
                entry=_cache_file(base,path,stat,refs)
                if entry:
                    if entry["id"] in remove and not entry["protected_by"] and path.stat()==stat:
                        path.unlink()
                        recovered+=size
                        continue
                    caches.append(entry)
            except OSError:
                continue
            group=path.relative_to(base).parts[0]
            if re.fullmatch("[0-9a-f]{8}",group):
                jobs[group]=jobs.get(group,0)+size
                if here==base/group and re.fullmatch(r"clip_\d+\.mp4",filename):
                    renders[group]=renders.get(group,0)+size
                key=("Previous versions" if here.name=="history" else "Archives" if path.suffix==".zip" else
                     "Rendered clips" if filename.startswith("clip_") else "Sources and project data")
            elif group==".transfers":
                key="Transfers"
                if re.fullmatch("[a-f0-9]{64}\\.part",filename):
                    amount=stale(path.stem)
                    if amount:
                        old[path.stem]=amount
            else:
                if entry and entry["project"]:
                    job=entry["project"]
                    jobs[job]=jobs.get(job,0)+size
                key={"uploaded_videos":"Imports and story masters","stories":"Storyboards","broll_cache":"Cutaways",
                     "review_media":"Review copies","uploaded_music":"Music"}.get(group,"Other workspace data")
            totals[key]=totals.get(key,0)+size
    # Allow for staged output, previous versions, replacement ZIP and a reserve.
    headroom={job:3*amount+64*1024**2 for job,amount in renders.items()}
    return dict(total=sum(totals.values()),free=shutil.disk_usage(base).free,groups=totals,
                projects=jobs,stale=old,cache=caches,headroom=headroom,recovered=recovered)


class Cleanup(BaseModel):
    ids:list[str]=Field(min_length=1,max_length=1000)
    confirm:bool=Field(default=False,strict=True)


@router.post("/cleanup")
def cleanup(body:Cleanup):
    if not body.confirm or any(not re.fullmatch("[0-9a-f]{64}",i) for i in body.ids):
        raise HTTPException(422,"Confirm the list of expired transfers first.")
    targets=set(body.ids)
    amount=sum(stale(key,True) for key in targets)
    return {"recovered":amount+_scan(targets)["recovered"]}
