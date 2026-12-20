"""Local visual search. Scene boundaries and motion cues are estimates, not speech."""
from pathlib import Path
from threading import Lock
import json
import re
import shutil
import subprocess
import tempfile
import unicodedata

import cv2
import numpy as np
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.pipeline.render import probe_media_info
from app.pipeline.object_search import ObjectSearch, MODEL

router=APIRouter(prefix="/api/jobs")
_locks=[Lock() for _ in range(24)]
_INDEX="scene-index.json"
_MAX_SAMPLES=9600
_ALIASES=(
    "red लाल laal lal", "orange नारंगी", "yellow पीला peela", "green हरा hara",
    "blue नीला neela", "purple बैंगनी", "pink गुलाबी", "white सफेद safed", "black काला kala",
    "bright daylight रोशनी उजाला", "dark night रात अंधेरा", "motion movement moving action running गति एक्शन",
    "reveal product unboxing दिखाओ प्रोडक्ट अनबॉक्सिंग रिवील", "cut transition change कट बदलाव",
    "face faces reaction selfie speaker host चेहरा इंसान", "audio loud beat peak आवाज आवाज़ संगीत",
    "steady still static शांत", "scene shot दृश्य शॉट", "text captions screen slide words लिखा टेक्स्ट",
    "motorcycle motorbike बाइक मोटरसाइकिल", "bicycle cycle साइकिल", "car cars गाड़ी कार",
    "keyboard कीबोर्ड", "laptop लैपटॉप", "phone mobile cellphone smartphone फोन मोबाइल",
    "bottle bottles बोतल", "ball football गेंद", "person people व्यक्ति"
)
_ABBR={word:group.split()[0] for group in _ALIASES for word in group.split()}
_IGNORE=set("the a an with ka ke ki hai me mein में वाले का की के first where there is moment show find dikhao".split())


def _terms(text):
    norm=unicodedata.normalize("NFKC",text).casefold()
    return {_ABBR.get(token,token) for token in re.findall(r"[\w\u0900-\u097f]+",norm)
            if token not in _IGNORE}


def explicit_visual(query):
    return query.strip().casefold().startswith(("visual:","scene:","shot:","ocr:"))


def _query(query):
    return query.strip().split(":",1)[-1].strip() if explicit_visual(query) else query.strip()


def _colors(thumb,gray):
    hue,sat,value=cv2.split(cv2.cvtColor(thumb,cv2.COLOR_BGR2HSV))
    tags=set()
    vibrant=(sat>=72)&(value>56)
    if vibrant.mean()>.08:
        names=("red","orange","yellow","green","blue","purple","pink","red")
        bins=np.histogram(hue[vibrant],[0,9,22,35,84,128,148,171,180])[0]
        tags.add(names[int(np.argmax(bins))])
    avg=float(gray.mean())
    if avg<76:
        tags.add("dark")
    elif avg>165:
        tags.add("bright")
    if (gray<24).mean()>.68:
        tags.add("black")
    elif (gray>229).mean()>.68:
        tags.add("white")
    return tags


def _scan(source,cancel_check=None,progress=None):
    cap=cv2.VideoCapture(str(source))
    if not cap.isOpened():
        return []
    try:
        fps=cap.get(cv2.CAP_PROP_FPS) or 24
        total=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if total<=0:
            total=round(probe_media_info(str(source))["duration"]*fps)
        if not total:
            return []
        stride=max(1,round(fps/4),int(np.ceil(total/_MAX_SAMPLES)))
        duration=total/fps
        scenes=[]
        previous=None
        prev_hist=None
        current=None
        xml=Path(__file__).resolve().parents[2]/"haarcascade_frontalface_default.xml"
        if not xml.exists():
            xml=Path(cv2.data.haarcascades)/"haarcascade_frontalface_default.xml"
        detector=cv2.CascadeClassifier(str(xml))
        objects=ObjectSearch()
        best_frame=None
        def finish_scene():
            if current and best_frame is not None:
                current["objects"]=objects.detect(best_frame)
        for frame in range(total):
            if frame%stride:
                if not cap.grab():
                    break
                continue
            if cancel_check and cancel_check():
                raise RuntimeError("Visual search cancelled.")
            if progress and frame%(stride*100)==0:
                progress(round(100*frame/total),100,"Scanning shot changes on this computer")
            ok,img=cap.read()
            if not ok:
                break
            t=frame/fps
            thumb=cv2.resize(img,(128,72),interpolation=cv2.INTER_AREA)
            gray=cv2.cvtColor(thumb,cv2.COLOR_BGR2GRAY)
            hist=cv2.calcHist([thumb],[0,1,2],None,[8,8,8],[0,256]*3)
            cv2.normalize(hist,hist,alpha=1,norm_type=cv2.NORM_L1)
            diff=float(cv2.absdiff(previous,thumb).mean()) if previous is not None else 0.
            shift=cv2.compareHist(hist,prev_hist,cv2.HISTCMP_BHATTACHARYYA) if prev_hist is not None else 0.
            change=(diff>26 and shift>.41) or diff>65
            previous,prev_hist=thumb,hist
            split=not current or t-current["start"]>=10 or (change and t-current["start"]>=.48)
            if split:
                if current:
                    finish_scene()
                    current["end"]=round(t,3)
                current={"id":len(scenes),"start":round(t,3),"end":round(duration,3),"at":round(t,3),
                         "change":round(diff if change else 0.,2),"motion":0.,"sharp":-1.,"tags":["scene"]}
                scenes.append(current)
            elif diff>current["motion"]:
                current["motion"]=round(diff,2)
            quality=min(500.,cv2.Laplacian(gray,cv2.CV_64F).var())-abs(gray.mean()-127)*.25
            if quality>current["sharp"] or "tone" not in current:
                best_frame=img
                current.update(at=round(t,3),sharp=round(float(quality),2),tone=sorted(_colors(thumb,gray)))
            # Classify a small subset at original aspect, without keeping frames in memory.
            if (split or frame%(stride*8)==0) and not detector.empty() and "face" not in current["tags"]:
                h,w=img.shape[:2]
                face=cv2.resize(img,(max(24,round(w*256/max(w,h))),max(24,round(h*256/max(w,h)))))
                if len(detector.detectMultiScale(cv2.cvtColor(face,cv2.COLOR_BGR2GRAY),1.15,5,minSize=(24,24))):
                    current["tags"].append("face")
        finish_scene()
        for item in scenes:
            item["tags"].extend(item.pop("tone",[]))
            if item["change"]:
                item["tags"].append("cut")
                if item["sharp"]>20 or not {"white","black"}.intersection(item["tags"]):
                    item["tags"].append("reveal")
            item["tags"].append("motion" if item["motion"]>=12 else "steady")
        return [s for s in scenes if s["end"]>s["start"]]
    finally:
        cap.release()


