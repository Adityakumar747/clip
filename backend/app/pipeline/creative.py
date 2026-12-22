"""Compile scene decisions to existing editable tracks, once per automatic cut."""
import logging
from copy import deepcopy
from pathlib import Path

from app.config import settings
from app.pipeline.broll import local_queries
from app.pipeline.title_fx import TitleFX, ROOT


def apply_direction(original, segments, keep, speed, local_only, source=None, vision_provider="offline", reference_style=None):
    try:
        from app.pipeline.creative_brain import direct
        report = direct(segments, keep, speed, local_only)
        if not report["scenes"]:
            return dict(original, creative_director=report)
        if source:
            try:
                from app.pipeline.director_vision import analyze
                observations = analyze(source, keep, speed, report["scenes"])
                for scene, visual in zip(report["scenes"], observations):
                    scene["visual"] = visual
                report["vision"] = "offline"
                from app.pipeline.director_vision import enrich
                if not local_only and vision_provider!="offline":
                    from app.pipeline.cloud_story import apply_cloud
                    from app.pipeline.story_beats import beats
                    lines = [vars(b) for b in beats(segments,keep) if round(b.end/speed,3)>round(b.start/speed,3)]
                    apply_cloud(source,report,lines,vision_provider)
                else:
                    report["vision"] = enrich(source, report["scenes"])
            except Exception:
                logging.getLogger(__name__).warning("Visual analysis unavailable. Using speech timing.", exc_info=True)
        plan = deepcopy(original)
        from app.pipeline.captions import map_source_time_to_edited
        from app.pipeline.cinema import clean
        from app.pipeline.creative_brain import _TAGS
        words = []
        for seg in segments:
            for word in seg.get("words") or []:
                at = map_source_time_to_edited(word["start"],keep)
                if at is not None:
                    words.append((at/speed,clean(word["word"]).casefold()))
        cursor = 0
        for scene in report["scenes"]:
            while cursor<len(words) and words[cursor][0]<scene["start"]-.001:
                cursor+=1
            targets = set().union(*(tags for query,tags in _TAGS if query==scene["query"]))
            if scene["query"] in ("city skyline","travel flight"):
                targets.update({"move","shift","कनाडा","कैनडा","canada","दुबई","london","dubai"})
            j = cursor
            while j<len(words) and words[j][0]<scene["end"]:
                at,word = words[j]
                if word and word==scene["phrase"].casefold().partition(" ")[0]:
                    scene.setdefault("phrase_at",round(at,3))
                if word in targets:
                    scene.setdefault("roll_at",round(at,3))
                    if word in {"कनाडा","कैनडा","canada","दुबई","dubai","london","विदेश"}:
                        scene["destination"] = word
                        scene["destination_at"] = round(at,3)
                j+=1
        duration = sum(b-a for a,b in keep)/speed
        compile_tracks(plan, report, duration, speed)
        if reference_style:
            from app.pipeline.reference_cut import arrange
            arrange(plan,report,reference_style,duration,speed)
        return dict(plan, creative_director=report)
    except Exception:
        logging.getLogger(__name__).exception("Director unavailable, retaining base edit")
        return dict(original, creative_director={"status":"unavailable","scenes":[]})


