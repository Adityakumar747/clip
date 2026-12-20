"""Build animated, editable packs from the cut's own frames and spoken words."""
import math
import re
from pathlib import Path
from typing import Literal
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter,ImageOps
from pydantic import BaseModel,Field

FONTS=Path(__file__).resolve().parents[2]/"assets/fonts"
PACKS=("sky","crimson","comment","evergreen","studio","podcast","explain","screen","editorial","proof","kinetic","story")
# paper, headline, ink, highlight, label
PALETTES={
    "sky":("#F2F6FF","#1253EF","#122242","#00CEC6","IN FOCUS"),
    "crimson":("#FFF3EB","#D9152C","#2A1618","#FF6E5F","THE STORY"),
    "comment":("#FBECEE","#FC2865","#231522","#F96490","IN THE MIX"),
    "evergreen":("#F6F0E4","#13503D","#172D23","#9DB970","FIELD NOTES"),
    "studio":("#241E24","#FFEAA8","#FFF4DD","#FFA55D","ON SET"),
    "podcast":("#131923","#54F4C9","#F6FAFF","#CADDE2","ON AIR"),
    "explain":("#FFF5D1","#362717","#221D1B","#FFD04D","BREAKDOWN"),
    "screen":("#161E3A","#A1EBFF","#E8F8FD","#8099FF","DETAIL"),
    "editorial":("#F1ECE3","#1B1D20","#383027","#BD8064","SEQUENCE"),
    "proof":("#20241F","#C9FA88","#FFFFFF","#6CA963","CLOSE UP"),
    "kinetic":("#161418","#FF5D30","#FFF8ED","#FFF8ED","IN MOTION"),
    "story":("#FAEDDF","#A34826","#302623","#F9CB53","THE MOMENT"),
}


class Pack(BaseModel):
    id:Literal["sky","crimson","comment","evergreen","studio","podcast","explain","screen","editorial","proof","kinetic","story"]
    headline:str=Field(default="",max_length=44)
    keyword:str=Field(default="",max_length=28)
    handle:str=Field(default="",max_length=45)
    cards:bool=True
    reduced:bool=False
    emphasis:bool=True
    accent_position:Literal["lower","upper"]="lower"
    accent_text:str=Field(default="",max_length=28)
    at:float|None=Field(default=None,ge=0,le=7200,allow_inf_nan=False)
    assets:list[str]=Field(default_factory=list,max_length=5)


STOP=frozenset("""this that more then your what when will from have just with these they about there
because really first watch want happens side little time things going here where before after move right
left start would could should keep again take like make starts need into वाले वाला अपने हमने कैसे हैं एक
karo karna wala kaise mujhe mere agar lekin aapko hain nahi bahut""".split())


def focus_words(words):
    """Prefer concrete words from intact sentences. Suppress numbers and conditional claims."""
    from app.pipeline.story_cut import _PROTECTED
    sentence=[]
    for i,(time,word) in enumerate(words):
        sentence.append((time,word))
        if i<len(words)-1 and not word.endswith((".","?","!","।")):
            continue
        line=" ".join(w for _,w in sentence)
        if not _PROTECTED.search(line) and "?" not in line:
            tokens=[(t,w.strip(".,“”?।!:;-")) for t,w in sentence]
            for j,(t,w) in enumerate(tokens):
                if not 4<=len(w)<=17 or w.casefold() in STOP or any(c.isdigit() for c in w) or " " in w:
                    continue
                prev=tokens[j-1][1] if j else ""
                phrase=(prev+" "+w if len(prev)>3 and prev.lower() not in STOP and len(prev+w)<17
                        and not any(c.isdigit() for c in prev) else w)
                yield t,phrase,w
        sentence=[]


