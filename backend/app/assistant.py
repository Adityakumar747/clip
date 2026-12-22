"""Narrow commands shared by the local editor and the stdio bridge."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.workspace import uploaded, root
from app.reference import ReferenceStyle
from app.pipeline.title_fx import TitleFX

router = APIRouter(prefix="/assistant")
PACKS = Path(__file__).resolve().parents[2]/"frontend/src/components/editPacks.json"


@router.get("/assets")
def assets():
    entries = []
    for item in (root()/"uploaded_videos").glob("*"):
        try:
            uploaded(item.name)
            entries.append(dict(asset=item.name, bytes=item.stat().st_size, updated=item.stat().st_mtime))
        except (HTTPException, OSError):
            continue
    return sorted(entries, key=lambda r:r["updated"], reverse=True)[:150]


@router.get("/templates")
def templates():
    return json.loads(PACKS.read_text(encoding="utf8"))


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset: str = Field(max_length=255)
    mode: Literal["clips","reel"]
    template: str
    creative_director: bool = False
    reference_style: ReferenceStyle | None = None
    topic: str = Field(default="",max_length=200)
    language: Literal["auto","en","hi","hinglish"] = "auto"
    count: int = Field(default=3,ge=1,le=20)


def design(template):
    pack = next((p for p in templates() if p["id"]==template),None)
    if not pack:
        raise HTTPException(422,"Choose a template ID from list_templates.")
    looks=json.loads((PACKS.parent.parent/"lib/titleLooks.json").read_text(encoding="utf8"))
    look=next(row["fx"] for row in looks if row["id"]==pack["look"])
    accent=dict(start=0,behind=False,stack=False,tilt=0,background="original")
    layers=[{**look,**(accent if i else {}),**layer,"auto_text":True,"face_safe":True}
            for i,layer in enumerate(pack["layers"])]
    return pack,layers


@router.post("/start")
def start(body:Start):
    from app.main import JobCreateRequest, submit_job
    pack,layers=design(body.template)
    source = body.asset if body.asset=="demo:creator" else str(uploaded(body.asset).path)
    return submit_job(JobCreateRequest(url=source, project_name=pack["name"]+" · "+body.asset[:110],
        edit_pack={"id":body.template,"cards":pack["cards"]},
        smart_edit=True,story_edit=True,auto_edit=body.mode=="reel",review_before_render=True,
        creative_director=body.creative_director,reference_style=body.reference_style,local_only=True,ai_provider="local",clip_count=body.count,topic=body.topic,language=body.language,
        title_fx=layers,subtitle_style=pack["caption"],template_color=pack["color"],template_chunk=pack["chunk"],
        edit_vibe=pack["vibe"],zoom_intensity=pack["zoom"],
        sfx_intensity="light" if body.creative_director and pack["sfx"]=="off" else pack["sfx"],
        broll_intensity="balanced" if body.creative_director and pack["roll"]=="off" else pack["roll"],
        color_filter=pack["grade"],framing=pack["framing"],auto_clean_audio=pack["clean"],
        music_file="studio_lofi" if pack["music"] else None,music_volume=pack["music"],beat_sync=bool(pack["music"])))


def revision(item):
    payload=json.dumps(item,sort_keys=True,default=str,ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()[:20]


def source_clip(job_id,index,candidate):
    from app.queue import get_job, _lookup
    if not re.fullmatch("[a-f0-9]{8}",job_id):
        raise HTTPException(404,"Unknown job.")
    job=get_job(job_id)
    if not job:
        raise HTTPException(404,"Unknown job.")
    candidate=candidate or job["status"]=="awaiting_review"
    item=_lookup(job.get("review_candidates" if candidate else "clips") or [],index)
    if not item:
        raise HTTPException(404,"Choose an existing clip index.")
    return job,item,candidate


@router.get("/{job_id}/{index}")
def timeline(job_id:str,index:int,candidate:bool=False):
    from app.queue import get_clip_editor_data
    job,item,candidate=source_clip(job_id,index,candidate)
    rev=revision(item)
    data=get_clip_editor_data(job_id,index,candidate)
    data.pop("waveform",None)
    data.update(revision=rev,can_render=bool(job["params"].get("local_only")))
    return data


class Timed(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
    start:float=Field(ge=0)
    end:float=Field(gt=0)


class Zoom(Timed):
    scale:float=Field(ge=1,le=1.6)
    style:Literal["smooth","punch"]="smooth"


class Roll(Timed):
    filename:str
    layout:Literal["fullscreen","split","card"]="fullscreen"


class Sound(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
    at:float=Field(ge=0)
    volume:float=Field(ge=0,le=1)
    type:Literal["pop","whoosh","hit"]


class Variant(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
    revision:str
    candidate:bool=False
    keep_segments:list[tuple[float,float]]|None=Field(default=None,min_length=1,max_length=200)
    speed:float|None=Field(default=None,ge=.5,le=2)
    title:str|None=Field(default=None,min_length=1,max_length=120)
    title_fx:list[TitleFX]|None=Field(default=None,max_length=5)
    aspect_ratio:Literal["9:16","4:5","1:1","16:9"]|None=None
    music_volume:float|None=Field(default=None,ge=0,le=.5)
    reframe_mode:Literal["auto","center","split","speaker","screen","fit"]|None=None
    layers:dict[Literal["titles","captions","sfx","zooms","broll","music","clean_audio"],bool]=Field(default_factory=dict)
    zooms:list[Zoom]|None=Field(default=None,max_length=30)
    sfx:list[Sound]|None=Field(default=None,max_length=30)
    broll:list[Roll]|None=Field(default=None,max_length=24)
    caption_corrections:dict[int,str]=Field(default_factory=dict,max_length=300)


def render_copy(job_id,index,body):
    from app.queue import render_single_candidate, get_clip_editor_data
    job,item,candidate=source_clip(job_id,index,body.candidate)
    if not job["params"].get("local_only"):
        raise HTTPException(409,"Assistant renders require a Local only project.")
    if revision(item)!=body.revision:
        raise HTTPException(409,"The timeline changed. Read it again.")
    data=get_clip_editor_data(job_id,index,candidate)
    plan=deepcopy(data["edit_plan"])
    locks={**(job["params"].get("locks") or {}),**(plan.get("locks") or {})}
    for name,changed in [("titles",body.title_fx is not None),("captions",body.caption_corrections),
                         ("music",body.music_volume is not None)]:
        if locks.get(name) and changed:
            raise HTTPException(409,f"The {name} layer is locked.")
    clip={k:deepcopy(v) for k,v in item.items() if not k.startswith("_") and k not in
          ("filepath","rendered_clip_url","download_url","rendered_updated_at","updated_at")}
    clip.update(body.model_dump(exclude_none=True,include={"title","speed","aspect_ratio","music_volume","reframe_mode"}))
    if body.keep_segments:
        last=0
        for a,b in body.keep_segments:
            if not last<=a<b<=data["source_duration"]+.001:
                raise HTTPException(422,"Use increasing non-overlapping source ranges.")
            last=b
        clip.update(start=body.keep_segments[0][0],end=last,keep_segments=[list(pair) for pair in body.keep_segments])
        plan["keep_segments"]=clip["keep_segments"]
    if body.caption_corrections:
        captions=deepcopy(data["captions"])
        for i,word in body.caption_corrections.items():
            if not 0<=i<len(captions) or not word.strip() or len(word)>200:
                raise HTTPException(422,"Use valid caption indices and 1–200 characters.")
            captions[i]["text"]=word.strip()
            captions[i].pop("words",None)
        clip["custom_captions"]=captions
    if body.keep_segments or body.speed is not None:
        kept=clip.get("keep_segments") or data["keep_segments"]
        duration=sum(b-a for a,b in kept)
        for key in ("sfx","zooms","broll"):
            events=plan.get(key,[])
            kept_events=[e for e in events if e.get("at",e.get("start",0))<duration]
            if len(kept_events)!=len(events) and locks.get(key):
                raise HTTPException(409,f"The new cut would drop a locked {key} event.")
            plan[key]=kept_events
        if body.title_fx is None and plan.get("title_fx"):
            from app.pipeline.story_cut import title_layers
            speed=clip.get("speed",1.)
            previous=plan["title_fx"]
            if not locks.get("titles"):
                plan["title_fx"]=title_layers(previous,job["_transcript"]["segments"],kept,speed,
                                              notices=plan.setdefault("title_notices",[]))
            if any(t["start"]>=duration/speed for t in plan["title_fx"]):
                raise HTTPException(409,"A title would fall outside the cut. Adjust the title or trim.")
    if body.title_fx is not None:
        plan["title_fx"]=[x.model_dump() for x in body.title_fx]
        plan.setdefault("layers",{})["titles"]=bool(body.title_fx)
    from app.pipeline.broll_catalog import library
    duration=sum(end-start for start,end in clip.get("keep_segments") or data["keep_segments"])
    for key in ("zooms","sfx","broll"):
        values=getattr(body,key)
        if values is None:
            continue
        if locks.get(key):
            raise HTTPException(409,f"The {key} layer is locked.")
        events=[]
        media={c["filename"]:c for c in library()} if key=="broll" else {}
        for i,entry in enumerate(values):
            event=dict(entry.model_dump(),id=f"assistant_{key}_{i}")
            if isinstance(entry,Sound):
                if entry.at>=duration:
                    raise HTTPException(422,"Place sounds inside the cut.")
            elif not entry.start<entry.end<=duration+.001:
                raise HTTPException(422,"Use valid edit-time ranges inside the cut.")
            if isinstance(entry,Roll):
                asset=media.get(entry.filename)
                if not asset:
                    raise HTTPException(422,"Use a tagged cutaway from list_broll.")
                event.update(filepath=asset["filepath"],url=asset["url"],credit=asset["credit"],query=asset["tags"])
            events.append(event)
        plan[key]=events
        plan.setdefault("layers",{})[key]=bool(events)
    for key,value in body.layers.items():
        if locks.get(key):
            raise HTTPException(409,f"The {key} layer is locked.")
        plan.setdefault("layers",{})[key]=value
    clip["edit_plan"]=plan
    dest=1+max([int(x["clip_index"]) for x in [*job.get("clips",[]),*job.get("review_candidates",[])]]+[0])
    while any((root()/job_id/f"clip_{dest}.{ext}").exists() for ext in ("mp4","srt")):
        dest+=1
    result=render_single_candidate(job_id,dest,candidate_override=clip)
    return {"job_id":job_id,"clip_index":dest,"video":result["download_url"],"original_index":index}


@router.post("/{job_id}/{index}/variant")
def variant(job_id:str,index:int,body:Variant):
    from app.queue import _project_render
    try:
        return _project_render(render_copy)(job_id,index,body)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
