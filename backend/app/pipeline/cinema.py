"""Speech-led title sequencing. All timings after cuts and speed, in seconds."""
from collections import Counter
import re
from app.pipeline.story_beats import beats, _STOP
from app.pipeline.captions import format_ass_time

STYLES=("lagoon","saffron")
# Neutral subjects, never a reconstructed claim or unattributed statistic.
_SKIP = _STOP | set("""then going there every were very more thing first really with should kaafi just so like
ek jo bhi karna ho tum jab sab main mera mere liye hota tha bahut kuch gaya gaya hai mere aap sath nahi nahi
agar mujhe uske baad hoga kaha kya only karna kabhi tarah tab kiya apne raha rahi dekho hoon toh karni the
gaya tha apna ye jo ke liye aur gaya toh lekin mai maine mujhe wala yaha log bhi aapko rahe ho aana raha
laga bahut karte baat mein karne rha time mere kya diya hoon kaise karna karke matlab toh kya laga jab
आप मुझे अपने मेरे अगर जो जब पर एक भी हम यह नहीं अब कुछ लोग लेकिन तो बहुत था तरह में मेरी आपको कर आज
बात आया रहा रहा लिया से लिए रहा जाना कभी बाद अपने अपनी मैंने यहाँ सारी वही वाले बताऊंगा कह नहीं चली
वो अपनी ये आप इसलिए वहां जैसे कोई करना यहाँ क्या रही उनको कैसे उस फिर भी देना होते अभी हैं होता दिया
सिर्फ चाहिये बिल्कुल चाहिए करना पहले आता सकता मुझे करता किया तो तभी मैं करते पता चला होने जाना
सीखने भी मुझे शायद करते बोल वो मुझे चाहिए उससे उसमें उनको हमारे हमारे जहां साथ पूरा इसे होता था
लिये यहाँपर छोड़ते छोड़ना करना करेंगे मुझा रहे एक्चुली एक्चुअली यहाँपर यहांपर जाने जैसी गाईस गाइस करियरवाले निकलो जाएगी हाँ बहुत अच्छी चला लेकिन सिर्फ हमें यहाँ तब मुझा लिये तो एक्चुलि शुरू होती बताऊंगा हुआ तुम्हारे लिए बताया बोलते बारी जब कौन सारी कहाँ कुछ कि jayegi jayega hogi jahaan saal teen jao jaao bahut guys gaais aao chaliye lekin plan pehle video really finally actually saare rahe minute dekhne pehle chalo soch lene dekh dekho bahut kabhi munit bataunga ekdam main yahan please their earlier also wrong nahin really going guys बातें आना उनको होती यही जैसे लगा अपनी उसका और तक पर सब कुछ ऐसे रहे जिससे करनी उनके तो
years minute minutes think बहुत चीजें जिन बातों because hey don't phir hogi soch aapke yahan""".split())
_PHRASE = re.compile(r"^(?:social media|education loan|ground reality|content creator|first client|credit card|full time|part time|सोशल मीडिया|एजुकेशन लोन|ग्राउंड रियलिटी|घर छोड़|important decision|higher education|family savings|life lessons|नई शुरुआत)$",re.I)
def clean(token):
    return str(token).translate(str.maketrans("","","{}\\")).strip(".,!।?:;…\"'“”‘’ -\r\n\t")[:42]

def script_hi(text):
    return bool(re.search(r"[\u0900-\u097f]",text))

