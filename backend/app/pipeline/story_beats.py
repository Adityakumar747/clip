"""Extractive story cues on the retained timeline, before playback speed."""
import re
from dataclasses import dataclass

_RULES = [
    ("cta", "subscribe|follow karo|follow karein|follow me|share karo|save kar lo|शेयर करें|सेव कर|कमेंट करो|comment|share this|save this|link in|कमेंट|सब्सक्राइब|फॉलो"),
    ("example", "for example|for instance|imagine|such as|example ke|misaal|misal|मिसाल|मान लीजिए|jaise ki|jaise|maan lo|उदाहरण|जैसे|मान लो"),
    ("contrast", "but|however|instead|except|lekin|magar|parantu|jabki|phir bhi|fir bhi|iske bawajood|on the other hand|फिर भी|जबकि|परंतु|लेकिन|मगर|बल्कि"),
    ("reveal", "finally|and so|result|turns out|that's why|therefore|isliye|isi liye|isiliye|is liye|is wajah se|tab jaake|iska matlab|nateeja|natija|solution|samadhan|सबक|समाधान|इसका मतलब|इसीलिए|यही वजह|इसलिए|नतीजा|आखिर"),
    ("reason", "because|reason|since|kyunki|kyuki|kyu ki|kyun ki|kyonki|wajah|vajah|karan|कारण|क्यूंकि|क्यों कि|क्योंकि|वजह"),
    ("action", "try|start|choose|open|step|use|first step|next step|should|pehle|sabse pehle|chahiye|chahie|karna hoga|pehla point|kijiye|karo|चाहिए|कीजिये|पहला पॉइंट|करो|करें|पहले|कीजिए"),
    ("evidence", "crores|rupees|dollars|rupaye|hazaar|hazar|sau|हज़ार|हजार|रुपये|डॉलर|फीसदी|percent|times|lakh|crore|million|thousand|hundred|प्रतिशत|लाख|करोड़"),
]
_PATTERNS = [(role, re.compile(r"(?:^|\s)(?:"+terms+r")(?=$|[\s.,!?:।])",re.I)) for role,terms in _RULES]
_STOP = set(("the and that these this those for with you your are but from will would can get when what how why who "
             "into every have just about they their its was has there little because then not our here one like only "
             "hai hain aur mein nahi bhi kya jab toh kaise kyun lekin karo ki ko hai ye se "
             "है हैं और भी का में वो यह लिए नहीं तो से एक क्या कैसे और लेकिन क्योंकि").split())
_STOP.update("""main maine hum mere meri log yehi guys toh woh wahan yahan saare agar karo lekin
kyunki kyuki isliye aur mujhe your hain hoon kar kaise rahe raha karne kiya karte iska
अपने आपने आपको आपके उन्होंने यहां रहा रही रहे करते करना चाहिए उसका उसके मुझे हमने बहुत
मेरी मेरे अगर कैसे इसलिए बिल्कुल मतलब हूँ हूं हमारे सारी केवल वाली वाला""".split())

# Only split at an explicit change of thought. Bare "to" is also an English infinitive.
_PIVOT = re.compile(r"^(?:but|however|because|instead|for example|for instance|finally|and so|"
                    r"lekin|magar|jabki|kyunki|kyuki|kyonki|kyun ki|isliye|isiliye|isi liye|"
                    r"iska matlab|is wajah se|jaise ki|maan lo|phir bhi|sabse pehle|"
                    r"लेकिन|मगर|जबकि|क्योंकि|क्यों कि|इसलिए|इसीलिए|इसका मतलब|फिर भी|जैसे कि|मान लो|सबसे पहले)"
                    r"(?=$|[\s,।.!?])",re.I)
_CONDITION = re.compile(r"(?:^|\s)(?:agar|अगर|यदि|yadi|jab|जब)(?=$|\s)",re.I)


def role_of(text):
    role = next((k for k, p in _PATTERNS if p.search(text)), "context")
    if role in ("context","reveal") and re.search(r"\d",text):
        return "evidence"
    return role


def pivot(seq,index,chunk):
    if len(chunk)<3:
        return False
    head=" ".join(w["word"].strip() for w in seq[index:index+3])
    if _PIVOT.match(head):
        return True
    if re.match(r"^(?:toh|तो|tab|तब)(?:\s|$)",head,re.I):
        return bool(_CONDITION.search(" ".join(w[2] for w in chunk)))
    return False


@dataclass
class Beat:
    role: str
    text: str
    start: float
    end: float
    keywords: list[str]


def beats(segments, keep):
    result = []
    offset = 0
    for left, right in keep:
        chunk = []

        def flush():
            if not chunk:
                return
            text = " ".join(w[2] for w in chunk)
            role = role_of(text)
            if role=="context" and result and _CONDITION.search(result[-1].text) and re.match(r"^(?:तो|toh|tab|तब)\s",text,re.I):
                role="reveal"
            if not result:
                role = "hook"
            words = re.findall(r"[\w\u0900-\u0963]+", text)
            keys = list(dict.fromkeys(w for w in words if w.casefold() not in _STOP and (len(w)>2 or w.isdigit())))
            start, end = round(offset+chunk[0][0]-left,3), round(offset+chunk[-1][1]-left,3)
            if end > start:
                result.append(Beat(role,text,start,end,keys))
            chunk.clear()

        for seg in segments:
            if seg.get("start",left) >= right or seg.get("end",right) <= left:
                continue
            seq = seg.get("words") or []
            if not seq:
                flush()
                if left <= seg.get("start",left) and seg.get("end",right) <= right and seg.get("text","").strip():
                    chunk.append((seg.get("start",left),seg.get("end",right),seg["text"].strip()))
                    flush()
            for index,w in enumerate(seq):
                a, b, token = w["start"], min(right,w.get("end", w["start"]+.2)), w["word"].strip()
                if not token or not left <= a < b:
                    continue
                if chunk and (a-chunk[-1][1]>.65 or len(chunk)>=26 or pivot(seq,index,chunk)):
                    flush()
                chunk.append((a,b,token))
                if re.search(r"[.?!।;]$",token):
                    flush()
        flush()
        offset += right-left
    if len(result)>1 and result[-1].role=="context":
        result[-1].role="reveal"
    return result