def emphasis_art(pack,text):
    background,tone,ink,accent,label=PALETTES[pack]
    image=surface(900,285)
    d=ImageDraw.Draw(image)
    if pack=="crimson":
        d.rectangle((25,40,875,234),fill="#D3001D")
        d.rectangle((43,60,856,214),outline="#F97072",width=2)
        lettering(d,(450,127),text.upper(),"narrow",126,765,"#FFF3DC")
    elif pack in ("evergreen","story","editorial"):
        d.rounded_rectangle((45,54,855,222),radius=4,fill=background+"EE")
        lettering(d,(450,129),text,"serif",104,739,tone)
        d.arc((173,192,729,248),196,337,fill=ink,width=4)
    elif pack=="comment":
        return annotation(text)
    else:
        d.rounded_rectangle((41,52,858,226),radius=35,fill=background+"F0")
        lettering(d,(450,128),text.upper(),"heavy",109,760,tone)
        d.rounded_rectangle((382,209,518,220),5,fill=accent)
    return image

def plan_pack(pack,segments,keeps,speed):
    from app.pipeline.captions import map_source_time_to_edited
    length=sum(b-a for a,b in keeps)/speed
    words=[]
    for seg in segments:
        for w in seg.get("words") or [dict(word=seg["text"],start=seg["start"])]:
            time=map_source_time_to_edited(w["start"],keeps)
            if time is not None and any(a<=w["start"]<b for a,b in keeps):
                words.append((time/speed,w['word'].strip()))
    # Keep the original timing of the pack when exporting a short proof.
    aim=min(4.1,length*.33)
    beats=[t for t,w in words if aim-.45<t<aim+.55 and t<length-1.1]
    at=pack.at if pack.at is not None else min(beats,key=lambda t:abs(t-aim),default=aim)
    if pack.at is not None and at>=length:
        raise ValueError("Move the photo sequence inside the cut.")
    options=list(focus_words(words))
    nearby=[(t,label) for t,label,_ in options if at-1.5<=t<at+2.8]
    title=pack.headline.strip() or max(nearby,key=lambda pair: min(len(pair[1]),13)-abs(pair[0]-at)*.55,
                                          default=(0,""))[1]
    # Support an editable beat in the latter half of a reel, away from the opening and outro.
    extra={}
    if pack.emphasis and length>=10:
        aim=length*.68
        last=length-(4.9 if pack.keyword else 2.8)
        accents=[(t,w) for t,_,w in options if max(5,aim-2.25)<=t<=min(last,aim+1.95)
                 and (not pack.cards or t<at-1.8 or t>at+3.05) and w.lower() not in title.lower()]
        if accents or (pack.accent_text.strip() and aim<last and (not pack.cards or abs(aim-at)>3.05)):
            t,w=max(accents,key=lambda pair: min(len(pair[1]),10)-abs(pair[0]-aim)*2,default=(aim,""))
            extra=dict(accent_at=round(t,3),accent_word=pack.accent_text.strip() or w)
    return dict(**pack.model_dump(exclude={"at"}),at=round(at,3),duration=round(length,4),manual_at=pack.at is not None,
                text=title or PALETTES[pack.id][4].title(),**extra)


@lru_cache(maxsize=160)
def font(face,size):
    path={"heavy":"Outfit-Black.ttf","narrow":"Anton-Regular.ttf","body":"SpaceGrotesk-Bold.ttf",
          "serif":"C:/Windows/Fonts/georgiai.ttf","hindi":"NotoSansDevanagari.ttf","slant":"C:/Windows/Fonts/arialbi.ttf"}[face]
    path=FONTS/path
    if not path.exists():
        path=FONTS/"Montserrat-ExtraBold.ttf"
    f=ImageFont.truetype(str(path),size)
    try:
        axes=f.get_variation_axes()
        f.set_variation_by_axes([a["maximum"] if a["name"]==b"Weight" else a["default"] for a in axes])
    except (OSError,AttributeError):
        pass
    return f


def lettering(draw,xy,text,face,size,width,fill,anchor="mm"):
    if re.search(r"[\u0900-\u097f]",text):
        face="hindi"
    f=font(face,size)
    size=max(8,min(size,int(size*width/max(1,draw.textlength(text,font=f)))))
    f=font(face,size)
    draw.text(xy,text,font=f,fill=fill,anchor=anchor)
    return size


