"""Render a short design proof without changing the clip, archive or publication state."""
import base64
from copy import deepcopy
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.assistant import design
from app.privacy import local_scope
from app.pipeline.title_fx import TitleFX
from app.pipeline.story_cut import title_layers
from app.workspace import depth_ready

router=APIRouter(prefix="/jobs")


class Proof(BaseModel):
    template:str
    candidate:dict


def restyle(item,segments,pack_id):
    pack,layers=design(pack_id)
    plan=item["edit_plan"]
    locks=plan.get("locks") or {}
    warnings=[]
    if not locks.get("titles"):
        from app.pipeline.pack_motion import Pack, plan_pack
        base=plan.get("design") or {}
        spec=Pack.model_validate(dict(base,id=pack_id,at=None,
             cards=pack_id in ("sky","crimson","comment","evergreen","proof","story")))
        plan["design"]=plan_pack(spec,segments,item["keep_segments"],item["speed"])
        preserved=[t for t in plan.get("title_fx",[]) if not t.get("auto_text")]
        if preserved:
            warnings.append("Kept your edited titles.")
        else:
            fx=[TitleFX.model_validate(t).model_dump() for t in layers]
            if any(t["behind"] or t["background"]!="original" for t in fx) and not depth_ready():
                warnings.append("Using foreground titles because the depth model is unavailable.")
                for t in fx:
                    t.update(behind=False,background="original",spatial=False)
            plan["title_fx"]=title_layers(fx,segments,item["keep_segments"],item["speed"],notices=warnings)
            if not plan["title_fx"] and not any(a<s["end"] and b>s["start"] for a,b in item["keep_segments"] for s in segments):
                plan["title_fx"]=[dict(fx[0],auto_text=False,start=0,text=spec.headline or fx[0]["text"])]
                warnings[:]=["No speech in this cut. Using the editable opening title."]
            plan["title_notices"]=warnings
    if not locks.get("captions"):
        item["subtitle_style"]=pack["caption"]
        item["custom_subtitle_style"]={"primary_color":pack["color"],"chunk_size":pack["chunk"]}
        if isinstance(plan.get("captions"),dict):
            plan["captions"]["style"]=pack["caption"]
    item["color_filter"]=pack["grade"]
    return warnings


def excerpt(item,seconds=7):
    sample=deepcopy(item)
    speed=sample["speed"]
    ranges=[]
    total=0
    for start,end in sample["keep_segments"]:
        duration=min(seconds*speed-total,end-start)
        if duration<.05:
            break
        ranges.append([start,start+duration])
        total+=duration
    if not ranges:
        raise ValueError("Choose a longer range.")
    sample.update(start=ranges[0][0],end=ranges[-1][1],keep_segments=ranges,duration=total/speed,video_quality="720p")
    plan=sample["edit_plan"]
    plan["keep_segments"]=ranges
    sample["_photo_ranges"]=item["keep_segments"]
    plan["title_fx"]=[t for t in plan.get("title_fx",[]) if t["start"]<total/speed]
    for key in ("sfx","zooms","broll"):
        plan[key]=[x for x in plan.get(key,[]) if x.get("at",x.get("start",0))<total]
    if total<item["duration"]*speed-.01:
        sample["end_card_thumbnail"]=None
    return sample


@router.post("/{job_id}/candidates/{index}/compare")
def compare(job_id:str,index:int,body:Proof):
    from app.queue import _project_render
    if not re.fullmatch("[a-f0-9]{8}",job_id) or index<1 or index>10000:
        raise HTTPException(404,"Unknown clip.")
    try:
        return _project_render(proof)(job_id,index,body)
    except (ValueError,KeyError,TypeError) as exc:
        raise HTTPException(422,"Check the clip ranges and layer settings.") from exc
    except RuntimeError as exc:
        raise HTTPException(422,"This design could not be rendered. Check the source and local models.") from exc


def proof(job_id,index,body):
    from app.queue import get_job,get_job_source_path,_prepare_candidate,_encode,_layout_for
    from app.pipeline.captions import generate_ass_subtitles
    job=get_job(job_id)
    if not job or job.get("status") not in ("awaiting_review","done"):
        raise HTTPException(409,"Wait for the edit to finish.")
    source=get_job_source_path(job_id)
    if not source:
        raise HTTPException(404,"Re-import the original footage.")
    with local_scope(True),TemporaryDirectory() as directory:
        timeline=_prepare_candidate(job,body.candidate,index)
        transcript=job["_transcript"]
        notes=restyle(timeline,transcript["segments"],body.template)
        sample=excerpt(timeline)
        ass=Path(directory)/"proof.ass"
        output=Path(directory)/"proof.mp4"
        generate_ass_subtitles(transcript["segments"],sample["start"],sample["end"],str(ass),
            style_key=sample["subtitle_style"],hook_text=sample["hook_text"],video_speed=sample["speed"],
            keep_segments=sample["keep_segments"],custom_style=sample["custom_subtitle_style"],
            custom_captions=sample["custom_captions"])
        _encode(source,sample,_layout_for(source,sample,transcript),output,ass)
        patch={k:timeline[k] for k in ("edit_plan","color_filter","subtitle_style","custom_subtitle_style")}
        return dict(changes=patch,notes=notes,video=base64.b64encode(output.read_bytes()).decode("ascii"))