def _write(path,data):
    with tempfile.NamedTemporaryFile("w",encoding="utf8",dir=path.parent,delete=False) as stream:
        json.dump(data,stream,ensure_ascii=False)
    Path(stream.name).replace(path)


def _index(source, folder=None, cancel_check=None, progress=None, update=None):
    src=Path(source)
    if not src.is_file():
        return []
    if not folder:
        return _scan(src,cancel_check,progress)
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/_INDEX
    with _locks[hash(str(path.resolve()))%len(_locks)]:
        stamp=[src.stat().st_size,src.stat().st_mtime_ns]
        try:
            data=json.loads(path.read_text(encoding="utf8"))
        except (OSError,ValueError):
            data={}
        if data.get("stamp")!=stamp:
            data={"stamp":stamp,"items":_scan(src,cancel_check,progress)}
            _write(path,data)
        elif MODEL.is_file() and any("objects" not in s for s in data["items"]):
            # Enrich existing projects in place to preserve custom labels, OCR and shot IDs.
            objects=ObjectSearch()
            for item in data["items"]:
                if cancel_check and cancel_check():
                    raise RuntimeError("Visual search cancelled.")
                image=_still(src,item["at"],width=1280)
                item["objects"]=objects.detect(image) if image is not None else None
            _write(path,data)
        if update:
            update(data["items"])
            _write(path,data)
        return data["items"]


def _still(source,at,width=360):
    cap=cv2.VideoCapture(str(source))
    try:
        cap.set(cv2.CAP_PROP_POS_MSEC,at*1000)
        ok,frame=cap.read()
        if not ok:
            return None
        h,w=frame.shape[:2]
        ratio=min(width/max(w,h),1)
        return cv2.resize(frame,(max(1,round(w*ratio)),max(1,round(h*ratio))),interpolation=cv2.INTER_AREA)
    finally:
        cap.release()


def _ocr(source,items,cancel_check):
    binary=shutil.which("tesseract")
    if not binary:
        return
    # OCR is opt-in and bounded. Sample at most 24 high-detail keyframes per request.
    hits=[s for s in items if "ocr" not in s]
    for item in sorted(hits,key=lambda it:-it["sharp"])[:24]:
        if cancel_check and cancel_check():
            raise RuntimeError("OCR search cancelled.")
        img=_still(source,item["at"],width=1280)
        if img is None:
            continue
        try:
            result=subprocess.run([binary,"stdin","stdout","--psm","11"],
                input=cv2.imencode(".png",img)[1].tobytes(),capture_output=True,timeout=6)
            item["ocr"]=" ".join(result.stdout.decode("utf8","replace").split())[:300]
        except (OSError,subprocess.TimeoutExpired):
            continue