def surface(w,h):
    return Image.new("RGBA",(int(w),int(h)))


def paper(pack):
    paper,tone,ink,accent,_=PALETTES[pack]
    # Fade the paper out before the caption baseline.
    w,h=900,1520
    image=Image.new("RGBA",(w,h),paper)
    d=ImageDraw.Draw(image)
    if pack in ("sky","comment","proof","explain","screen"):
        for y in range(14,h,28):
            for x in range(14,w,28):
                d.ellipse((x-1,y-1,x+1,y+1),fill=accent+"43")
    if pack in ("evergreen","story","editorial"):
        d.rectangle((29,29,w-30,1222),outline=ink,width=2)
        for x in range(45,860,38):
            d.line((x,108,x+12,108),fill=ink,width=2)
    if pack in ("comment","crimson","kinetic"):
        for i in range(3):
            y=480+57*i
            d.arc((-260,y,1060,y+560),158,359,fill=accent,width=3)
    if pack in ("studio","podcast","proof","screen"):
        for i in range(0,900,16):
            amp=int(88*(.4+abs(math.sin(i*.016)))*abs(math.cos(i*.08)))
            d.rounded_rectangle((i,700-amp,i+5,700+amp),radius=2,fill=accent)
    for x in (58,842):
        for y in (157,1112):
            d.line((x-11,y,x+11,y),fill=tone,width=3)
            d.line((x,y-11,x,y+11),fill=tone,width=3)
    alpha=np.clip((1450-np.arange(h))/265,0,1)*255
    image.putalpha(Image.fromarray(np.broadcast_to(alpha[:,None],(h,w)).astype('uint8')))
    return image


def heading(pack,text):
    paper,tone,ink,accent,label=PALETTES[pack]
    im=surface(900,470)
    d=ImageDraw.Draw(im)
    lettering(d,(450,85),"  ".join(label),"body",21,680,ink)
    if pack in ("sky","crimson","comment","kinetic"):
        d.rounded_rectangle((390,139,510,148),5,fill=tone)
    serif=pack in ("evergreen","editorial","story")
    face="serif" if serif else "slant" if pack=="crimson" else "heavy" if pack in ("sky","comment","podcast") else "narrow"
    text=text if serif else text.upper() if pack in ("comment","kinetic","screen","proof","studio","explain") else text.title()
    if pack=="sky":
        mask=Image.new("L",im.size)
        lettering(ImageDraw.Draw(mask),(450,265),text,face,202,808,255)
        colors=np.array([[26,55,250],[0,213,228]])
        strip=np.linspace(colors[0],colors[1],900).astype("uint8")
        im.paste(Image.fromarray(np.broadcast_to(strip[None,:,:],(470,900,3))),(0,0),mask)
    else:
        lettering(d,(450,265),text,face,194,798,tone)
    if pack=="comment":
        d.arc((78,178,820,381),-138,212,fill=ink,width=4)
        d.line((790,315,827,370,779,361),fill=ink,width=5)
    return im


def picture(image,pack,index):
    paper,tone,ink,accent,label=PALETTES[pack]
    w,h=392,556
    polaroid=pack in ("evergreen","editorial","story")
    border=14 if polaroid else 6
    radius=6 if polaroid else 33
    bottom=67 if polaroid else border
    card=surface(w,h)
    d=ImageDraw.Draw(card)
    d.rounded_rectangle((0,0,w-1,h-1),radius,fill="#FFFDF7" if polaroid else tone if pack in ("crimson","proof") else "white")
    crop=ImageOps.fit(image,(w-border*2,h-border-bottom),centering=(.5,.39))
    mask=Image.new("L",crop.size)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,crop.width-1,crop.height-1),max(0,radius-border),fill=255)
    card.paste(crop,(border,border),mask)
    if polaroid:
        lettering(d,(27,515),f"FRAME   /   {index+1:02d}","body",20,225,ink,"lm")
        d.ellipse((332,508,348,524),fill=tone)
    else:
        d.rounded_rectangle((22,24,87,65),21,fill="#11131DEF")
        lettering(d,(54,44),f"{index+1:02d}","body",22,48,"white")
    return card


