"""Editable cut lists and matching deliverable hashes, without private host paths."""
import csv
import hashlib
import io
import json
import math
import re
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from urllib.parse import quote


def _rate(raw):
    try:
        value = Fraction(str(raw))
        if 1 <= value <= 240:
            return value.limit_denominator(1001)
    except (ValueError, ZeroDivisionError):
        pass
    return Fraction(30)


def _safe(value):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value))


def _caption_cues(srt, rate):
    """Read ClipStudio's UTF-8 sidecar. Its clock already includes trims and speed."""
    def frame(stamp):
        h,m,s,ms = map(int, re.split("[:,.]",stamp))
        return round(Fraction(((h*60+m)*60+s)*1000+ms,1000)*rate)

    cues = []
    for block in re.split(r"\n\s*\n",srt.strip()):
        lines = block.splitlines()
        if len(lines) < 3 or " --> " not in lines[1]:
            continue
        try:
            begin,end = map(frame,lines[1].split(" --> "))
        except ValueError:
            continue
        text = _safe("\n".join(lines[2:])).strip()
        if text:
            cues.append((begin,max(begin+1,end),text))
    return sorted(cues)


def _otio(name, source_name, source_frames, source_rate, rate, cuts, cues, audio):
    """Serialize core OTIO schemas without a binary dependency in the renderer."""
    def clock(value, fps):
        return dict(OTIO_SCHEMA="RationalTime.1", value=value, rate=float(fps))

    def span(start, duration, fps, duration_rate=None):
        return dict(OTIO_SCHEMA="TimeRange.1", start_time=clock(start, fps),
                    duration=clock(duration, duration_rate or fps))

    reference = dict(OTIO_SCHEMA="ExternalReference.1", name=source_name,
                     target_url="file:///RELINK/"+quote(source_name),
                     available_range=span(0,source_frames,source_rate))
    items = []
    for n,_,_,_,first,last,left,right,speed,_ in cuts:
        # OTIO duration() uses the declared trimmed duration even for a time
        # effect. Preserve source end separately for adapters ignoring retimes.
        count = right-left
        scalar = float(((last-first)/source_rate) / (count/rate))
        effects = []
        if speed != 1:
            effects.append(dict(OTIO_SCHEMA="LinearTimeWarp.1", effect_name="LinearTimeWarp",
                                name=f"{speed:g}x", time_scalar=scalar))
        items.append(dict(
            OTIO_SCHEMA="Clip.2", name=f"{name} · Cut {n}",
            media_references={"DEFAULT_MEDIA":reference}, active_media_reference_key="DEFAULT_MEDIA",
            source_range=span(first,count,source_rate,rate), effects=effects,
            metadata={"ClipStudio":dict(source_in=first,source_out_exclusive=last,
                                        output_in=left,output_out_exclusive=right,speed=speed)}))
    markers = []
    length = cuts[-1][7]
    for i,(start,end,text) in enumerate(cues):
        if i+1 < len(cues):
            end = min(end,cues[i+1][0])
        start,end = max(0,start),min(length,end)
        if end>start:
            markers.append(dict(OTIO_SCHEMA="Marker.2", name=text, color="BLUE", comment="Caption",
                                marked_range=span(start,end-start,rate)))
    tracks = [dict(OTIO_SCHEMA="Track.1", name="Picture", kind="Video", children=items, markers=markers)]
    if audio:
        tracks.append(dict(OTIO_SCHEMA="Track.1", name="Source audio", kind="Audio", children=items))
    return json.dumps(dict(
        OTIO_SCHEMA="Timeline.1", name=name, global_start_time=clock(0,rate),
        tracks=dict(OTIO_SCHEMA="Stack.1", name="tracks", children=tracks),
        metadata={"ClipStudio":dict(source_fps=str(source_rate),output_fps=str(rate),
                                    relink=f"Relink original media to {source_name}")}),
        ensure_ascii=False,allow_nan=False,indent=2)


