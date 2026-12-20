"""Read-only export checks. All reported times are seconds in the edited video."""
from bisect import bisect_left
from collections import Counter
from app.pipeline.captions import _build_ass_style_config, _resolve_caption_words, caption_groups


def preflight(clip, segments):
    speed = clip["speed"]
    keeps = clip["keep_segments"]
    length = clip["duration"]
    plan = clip.get("edit_plan") or {}
    layers = plan.get("layers") or {}
    warnings = {}
    counts = Counter()

    def flag(key, at, message):
        counts[key] += 1
        when = round(min(max(0, at), max(0, length-.05)), 3)
        if key not in warnings or when < warnings[key]["at"]:
            warnings[key] = dict(code=key, at=when, message=message)

    # Only known word boundaries are reliable enough for cut and recognition checks.
    speech = [w for seg in segments if seg.get("end",0)>keeps[0][0] and seg.get("start",0)<keeps[-1][1]
              for w in seg.get("words") or [] if w.get("end") is not None and w.get("start") is not None]
    subs = layers.get("captions", True)
    manual = clip.get("custom_captions")
    edges = []
    elapsed = 0
    for left, right in keeps:
        span = (right-left)/speed
        if span < .32 and len(keeps)>1:
            flag("flash",elapsed,"Very short cut. Check for an unintended flash.")
        edges.append((left,right,elapsed))
        elapsed += span
    ends = [right for _,right,_ in edges]
    for w in speech:
        ws,we = w["start"],w["end"]
        i = bisect_left(ends,ws+.001)
        while i<len(edges) and edges[i][0]<we:
            a,b,t = edges[i]
            if ws+.055<a<we-.055 or ws+.055<b<we-.055:
                flag("mid_word",t if ws<a<we else t+(b-a)/speed,"Cut inside a spoken word. Listen and adjust the trim.")
            if subs and manual is None and w.get("probability") is not None and w["probability"]<.5:
                flag("confidence",t+max(ws-a,0)/speed,"Low speech confidence. Verify the wording against the audio.")
            i += 1

    style = _build_ass_style_config(clip.get("subtitle_style"),clip.get("custom_subtitle_style"))
    cues = []
    if subs:
        size = max(1,int((clip.get("custom_subtitle_style") or {}).get("chunk_size") or style.get("chunk_size") or (1 if clip.get("subtitle_style") in ("big_center_word","impact_1word") else 4)))
        for seg in manual if manual is not None else segments:
            if seg["end"]<=keeps[0][0] or seg["start"]>=keeps[-1][1] or not seg.get("enabled",True):
                continue
            words = _resolve_caption_words(seg) if manual is not None else seg.get("words") or _resolve_caption_words(seg)
            mapped = []
            for edge in range(bisect_left(ends,seg["start"]), len(edges)):
                a,b,t = edges[edge]
                if seg["end"]<=a:
                    break
                if seg["start"]>=b:
                    continue
                for w in words:
                    x,y = max(a,w["start"]),min(b,w["end"])
                    if y>x and w["end"]>a+.01 and w["start"]<b-.01:
                        mapped.append((t+(x-a)/speed,t+(y-a)/speed,w["word"]))
            step = max(1,len(mapped)) if manual is not None else size
            for chunk in caption_groups(mapped,step):
                start,end = chunk[0][0],chunk[-1][1]
                text = " ".join(w[2].strip() for w in chunk)
                if end-start<.11 or (len(text)>12 and len(text)>31*(end-start)):
                    flag("reading_speed",start,"Fast caption. Check reading time or shorten the text.")
                cues.append((start,end))
        last = 0
        for a,b in sorted(cues):
            if a < last-.045:
                flag("overlap",a,"Two captions overlap. Adjust their timing.")
            last = max(last,b)
        if manual is None and speech and not cues:
            flag("missing",0,"No captions were mapped. Check speech timing.")

    graphics = []
    if layers.get("titles", True):
        for title in plan.get("title_fx") or []:
            start = title.get("start",0)
            graphics.append((start,start+title.get("seconds",0),title.get("position",50)))
        design = plan.get("design") or {}
        if design.get("cards") and design.get("at") is not None:
            t=design["at"]
            graphics.append((t,t+min(2.6,max(1.2,length*.21)),None))
        for cue in design.get("beats_fx",[]):
            if cue.get("text"):
                graphics.append((cue["start"],cue["start"]+1.37,13 if design.get("accent_position")=="upper" else 61))
        if design.get("accent_word") and design.get("accent_at") is not None:
            t=design["accent_at"]
            graphics.append((t-.12,t+1.24,63 if design.get("accent_position","lower")=="lower" else 13))
    lane = {2:100-style.get("margin_v",180)/19.2-3,5:50,8:style.get("margin_v",180)/19.2+3}.get(style.get("alignment",2),80)
    for i,(a,b,y) in enumerate(graphics):
        if a>=length or b<=0:
            flag("outside",a,"Graphic outside this cut. Move it into the clip.")
            continue
        if y is not None and abs(y-lane)<10:
            for x,z in cues:
                if min(b,z)-max(a,x)>.12:
                    flag("caption_lane",max(a,x),"Graphic near captions. Check placement in the preview.")
                    break
        for x,z,other in graphics[:i]:
            if min(b,z)-max(a,x)>.16 and (y is None or other is None or abs(y-other)<12):
                flag("graphics",max(a,x),"Graphics share a screen area. Check their timing and placement.")
        if layers.get("broll"):
            for shot in plan.get("broll") or []:
                x,z=shot["start"]/speed,shot["end"]/speed
                if min(b,z)-max(a,x)>.16 and (y is None or y<50):
                    flag("cutaway",max(a,x),"Cutaway under a graphic. Check visibility.")
    return dict(cues=len(cues),ranges=len(keeps),graphics=len(graphics),
                issues=sorted([dict(item,count=counts[k]) for k,item in warnings.items()],key=lambda v:v["at"]))