def with_shadow(im,angle):
    im=im.rotate(angle,resample=Image.Resampling.BICUBIC,expand=True)
    frame=surface(im.width+80,im.height+100)
    shadow=Image.new("RGBA",im.size,"#231923")
    shadow.putalpha(im.getchannel("A").point(lambda a:a*.33))
    frame.alpha_composite(shadow,(40,53))
    frame=frame.filter(ImageFilter.GaussianBlur(18))
    frame.alpha_composite(im,(40,28))
    return frame


def frame_at(source,second):
    cap=cv2.VideoCapture(str(source))
    try:
        fps=cap.get(cv2.CAP_PROP_FPS) or 25
        total=cap.get(cv2.CAP_PROP_FRAME_COUNT)
        cap.set(cv2.CAP_PROP_POS_FRAMES,max(0,min(int(total)-2,int(second*fps))))
        ok,frame=cap.read()
        if not ok:
            cap.set(cv2.CAP_PROP_POS_FRAMES,0)
            ok,frame=cap.read()
        if not ok:
            raise ValueError("Unable to read a frame for the photo sequence.")
        return Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
    finally:
        cap.release()


def bubble(pack,text,closing=False):
    _,tone,ink,accent,_=PALETTES[pack]
    im=surface(900,156)
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((42,16,858,141),63,fill="#12131DF5" if closing else "#FCFBFAFA",outline="#EAE8E733",width=2)
    d.ellipse((57,31,151,125),fill=tone)
    if closing:
        d.rounded_rectangle((80,53,128,101),13,outline="white",width=5)
        d.ellipse((93,66,115,88),outline="white",width=4)
        d.ellipse((113,60,118,65),fill="white")
    else:
        d.line([(82,80),(99,96),(125,61)],fill="white",width=8)
    lettering(d,(182,77),text,"body",47,565,"#FFFFFF" if closing else "#14131A","lm")
    d.line((771,78,816,78),fill=tone,width=6)
    d.line([(796,57),(817,78),(796,99)],fill=tone,width=6)
    return im


def red_cover(image,text):
    # Monochrome duotone plate and a separate tilted full-colour film negative.
    crop=ImageOps.fit(image,(900,1420),centering=(.5,.42))
    plate=ImageOps.colorize(crop.convert("L"),"#560312","#FF4032").convert("RGBA")
    plate.putalpha(Image.fromarray(np.broadcast_to(np.clip((1410-np.arange(1420))*1.4,0,255)[:,None],(1420,900)).astype("uint8")))
    d=ImageDraw.Draw(plate)
    for i in range(0,900,6):
        d.line((i,0,i,1260),fill="#27010125")
    strip=surface(900,450)
    d=ImageDraw.Draw(strip)
    d.rectangle((63,104,839,107),fill="#FFF5E4")
    lettering(d,(64,73),"STUDIO     /     01","body",26,302,"#FFF5E4","lm")
    lettering(d,(833,73),"BEHIND THE SCENES","body",26,350,"#FFF5E4","rm")
    lettering(d,(450,246),text.upper(),"narrow",218,810,"#FFF7DE")
    film=Image.new("RGBA",(546,754),"#151417")
    film.paste(ImageOps.fit(image,(464,674),centering=(.5,.39)),(41,40))
    d=ImageDraw.Draw(film)
    for y in range(51,705,47):
        for x in (8,516):
            d.rounded_rectangle((x,y,x+20,y+28),4,fill="#FFEBD3")
    lettering(d,(273,730),"F R A M E    0 1      •      C O L O R","body",17,430,"#FFF7DE")
    return plate,strip,film


def annotation(text):
    sticker=surface(858,270)
    d=ImageDraw.Draw(sticker)
    for y in (47,86,119,153):
        d.line((44,y+31,796,y-20),fill="#FF1C83",width=58)
    lettering(d,(411,106),text.upper(),"heavy",123,682,"white")
    d.line((67,216,316,205,643,212,565,237,764,225),fill="white",width=7)
    return sticker