def _timeline(clip, info, source_name, srt=""):
    """Use integer frame positions, with source-relative markers on retained spans."""
    source_rate = _rate(info.get("frame_rate") or clip.get("output_fps"))
    rate = _rate(clip.get("output_fps") or source_rate)
    def seconds(frames, fps=rate):
        return f"{frames/fps}s"
    name = _safe(clip.get("title") or "Clip")
    speed = float(clip.get("speed") or 1)
    ranges = clip.get("keep_segments") or [[clip.get("start",0), clip.get("end",clip.get("duration",0))]]
    doc = ET.Element("fcpxml", version="1.10")
    resources = ET.SubElement(doc,"resources")
    attrs = dict(colorSpace="1-1-1 (Rec. 709)")
    ET.SubElement(resources, "format", id="r1", width=str(info.get("width") or 1920),
                  height=str(info.get("height") or 1080), frameDuration=seconds(1,source_rate), **attrs)
    ET.SubElement(resources, "format", id="r2", width=str(clip.get("output_width") or 1080),
                  height=str(clip.get("output_height") or 1920), frameDuration=seconds(1), **attrs)
    duration = max(float(info.get("duration") or 0), max(e for _,e in ranges))
    source_frames = math.ceil(duration*source_rate)
    asset = ET.SubElement(resources,"asset",id="r3",name=source_name,start="0s",
                          duration=seconds(source_frames,source_rate),format="r1", hasVideo="1",
                          hasAudio="1" if info.get("has_audio",True) else "0")
    # Portable, offline reference. Users relink to the retained camera original.
    ET.SubElement(asset,"media-rep",kind="original-media",src="file:///RELINK/"+quote(source_name))
    project = ET.SubElement(ET.SubElement(ET.SubElement(doc,"library"),"event",name="ClipStudio"),"project",name=name)
    seq = ET.SubElement(project,"sequence",format="r2",tcStart="0s",tcFormat="NDF")
    spine = ET.SubElement(seq,"spine")
    position,elapsed = 0,0.
    cues = _caption_cues(srt,rate)
    cue_index = 0
    lang = clip.get("language") or "und"
    if not re.fullmatch(r"[a-z]{2,3}(-[A-Z]{2})?",lang):
        lang = "und"
    cuts = []
    for i,(start,end) in enumerate(ranges,1):
        first = round(start*source_rate)
        last = max(first+1,round(end*source_rate))
        elapsed += (end-start)/speed
        count = max(1, round(elapsed*rate)-position)
        origin = first/source_rate
        item = ET.SubElement(spine,"asset-clip",name=name,ref="r3",start=f"{origin}s",
                             offset=seconds(position),duration=seconds(count))
        if speed != 1 or (last-first)/source_rate != count/rate:
            mapping = ET.SubElement(item,"timeMap")
            for t,v in ((origin,first),(origin+count/rate,last)):
                ET.SubElement(mapping,"timept",time=f"{t}s",value=seconds(v,source_rate),interp="linear")
        ET.SubElement(item,"adjust-conform",type="fit")
        while cue_index < len(cues):
            a,b,text = cues[cue_index]
            if a >= position+count:
                break
            if cue_index+1 < len(cues):
                b = min(b,cues[cue_index+1][0])
            left,right = max(position,a), min(b,position+count)
            if right > left:
                cue = ET.SubElement(item,"caption",lane="1",start="0s",
                                    role=f"ClipStudio?captionFormat=ITT.{lang}",
                                    offset=f"{origin+(left-position)/rate}s",duration=seconds(right-left))
                ET.SubElement(ET.SubElement(cue,"text",placement="bottom"),"text-style").text = text
            if b > position+count:
                break
            cue_index += 1
        ET.SubElement(item,"marker",start=f"{origin}s",duration=seconds(1),value=f"Cut {i}")
        cuts.append([i,str(source_rate),start,end,first,last,position,position+count,speed,str(rate)])
        position += count
    seq.set("duration",seconds(position))
    table = io.StringIO()
    writer = csv.writer(table)
    writer.writerow(["Cut","Source FPS","Source in seconds","Source out seconds","Source in frame",
                     "Source out frame","Output in frame","Output out frame","Speed","Output FPS"])
    writer.writerows(cuts)
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'+ET.tostring(doc,encoding="unicode")
    otio = _otio(name,source_name,source_frames,source_rate,rate,cuts,cues,info.get("has_audio",True))
    return table.getvalue(),xml,otio


def add_media(archive, clip, info, source_name):
    source_name = _safe(str(source_name).replace("\\","/").split("/")[-1]) or "source.mp4"
    video = Path(clip["filepath"])
    if not video.is_file():
        raise ValueError("An export is missing. Render it again before downloading the ZIP.")
    hashes = {}
    for item in (video,video.with_suffix(".srt")):
        if not item.is_file():
            if clip.get("srt_url"):
                raise ValueError("Missing subtitle file. Re-render this clip.")
            continue
        digest = hashlib.sha256()
        with item.open("rb") as src, archive.open(item.name, "w", force_zip64=True) as dst:
            for block in iter(lambda:src.read(1024*1024),b""):
                digest.update(block)
                dst.write(block)
        hashes[item.name] = digest.hexdigest()
    subtitles = video.with_suffix(".srt")
    srt = subtitles.read_text(encoding="utf-8-sig",errors="replace") if subtitles.is_file() else ""
    table,xml,otio = _timeline(clip, info, source_name, srt)
    base = "timeline/"+video.stem
    archive.writestr(base+".csv",table)
    archive.writestr(base+".fcpxml",xml)
    archive.writestr(base+".otio",otio)
    plan = clip.get("edit_plan") or {}
    markers = []
    for key in ("title_fx","sfx","zooms","broll","transitions"):
        for event in plan.get(key) or []:
            at = float(event.get("at",event.get("start",0)))
            markers.append(dict(layer=key,enabled=bool(plan.get("layers",{}).get(
                "titles" if key=="title_fx" else key,True)),
                seconds=at if key=="title_fx" else at/float(clip.get("speed") or 1),
                asset=Path(event["filepath"]).name if event.get("filepath") else None,
                label=event.get("type") or event.get("text") or event.get("query")))
    archive.writestr(base+".markers.json",json.dumps(markers,ensure_ascii=False,indent=2))
    return dict(clip=clip.get("clip_index"),sha256=hashes,source=source_name,
                relink=f"Relink the offline original to {source_name}",
                captions=subtitles.name if srt else None,
                width=clip.get("output_width"),height=clip.get("output_height"),
                frame_rate=clip.get("output_fps"),source_rate=info.get("frame_rate"),
                updated_at=clip.get("updated_at"),timeline=base+".fcpxml",otio=base+".otio")