def compile_tracks(plan, report, duration, speed):
    layers, locks = plan["layers"], plan.get("locks") or {}
    def active(track):
        return layers.get(track, track=="titles") and not locks.get(track)
    design = plan.get("design") or {}
    titles = plan.setdefault("title_fx", [])
    reduced = design.get("reduced")
    depth = Path(settings.RVM_MODEL_PATH or ROOT/"models"/"rvm.onnx").is_file()
    scenes = report["scenes"]
    from app.pipeline.director_art import PALETTE
    if active("titles") and design and not reduced and not design.get("headline"):
        for title in titles:
            if not title.get("auto_text") or not title.get("behind"):
                continue
            intro = next((s for s in scenes if s["start"]<=title["start"]<s["end"]),None)
            v = (intro or {}).get("visual",{})
            if (v.get("face_box") and v.get("palette") and v.get("kind")=="speaker"
                    and v["motif"] in ("finance","travel","career") and v["move"]!="none"):
                title.update(motif=v["motif"],palette=v["palette"],color=PALETTE[v["palette"]],
                             editorial=True,position=13,size=90,face_safe=False,finish="trace",
                             motion="rise",stack=False)
                intro["applied"]=["Opening collage"]
    protected = [(s["start"],s["end"]) for s in scenes
                 if s.get("visual",{}).get("kind") in ("screen","action")]
    if protected:
        def clear(a,b):
            return all(a>=right or b<=left for left,right in protected)
        if active("broll"):
            plan["broll"] = [r for r in plan.get("broll",[]) if clear(r["start"]/speed,r["end"]/speed)]
        if active("titles"):
            if design.get("cards") and not any(design.get(k) for k in ("manual_at","headline","assets")):
                if not clear(design["at"],design["at"]+min(2.6,max(1.2,duration*.21))):
                    design["cards"] = False
            titles[:] = [t for t in titles if not t.get("auto_text") or clear(t["start"],t["start"]+t["seconds"])]
    windows = [(x["start"], x["start"]+x["seconds"]) for x in titles]
    if design.get("cards"):
        windows.append((design["at"], design["at"]+min(2.6,max(1.2,duration*.21))))
    if design.get("accent_word"):
        windows.append((design["accent_at"]-.12,design["accent_at"]+1.4))
    if design.get("keyword") or design.get("handle"):
        windows.append((duration-(3.9 if design.get("keyword") else 1.35),duration))
    # Preserve creator overrides and avoid doubling automatic type.
    if active("titles") and not design.get("phrases") and "beats_fx" in design:
        design["beats_fx"] = []
    windows.extend((c["start"],c["start"]+1.4) for c in design.get("beats_fx",[]) if c.get("text"))
    rolls = plan.setdefault("broll", [])
    windows.extend((r["start"]/speed,r["end"]/speed) for r in rolls)
    used = {r.get("filepath") for r in rolls}
    budget = 5 if plan["controls"]["broll_intensity"]=="frequent" else 3
    def slot(scene, span, minimum, key="phrase_at"):
        target = scene.get(key,scene["start"])
        t = max(scene["start"],.15,min(target-.12,scene["end"]-minimum))
        stop = min(scene["end"], duration-.12)
        for a,b in sorted(windows):
            if t>=b+.12:
                continue
            if a-.12-t>=minimum:
                stop = min(stop,a-.12)
                break
            t = b+.12
        return round(t,3),round(min(span,stop-t),3)

    if design.get("cards") and not design.get("headline") and active("titles"):
        for scene in scenes:
            if scene["start"]<=design["at"]<scene["end"] and scene["phrase"]:
                if design.get("id") in ("saffron","lagoon"):
                    design["text"] = scene["phrase"]
                    scene["applied"] = ["Film card"]
                break
    anchors = {}
    for i,s in enumerate(scenes):
        s.setdefault("applied", [])
        visual = s.get("visual",{})
        if visual.get("kind") in ("screen","action"):
            s["applied"].append("Keep original")
            continue
        if "Film card" in s["applied"]:
            continue
        if s["query"] and active("broll"):
            # Don't replace matching action already in the frame or a live portrait
            # with another stock illustration of the very same thing.
            if (set(s["query"].split()) & set(visual.get("objects",[]))
                    or (visual.get("kind")=="speaker" and s["query"]=="graduation diploma"
                        and active("titles") and s["motion"]!="none")
                    or (visual.get("kind")=="speaker" and visual.get("face_box") and design
                        and visual.get("motif") in ("travel","finance") and not reduced and depth
                        and active("titles") and len(titles)<4 and s["motion"]!="none"
                        and design.get("emphasis",True))):
                continue
            existing = next((r for r in rolls if s["start"]<=r["start"]/speed<s["end"]),None)
            if existing:
                anchors[i] = existing["start"]/speed
                s["applied"].append("Existing B-roll")
                continue
        if not active("broll") or len(rolls)>=budget or not s["query"]:
            continue
        t,span = slot(s,2.15,1.05,"roll_at")
        if span<1.05 or any(abs(t-r["start"]/speed)<3.6 for r in rolls):
            continue
        hits = local_queries([dict(start=0,text=s["query"])],0,1,1)
        if not hits:
            continue
        asset = hits[0]["local"]
        if asset["filepath"] in used or (reduced and asset["filepath"].endswith("_illustration.mp4")):
            continue
        used.add(asset["filepath"])
        rolls.append(dict(id=f"direct_roll_{i}",start=round(t*speed,3),end=round((t+span)*speed,3),
                          query=s["query"],layout="fullscreen",role=s["role"],
                          **{k:asset.get(k) for k in ("credit","url","filepath","duration")}))
        s["applied"].append("B-roll")
        windows.append((t,t+span))
        anchors[i] = t
    if active("broll"):
        rolls.sort(key=lambda x:x["start"])

    # Give a reveal first choice of the remaining five editable title slots.
    order = sorted(enumerate(scenes),key=lambda x:x[1]["motion"]=="focus")
    last = []
    for i,s in order:
        if not active("titles") or len(titles)>=5 or not design.get("emphasis",True):
            break
        visual = s.get("visual",{})
        if visual.get("kind") in ("screen","action"):
            continue
        if s["role"]=="hook" and any(t["start"]<s["end"] for t in titles):
            continue
        if s["motion"]=="none" or not s["phrase"] or i in anchors or "Film card" in s["applied"]:
            continue
        if visual.get("motif")=="travel" and s.get("destination") and report.get("status")!="local_model":
            dest=s["destination"]
            s.update(phrase="कनाडा" if dest=="कैनडा" else dest,phrase_at=s["destination_at"])
        t,span = slot(s,1.95 if visual.get("motif") in ("career","finance","travel") else 1.7,1.05)
        if span<1.05 or any(abs(t-x)<3 for x in last):
            continue
        speaker = visual.get("kind")=="speaker" and visual.get("face_box")
        editorial = bool(depth and not reduced and (speaker or not visual.get("source_times"))
                         and visual.get("motif")!="none"
                         and (not last or s["motion"]=="reveal" or visual.get("motif") in ("career","travel","finance")))
        motif = ""
        if speaker and editorial and design:
            topic = s["phrase"].casefold().split()
            motif = "study" if set(topic).intersection({"school","college","स्कूल","कॉलेज","education","study","पढ़ाई","graduation","ग्रेजुएशन"}) else "notes"
            motif = visual.get("motif") or motif
        position = 61
        if speaker:
            _,top,_,height = speaker
            if top+height>.56 and top>.23:
                position = 13
        motion = {"contrast":"wipe","reveal":"slam","focus":"focus"}[s["motion"]]
        palette = visual.get("palette","")
        cue = TitleFX(palette=palette,text=s["phrase"].upper(),start=t,seconds=span,behind=editorial,
                      background="original",editorial=editorial,motif=motif,position=13 if motif else 10 if editorial else position,
                      font="Outfit",color=PALETTE.get(palette,"#D51F43") if editorial else "#FFF5D8",
                      size=97 if editorial else 72,face_safe=not editorial,
                      finish="trace" if editorial else "marker" if motion=="wipe" else "shadow",
                      motion="fade" if reduced else motion,tilt=-3 if editorial else 0)
        titles.append(dict(cue.model_dump(),directed=True))
        windows.append((t,t+span))
        last.append(t)
        anchors[i] = t
        s["applied"].append("Animated collage" if motif else "Paper portrait" if editorial else "Motion title")
    if active("titles"):
        titles.sort(key=lambda x:x["start"])
    zoom_exclusions = windows + protected
    if active("zooms"):
        plan["zooms"] = [z for z in plan.get("zooms",[]) if all(
            z["end"]/speed<=a or z["start"]/speed>=b for a,b in zoom_exclusions)]
    if active("sfx"):
        effects = []
        def add(at,kind,label):
            if at<duration-.2 and all(abs(at-e["at"]/speed)>=1.45 for e in effects):
                effects.append(dict(id=f"director_{len(effects)}",at=round(max(.04,at)*speed,3),
                                    type=kind,volume=.23,trigger=label))
                return True
        if design.get("cards"):
            add(design["at"],"whoosh","gallery")
        for i,s in enumerate(scenes):
            if len(effects)>=(8 if plan["controls"]["sfx_intensity"]=="viral" else 5):
                break
            if s["sound"]=="none" or "Keep original" in s["applied"]:
                continue
            t = anchors.get(i)
            if t is None:
                t = next((a for a,b in windows if s["start"]<=a<s["end"]),None)
            if s["sound"]=="whoosh" and "Motion title" in s["applied"] and report.get("status")!="local_model":
                s["sound"]="pop"
            if t is not None and add(t,s["sound"],s["role"]):
                s["applied"].append(s["sound"])
        plan["sfx"] = sorted(effects,key=lambda x:x["at"])