def stock_choices(timeline, assets, limit):
    """Score distinct subjects within each spoken clause. Prefer specific evidence to generic opening mentions."""
    from app.pipeline.broll import _stock_terms
    candidates = []
    for asset in assets:
        tags = _stock_terms(asset["tags"]) - _STOP
        visual = asset.get("visual") or {}
        observed = _stock_terms(" ".join(list(visual.get("objects",{}))+visual.get("actions",[])))
        for beat in timeline:
            match = tags & _stock_terms(" ".join(beat.keywords))
            if not match:
                continue
            # Verbs and prepositions alone cannot identify an object or place.
            specific = match - {"goes","going","around","across","day","thing","use","bit","time","make","look","see",
                                "steady","motion","blue","red","orange","pink","purple","yellow","white",
                                "black","green","dark","bright"}
            if not specific:
                continue
            score = len(specific)*4 + {"example":3,"reason":2,"evidence":3,"reveal":1,"hook":-4}.get(beat.role,0)
            # Creator-approved tags gate matching. Vision breaks ties and adds
            # confidence without silently reinstating a rejected suggestion.
            score += min(2,len(specific & observed))*.85 + float(visual.get("quality",0))*.45
            if beat.role=="action" and "motion" in observed:
                score += .35
            candidates.append((score,beat,asset))
    chosen = []
    for _,beat,asset in sorted(candidates,key=lambda x:-x[0]):
        if any(q["local"]==asset or abs(q["edited"]-beat.start)<3.4 for q in chosen):
            continue
        chosen.append(dict(edited=beat.start,role=beat.role,query=asset["tags"],layout="fullscreen",local=asset))
        if len(chosen)>=limit:
            break
    return sorted(chosen,key=lambda q:q["edited"])


def orchestrate(plan, length, speed):
    """Reserve graphic windows, then accent only the cuts and movement that remain visible."""
    from app.pipeline.director import place_cutaways
    design = plan.get("design") or {}
    from app.pipeline.cinema import align_titles
    align_titles(plan)
    windows = [dict(t,behind=True) for t in plan.get("title_fx") or []]
    def reserve(start, seconds):
        windows.append(dict(start=start,seconds=seconds,behind=True))
    if design.get("cards"):
        reserve(design["at"],min(2.6,max(1.2,length/speed*.21)))
    if design.get("accent_word"):
        reserve(design["accent_at"]-.12,1.36)
    if design.get("keyword") or design.get("handle"):
        span = 3.9 if design.get("keyword") else 1.35
        reserve(length/speed-span,span)
    for cue in design.get("beats_fx",[]):
        if cue.get("text"):reserve(cue["start"],1.37)
    rolls = place_cutaways(plan["broll"],windows,length,speed)
    plan["broll"] = rolls
    occupied = [(r["start"],r["end"]) for r in rolls] + [(w["start"]*speed,(w["start"]+w["seconds"])*speed) for w in windows]
    def free(a,b):
        return all(b<=x or a>=y for x,y in occupied)
    zooms = [z for z in plan["zooms"] if free(z["start"],z["end"])]
    if plan["layers"]["zooms"]:
        for beat in plan["story"]["beats"]:
            if beat["role"] in ("hook","context","cta") or len(zooms)>=12:
                continue
            a = beat["start"]
            b = min(beat["end"],a+1.15*speed)
            if b-a>.55*speed and free(a,b) and all(abs(a-z["start"])>3.5*speed for z in zooms):
                zooms.append(dict(id=f"story_{len(zooms)}",start=a,end=round(b,3),scale=1.09,
                                  style="punch",trigger=beat["role"]))
    plan["zooms"] = sorted(zooms,key=lambda z:z["start"])
    if not plan["layers"]["sfx"]:
        return
    events = []
    def sound(at, kind, trigger):
        at = round(max(.04,at),3)
        if at<length-.25 and all(abs(at-e["at"])>=1.45*speed for e in events):
            events.append(dict(id=f"cue_{len(events)}",at=at,type=kind,volume=.24,trigger=trigger))
    if plan.get("title_fx"):
        sound(.1,"pop","hook")
    for r in rolls:
        sound(r["start"]-.08*speed,"whoosh",r.get("role","cutaway"))
    if design.get("cards"):
        sound(design["at"]*speed,"whoosh" if design.get("id") in ("saffron","lagoon") else "pop","gallery")
    if design.get("accent_word"):
        sound(design["accent_at"]*speed,"hit","emphasis")
    for cue in design.get("beats_fx",[]):
        if cue.get("text"):sound(cue["start"]*speed,"hit" if cue["role"]=="contrast" else "pop",cue["role"])
    for z in plan["zooms"]:
        sound(z["start"],"hit" if z.get("trigger")=="evidence" else "pop",z.get("trigger","zoom"))
    limit = 8 if plan["controls"]["sfx_intensity"]=="viral" else 4
    plan["sfx"] = sorted(events[:limit],key=lambda e:e["at"])