def typed(text,last):
    bar=surface(825,160)
    d=ImageDraw.Draw(bar)
    d.rounded_rectangle((0,0,824,141),71,fill="white")
    d.ellipse((18,17,122,121),fill="#171318")
    d.ellipse((46,38,94,86),fill="white")
    d.pieslice((31,86,110,153),180,360,fill="white")
    lettering(d,(149,70),text+("" if last else "|"),"body",46,504,"#1E191F","lm")
    d.ellipse((689,17,799,125),fill="#FF1179")
    d.line((715,72,773,72),fill="white",width=8)
    d.line((746,43,774,72,746,99),fill="white",width=8)
    return bar


def journal():
    sheet=paper("evergreen")
    d=ImageDraw.Draw(sheet)
    for y in range(365,1190,49):
        d.line((44,y,856,y),fill="#DDD7CA",width=2)
    for x in (630,658,686):
        d.ellipse((x,1129,x+12,1141),fill="#13503D")
    d.arc((545,835,810,1101),-71,158,fill="#13503D",width=5)
    d.line((536,947,556,918,579,945),fill="#13503D",width=6)
    return sheet


def tape():
    im=Image.new("RGBA",(218,54),"#CEB792BF")
    d=ImageDraw.Draw(im)
    for i in range(0,218,9):
        d.line((i,2,i-8,54),fill="#A997723A")
    return im.rotate(-11,resample=Image.Resampling.BICUBIC,expand=True)


def selected_time(ranges, fraction):
    elapsed = sum(b-a for a,b in ranges) * fraction
    for start,end in ranges:
        if elapsed < end-start:
            return start+elapsed
        elapsed -= end-start
    return ranges[-1][1]