def plan(pack, segments, keeps, speed, length, words):
    arcs=beats(segments,keeps)
    terms=Counter(clean(w).casefold() for _,w in words)
    options=[]
    for i,(t,raw) in enumerate(words):
        token=clean(raw)
        if not token or len(token)>20:
            continue
        pair=token+" "+clean(words[i+1][1]) if i+1<len(words) and words[i+1][0]-t<.8 else ""
        phrase=bool(_PHRASE.fullmatch(pair))
        if not phrase and (token.casefold() in _SKIP or len(token)<(3 if script_hi(token) else 4)
                           or any(c.isdigit() for c in token)):
            continue
        label=pair if phrase else token
        if len(label)>28 or re.search(r"[\u0370-\u06ff]",label):
            continue
        role=next((b.role for b in arcs if b.start-.01<=t*speed<b.end),"context")
        weight=(6 if phrase else 0)+min(3,terms[token.casefold()])+min(10,len(label))*.24
        if token.casefold() in {"करियर","career","पढ़ाई","जिंदगी","ज़िंदगी","जिन्दगी","savings","family","परिवार","education","experiences","sacrifices","skills","बचत","सपने","सपना"}:
            weight+=2.2
        weight+={"reason":1.4,"contrast":1.6,"reveal":2,"example":1,"evidence":1.5}.get(role,0)
        options.append((t,label,weight,role))

    used=set()
    def pick(lo,hi,ideal):
        possible=[q for q in options if lo<=q[0]<=hi and q[1].casefold() not in used]
        if not possible:
            return None
        at,label,_,role=max(possible,key=lambda q:q[2]-abs(q[0]-ideal)*.3)
        used.add(label.casefold())
        return dict(start=round(at,3),text=label,role=role)
    lead=pick(0,min(2.6,length-.45),.5)
    target=pack.at if pack.at is not None else min(6.4,length*.34)
    if pack.at is not None and pack.at>=length:
        raise ValueError("Move the photo sequence inside the cut.")
    gallery=pick(max(2.6,target-2.2),min(length-2,target+3.5),target) if pack.cards else None
    at=pack.at if pack.at is not None else (gallery or {}).get("start",target)
    title=pack.headline.strip() or (gallery or {}).get("text") or (lead or {}).get("text") or ""
    art=dict(**pack.model_dump(exclude={"at"}),at=round(at,3),manual_at=pack.at is not None,
             duration=round(length,4),text=title,insert_role=(gallery or {}).get("role","context"),
             opening=(lead or {}).get("text",""),beats_fx=[])
    if not pack.emphasis:
        return art
    # Keep event budget bounded for long recordings and reserve the end prompt.
    bound=length-(4 if pack.keyword else 1.6 if pack.handle else .15)
    time=at+3.3 if pack.cards else 3.1
    if pack.cards and at>7.5:
        early=pick(2.5,at-2,3.4)
        if early:art["beats_fx"].append(early)
    # Rank globally before spacing. A weak word at the end of a fixed
    # window must not crowd out a strong phrase in the next clause.
    later=sorted((item for item in options if time<=item[0]<=bound-1.4),
                 key=lambda item:-item[2])
    for onset,label,weight,role in later:
        if len(art["beats_fx"])>=7:
            break
        if label.casefold() in used or weight<2.5:
            continue
        if any(abs(c["start"]-onset)<3.2 for c in art["beats_fx"]):
            continue
        used.add(label.casefold())
        art["beats_fx"].append(dict(start=round(onset,3),text=label,role=role))
    art["beats_fx"].sort(key=lambda c:c["start"])
    if pack.accent_text.strip() and bound>4:
        point=round(bound*.72,3)
        if pack.cards and at-1.6<point<at+2.8:
            point=at+3
        if point+1.25<bound:
            art.update(accent_at=point,accent_word=pack.accent_text.strip())
            art["beats_fx"]=[c for c in art["beats_fx"] if abs(point-c["start"])>1.65]
    for cue in art["beats_fx"]:
        key=cue["text"]
        if key in pack.phrases:
            cue.update(source=key,text=clean(pack.phrases[key])[:32])
    return art


def align_titles(plan):
    design=plan.get("design") or {}
    if design.get("id") not in STYLES:
        return
    # Do not obscure a creator's locked or hand-written titles.
    bounds=[(t["start"],t["start"]+t["seconds"]) for t in plan.get("title_fx",[])]
    design["beats_fx"]=[b for b in design.get("beats_fx",[]) if
                        all(b["start"]+1.4<=l or b["start"]>=r for l,r in bounds)]


def write_script(design,folder,duration):
    """ASS keeps Hindi shaping intact in libass on Windows without Pillow RAQM."""
    from app.pipeline.title_fx import TitleFX,script
    header=script(TitleFX(text="TYPE",behind=False)).split("Dialogue:",1)[0]
    lines=[header]
    ocean=design["id"]=="lagoon"
    accent="&H00FFEB5B" if ocean else "&H00509EFF"
    white="&H00F3FAFF"
    deep="&H00251810"
    reduced=design.get("reduced")
    def emit(z,a,b,tags,body):
        if min(duration,b)<=max(a,0):return
        lines.append(f"Dialogue: {z},{format_ass_time(a)},{format_ass_time(min(duration,b))},Hero,,0,0,0,,{{{tags}}}{body}\n")
    def title(a,b,x,y,raw,size,color,kind="hero",slant=0,width=910):
        text=" ".join(clean(raw).split())
        if not text:return
        devanagari=script_hi(text)
        family="Noto Sans Devanagari" if devanagari else ("Georgia" if kind=="serif" else "Outfit")
        if not devanagari and kind=="hero":text=text.upper()
        from app.pipeline.pack_motion import font
        face=font("hindi" if devanagari else "serif" if kind=="serif" else "heavy",100)
        scale=min(size,round(width*sum(face.getmetrics())/max(face.getlength(text),1)))
        anim=(rf"\pos({x},{y})\fad(130,120)" if reduced else
              rf"\move({x},{y+62},{x},{y},0,235)\fad(70,135)\blur10\fscx86\fscy86"
              r"\t(0,200,0.55,\blur0\fscx103\fscy103)\t(200,370,\fscx100\fscy100)")
        emit(6,a,b,anim+rf"\an5\fn{family}\fs{scale}\frz{slant}\1c{color}\3c{deep}\bord2\shad3"
             +(r"\i1" if kind=="serif" else "")+(r"\b1" if devanagari or kind=="hero" else ""),text)
    def rule(a,b,x,y,width,color):
        tags=rf"\an7\pos({x},{y})\bord0\shad0\1c{color}\fad(55,110)\p1"
        if not reduced:tags+=r"\fscx2\t(0,310,0.55,\fscx100)"
        emit(5,a,b,tags,f"m 0 0 l {width} 0 {width} 6 0 6")
    if design.get("cards"):
        t=design["at"]
        end=t+min(2.6,max(1.2,design["duration"]*.21))
        title(t+.08,end,540,300,design.get("headline") or design.get("text",""),173,white,"hero" if ocean else "serif",-2 if ocean else 0)
        rule(t+.13,end,388,414,304,accent)
    if design.get("emphasis",True):
        cues=design.get("beats_fx",[])[:8]
        if design.get("accent_word"):
            cues=cues+[dict(start=design["accent_at"],text=design["accent_word"],manual=True)]
        for i,cue in enumerate(cues):
            if not cue.get("text"):continue
            t=max(0,float(cue["start"]))
            b=min(t+1.37,duration)
            if t>=b:continue
            y=255 if design.get("accent_position")=="upper" else 1165
            alternate=(i%2==1 or cue.get("role") in ("contrast","reveal"))
            title(t,b,540,y,cue["text"],164,accent if alternate else white,"serif" if alternate else "hero",3 if alternate else 0)
            rule(t+.11,b,409,y+105,262,white if alternate else accent)
    (folder/"cinema.ass").write_text("".join(lines),encoding="utf8")


