"""Apply reference rhythm and art direction within speech-aligned slots."""
from app.pipeline.title_fx import TitleFX


def readable(accent, paper):
    def rgb(value):
        return [int(value[i:i+2],16) for i in (1,3,5)]

    def luminance(channels):
        return sum(k*((x/255+.055)/1.055)**2.4 for k,x in zip((.2126,.7152,.0722),channels))

    bg = luminance(rgb(paper))
    target = 0 if bg>.18 else 255
    for step in range(11):
        mix = [round(x+(target-x)*step/10) for x in rgb(accent)]
        fg = luminance(mix)
        if (max(bg,fg)+.05)/(min(bg,fg)+.05)>=4.5 or step==10:
            return "#%02X%02X%02X"%tuple(mix)


def arrange(plan, report, style, duration, speed):
    report["reference_style"] = style
    scenes = report["scenes"]
    for scene in scenes:
        actions = scene["applied"]
        scene["composition"] = ("cutaway" if "B-roll" in actions else
                                "film_card" if "Film card" in actions else "original_shot")
    locks = plan.get("locks") or {}
    design = plan.get("design") or {}
    if not plan["layers"].get("titles",True) or locks.get("titles") or design.get("reduced"):
        return
    titles = plan.setdefault("title_fx",[])
    family = style["family"]
    font = {"paper":"Outfit","noir":"Georgia","punch":"Anton"}[family]
    paper = style["background"]
    accent = readable(style["accent"],paper)
    pace = style["pace"]
    energy = style["energy"]
    holds = [(b["start"]/speed,b["end"]/speed) for b in plan.get("broll",[])]
    holds.extend((z["start"]/speed,z["end"]/speed) for z in plan.get("zooms",[]))
    if design.get("cards"):
        holds.append((design["at"],design["at"]+min(2.6,max(1.2,duration*.21))))
    if design.get("accent_word"):
        holds.append((design["accent_at"]-.12,design["accent_at"]+1.4))
    if design.get("keyword") or design.get("handle"):
        holds.append((duration-(3.9 if design.get("keyword") else 1.35),duration))
    holds.extend((c["start"],c["start"]+1.4) for c in design.get("beats_fx",[]) if c.get("text"))
    holds.extend((s["start"],s["end"]) for s in scenes
                 if s.get("visual",{}).get("kind") in ("screen","action"))
    last = scenes[-1]
    end = min(duration,last["end"])
    start = round(end-1.24,3)
    if (last["role"]=="reveal" and last.get("phrase") and len(last["phrase"])<=18
            and not last["applied"] and 0<=start<=min(7200,last["start"]) and len(titles)<5
            and not any(a<end and b>start for a,b in holds)
            and all(t["start"]+t["seconds"]+.45<=start for t in titles)):
        cue = TitleFX(text=last["phrase"],start=start,seconds=1.23,behind=False,
                      face_safe=True,position=61,size=79,font=font,finish="shadow",
                      motion="rise",color="#FFF8E9")
        titles.append(dict(cue.model_dump(),directed=True))
        last["composition"]="closing_line"
        last["applied"].append("Motion title")
    for title in titles:
        if not (title.get("directed") or title.get("auto_text") and not design.get("headline")):
            continue
        at = title["start"]
        scene = next((s for s in scenes if s["start"]<=at<s["end"]),None)
        if not scene or title["seconds"]<1 or (at==start and last["composition"]=="closing_line"):
            continue
        # Keep the original speech anchor. Never extend through another effect.
        limit = min([scene["end"],duration]+[a-.12 for a,b in holds if a>at]+
                    [t["start"]-.12 for t in titles if t["start"]>at])
        if limit-at>=1:
            title["seconds"] = round(min(limit-at,max(1.15,pace*.78, len(title["text"])*.105),3.2),3)
        title.update(font=font,motion="fade" if family=="noir" else
                     "slam" if energy>.65 else "rise" if scene["role"]=="hook" else "glide")
        if title.get("editorial") and title.get("motif") and title.get("behind"):
            motif = title["motif"]
            layout = {"finance":"right","career":"right","study":"left","travel":"left"}.get(motif,"center")
            title.update(layout=layout,paper=paper,color=accent,palette="",finish="solid",
                         position=13,tilt=-2 if family=="paper" else 0)
            scene["composition"] = motif+"_portrait_"+layout
        else:
            title.update(position=13 if style["type_position"]=="upper" else 61,
                         face_safe=True,finish="shadow",color="#FFF8E9")
            scene["composition"]="spoken_highlight"
    if plan["layers"].get("sfx") and not locks.get("sfx"):
        for effect in plan.get("sfx",[]):
            if effect.get("id","").startswith("director_"):
                effect["volume"]=round(.14+.11*energy,3)