def _matches(items,query,peaks=None):
    terms=_terms(_query(query))
    if _query(query) and not terms:
        return []
    ranked=[]
    for item in items:
        tokens=set(item["tags"])
        objects=item.get("objects") or {}
        object_terms=_terms(" ".join(objects))
        if any(item["start"]<=t<item["end"] for t in (peaks or [])):
            tokens.add("audio")
        if item.get("ocr"):
            tokens.add("text")
        searchable=tokens|object_terms|_terms(item.get("label","")+" "+item.get("ocr",""))
        if query.strip().casefold().startswith("ocr:"):
            searchable=_terms(item.get("ocr",""))
        if not terms.issubset(searchable):
            continue
        rank=item["change"]*.75+min(40,item["motion"])+min(20,item["sharp"]*.08)
        rank+=8*("face" in tokens)+6*("audio" in tokens)
        if terms & object_terms:
            rank+=40*max(score for label,score in objects.items() if terms & _terms(label))
        ranked.append((rank,{**item,"tags":sorted(tokens)}))
    return [item for _,item in sorted(ranked,key=lambda pair:-pair[0])]


def visual_shorts(source,topic,count,minimum,maximum,folder=None,cancel_check=None,progress=None,peaks=None):
    if not source or not Path(source).is_file() or count<1 or minimum>maximum:
        return []
    ocr=topic.strip().casefold().startswith("ocr:")
    items=_index(source,folder,cancel_check,progress,
                 update=(lambda rows:_ocr(source,rows,cancel_check)) if ocr else None)
    if not items or items[-1]["end"]<minimum or (ocr and not shutil.which("tesseract")):
        return []
    duration=items[-1]["end"]
    selected=[]
    for item in _matches(items,topic,peaks):
        left,right=item["start"],item["end"]
        span=min(maximum,max(minimum,right-left))
        before=min(1.5,max(0.,span-(right-left))*.3)
        start=max(0.,min(left-before,duration-span))
        end=min(duration,start+span)
        if item["at"]>=end:
            start=max(0.,min(item["at"]-.35*span,duration-span))
            end=min(duration,start+span)
        if any(max(start,hit["start"])<min(end,hit["end"]) for hit in selected):
            continue
        objects=item.get("objects") or {}
        match=next((label for label in objects if _terms(label) & _terms(_query(topic))),None)
        title=item.get("label") or (f"Possible {match}" if match else "Possible reveal" if "reveal" in item["tags"] else
                                  "Movement" if "motion" in item["tags"] else "Visual moment")
        reason=f"Local frame analysis · {title} at {item['at']:.2f}s. Verify the subject."
        evidence=dict(kind="visual",at=item["at"],tags=item["tags"],estimated=True,
                      terms=sorted(_terms(_query(topic))),quote=item.get("ocr",""),objects=objects)
        selected.append(dict(title=f"{title} · {item['at']:.1f}s",reason=reason,description="",
             hook_text="",score=None,start=start,end=end,selection_method="visual",evidence=evidence,
             keep_segments=[[start,end]],hashtags=[],alt_titles=[]))
        if len(selected)>=count:
            break
    return selected


def _project(jid):
    from app import queue,studio
    folder=studio.project(jid)
    source=queue.get_job_source_path(jid)
    if not source or not Path(source).is_file():
        raise HTTPException(404,"Original video unavailable.")
    return source,folder


class Query(BaseModel):
    text:str=Field(default="",max_length=160)
    ocr:bool=False


@router.post("/{jid}/scenes")
def discover(jid:str,body:Query):
    source,folder=_project(jid)
    use_ocr=body.ocr or body.text.strip().casefold().startswith("ocr:")
    if use_ocr and not shutil.which("tesseract"):
        raise HTTPException(409,"Text search needs Tesseract on the studio server.")
    items=_index(source,folder,update=(lambda rows:_ocr(source,rows,None)) if use_ocr else None)
    if "audio" in _terms(body.text) and probe_media_info(source)["has_audio"]:
        from app.pipeline.transcriber import extract_audio_energy_peaks
        peaks=extract_audio_energy_peaks(source)
    else:
        peaks=[]
    hits=_matches(items,body.text,peaks)
    if not body.text:
        hits.sort(key=lambda item:item["start"])
    return {"items":hits[:36],"count":len(hits),"ocr":bool(shutil.which("tesseract")),
            "object_search":any(row.get("objects") is not None for row in items)}


def _scene(items,idx):
    item=next((x for x in items if x["id"]==idx),None)
    if not item:
        raise HTTPException(404,"No shot at this position.")
    return item


@router.get("/{jid}/scene/{idx}")
def still(jid:str,idx:int):
    source,folder=_project(jid)
    item=_scene(_index(source,folder),idx)
    image=_still(source,item["at"])
    if image is None:
        raise HTTPException(422,"Cannot preview this frame.")
    return Response(cv2.imencode(".jpg",image)[1].tobytes(),media_type="image/jpeg",
                    headers={"Cache-Control":"private, max-age=1800"})


class Tag(BaseModel):
    label:str=Field(default="",max_length=120)


@router.put("/{jid}/scene/{idx}")
def save_tag(jid:str,idx:int,body:Tag):
    source,folder=_project(jid)
    def update(items):
        _scene(items,idx)["label"]=body.label.strip()
    rows=_index(source,folder,update=update)
    return _scene(rows,idx)