def insert_layers(key,images,start,end,custom):
    from PIL import Image,ImageDraw,ImageOps
    import numpy as np
    from app.pipeline.pack_motion import lettering, surface, with_shadow
    ocean=key=="lagoon"
    ink="#66F7EB" if ocean else "#FFA459"
    y,x=np.mgrid[0:1600:4,0:900:4]
    light=np.exp(-(((x-(190 if ocean else 770))/545)**2+((y-710)/752)**2))
    a,b=((8,15,36),(15,112,128)) if ocean else ((29,12,22),(173,51,19))
    plate=Image.fromarray((np.array(a)+(np.array(b)-a)*light[:,:,None]).astype("uint8")).resize((900,1600)).convert("RGBA")
    d=ImageDraw.Draw(plate)
    for i in range(8):
        d.arc((-360-i*35,381-i*40,1160+i*32,1314+i*32),197,360,fill="#367B94" if ocean else "#853B24",width=2)
    lettering(d,(450,100),"F I E L D   N O T E S" if ocean else "M O T I O N    /    0 1","body",23,690,ink)
    yield plate,450,800,start,end,0,0
    for i,sign in enumerate((-1,1)):
        panel=Image.new("RGBA",(319,587),"#FBF0D8" if not ocean else "#E6FFFA")
        shot=ImageOps.fit(images[i%len(images)],(301,500),centering=(.5,.4))
        panel.paste(ImageOps.colorize(ImageOps.grayscale(shot),"#142235" if ocean else "#2A151B",ink),(9,9))
        for j in range(9):
            ImageDraw.Draw(panel).rectangle((16+33*j,539,34+33*j,552),fill="#1F2126")
        yield with_shadow(panel,-sign*(13 if ocean else 8)),450+sign*264,747,start+.08+i*.09,end,-sign*300,355
    if custom:
        photo=ImageOps.expand(ImageOps.fit(images[-1],(448,674)),10,"white").convert("RGBA")
        yield with_shadow(photo,2),450,731,start+.24,end,0,454
    badge=surface(300,70)
    ImageDraw.Draw(badge).rounded_rectangle((0,0,299,69),34,fill=ink)
    lettering(ImageDraw.Draw(badge),(150,35),"IN FOCUS" if ocean else "ON RECORD","body",31,245,"#161729")
    yield badge,450,1132,start+.34,end,0,124


def live_insert(design,filters,previous,w,h,duration):
    """Use the same time base as the cut. The card contains live video."""
    start=design.get("at",0)
    stop=min(duration-.08,start+min(2.6,max(1.2,design["duration"]*.21)))
    scale=min(w/900,h/1600)
    sw,sh=round(222*scale)*2,round(335*scale)*2
    border=max(2,round(8*scale))
    progress=f"min(1,max(0,(t-{start+.15:.4f})/0.45))"
    move="0" if design.get("reduced") else f"pow(1-{progress},3)"
    angle="0" if design.get("reduced") else f"0.14*{move}-0.025+0.022*(t-{start:.3f})"
    filters.extend([
        f"[cinema_live]trim=start={start:.4f}:end={stop:.4f},scale={sw}:{sh}:force_original_aspect_ratio=increase,"
        f"crop={sw}:{sh},setsar=1,pad=iw+{2*border}:ih+{2*border}:{border}:{border}:white,format=rgba,"
        f"rotate=angle='{angle}':ow=iw*1.28:oh=ih*1.2:c=none,"
        f"fade=in:st={start+.12:.4f}:d=0.15:alpha=1,fade=out:st={stop-.16:.4f}:d=0.15:alpha=1[film]",
        f"[{previous}][film]overlay=x='(W-w)/2':y='(H-h)/2-{70*scale:.1f}+{338*scale:.1f}*{move}':"
        f"enable='between(t,{start:.4f},{stop:.4f})':repeatlast=0:eof_action=pass[spread]"
    ])
    return "spread"