def graphics(data,source,actual_duration):
    """Coordinate system is 900 × 1600. Each image is an independently timed layer."""
    spec=Pack.model_validate(data)
    pack=spec.id
    duration=float(data.get("duration",actual_duration))
    start=spec.at if spec.at is not None else min(4,duration*.33)
    end=min(duration-.08,start+min(2.6,max(1.2,duration*.21)))
    if spec.cards and end-start>.55 and start<actual_duration:
        from app.workspace import uploaded
        images=[]
        count=5 if pack=="sky" else 1 if pack in ("podcast","screen","editorial","proof") else 3
        frames=[] if pack=="comment" else [.54] if pack=="crimson" else [.16,.68,.42,.89,.54] if count==5 else [.16,.82,.55] if count==3 else [.5]
        for i,t in enumerate(frames):
            file=source
            at=selected_time(data.get("_source_ranges") or [[0,duration]],t)
            if spec.assets:
                file=uploaded(spec.assets[i%len(spec.assets)]).path
                cap=cv2.VideoCapture(str(file))
                try:
                    frames_in_file=cap.get(cv2.CAP_PROP_FRAME_COUNT)
                    fps=cap.get(cv2.CAP_PROP_FPS)
                    at=t*frames_in_file/fps if fps>0 and frames_in_file>0 else .22
                finally:
                    cap.release()
            images.append(frame_at(file,at))
        text=spec.headline.strip() or str(data.get("text",""))[:44]
        if pack=="crimson":
            plate,strip,film=red_cover(images[-1],text)
            yield plate,450,710,start,end,0,0
            yield strip,450,225,start+.04,end,-680,0
            yield with_shadow(film,7),450,777,start+.17,end,540,148
        elif pack=="comment":
            # Keep the creator moving underneath the paint and typing animation.
            shade=Image.new("RGBA",(900,1600),"#16081C44")
            yield shade,450,800,start,end,0,0
            yield annotation(text),450,294,start+.03,end,-650,40
            message=spec.keyword.strip() or text
            ticks=1 if spec.reduced else min(7,len(message))
            for i in range(ticks):
                last=i+1==ticks
                step=min(.095,(end-start)*.43/ticks)
                t=start+.22+i*step
                yield typed(message[:math.ceil(len(message)*(i+1)/ticks)],last),450,1050,t,end if last else t+step,0,0
        elif pack=="evergreen":
            yield journal(),450,760,start,end,0,0
            yield heading(pack,text),450,235,start+.03,end,0,-65
            for i,(cx,cy,angle,scale) in enumerate([(272,736,8,1.12),(632,593,-7,.84),(565,946,-3,.82)]):
                im=picture(images[i],pack,i)
                im=im.resize((round(im.width*scale),round(im.height*scale)),Image.Resampling.LANCZOS)
                yield with_shadow(im,angle),cx,cy,start+.1+i*.13,end,(-510,503,321)[i],74
            yield tape(),285,436,start+.45,end,0,-45
        else:
            yield paper(pack),450,760,start,end,0,0
            yield heading(pack,text),450,235,start+.05,end,0,-100
            positions={
                1:[(450,730,0,1.24)],
                3:[(208,740,0,.8),(698,740,0,.8),(450,740,-4,1.1)],
                5:[(169,772,15,.69),(731,772,-15,.69),(286,710,8,.84),(614,710,-8,.84),(450,755,0,1.04)],
            }
            for i,(cx,cy,angle,zoom) in enumerate(positions[count]):
                image=picture(images[i],pack,i)
                image=image.resize((int(image.width*zoom),int(image.height*zoom)),Image.Resampling.LANCZOS)
                delay=min(.11,(end-start)/12)*i
                yield with_shadow(image,angle),cx,cy,start+.1+delay,end,(450-cx)*1.25,436
    if spec.emphasis and data.get("accent_word") and data.get("accent_at") is not None:
        beat=float(data["accent_at"])
        if math.isfinite(beat) and 0<=beat<actual_duration:
            yield emphasis_art(pack,str(data["accent_word"])[:28]),450,(1010 if spec.accent_position=="lower" else 202),max(0,beat-.12),min(beat+1.24,duration),-290,0
    if spec.keyword.strip() and duration>=2:
        begin=max(duration*.58,duration-3.9)
        finish=duration-(1.35 if spec.handle else .06)
        if finish-begin>.5:
            yield bubble(pack,"Comment “"+spec.keyword.strip()+"”"),450,1120,begin,finish,-130,128
    if spec.handle.strip():
        yield bubble(pack,spec.handle.strip(),True),450,1110,max(0,duration-1.35),duration,0,110


def add_graphics(design,source,folder,inputs,filters,previous,w,h,duration):
    """Composite only the active seconds. Input files are generated under the render's scratch directory."""
    for i,(im,cx,cy,start,end,dx,dy) in enumerate(graphics(design,source,duration)):
        if start>=duration or end<=start:
            continue
        img=f"pack{i}.png"
        im.save(folder/img,compress_level=2)
        scale=min(w/900,h/1600)
        # For wide projects preserve original footage to either side of the insert.
        sw=max(2,round(im.width*scale))
        sh=max(2,round(im.height*scale))
        x=round(w/2+(cx-450)*scale-sw/2)
        y=round(h/2+(cy-800)*scale-sh/2)
        slide=0 if design.get("reduced") else 1
        ease=f"pow(1-min(1,max(0,(t-{start:.4f})/0.38)),3)"
        index=inputs.count("-i")
        span=end-start
        inputs.extend(["-loop","1","-framerate","24","-t",str(round(span+.1,4)),"-i",img])
        fade=("" if span<.35 else f"fade=t=in:st=0:d=0.1:alpha=1,fade=t=out:st={span-.16:.4f}:d=0.16:alpha=1,")
        filters.append(f"[{index}:v]scale={sw}:{sh},format=rgba,{fade}setpts=PTS+{start:.4f}/TB[art{i}]")
        filters.append(f"[{previous}][art{i}]overlay=x='{x}+{int(dx*scale*slide)}*{ease}':"
                       f"y='{y}+{int(dy*scale*slide)}*{ease}':enable='between(t,{start:.4f},{end:.4f})':"
                       f"eof_action=pass:repeatlast=0[pack{i}]")
        previous=f"pack{i}"
    return previous
