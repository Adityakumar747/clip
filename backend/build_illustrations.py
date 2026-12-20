"""Build original portrait motion inserts using only geometric primitives and bundled fonts."""
from pathlib import Path
from math import cos, sin, pi
import subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from app.config import settings  # installs project FFmpeg on PATH

ROOT = Path(__file__).resolve().parent / "assets"
FONT = ImageFont.truetype(str(ROOT / "fonts/Outfit-Black.ttf"), 95)
SMALL = ImageFont.truetype(str(ROOT / "fonts/SpaceGrotesk-Bold.ttf"), 23)
ink, paper, gold = "#202436", "#FFF8ED", "#FFCE4D"
designs = {
    "education_books": ("STUDY", "#AA332F", "#F68848"),
    "office_job": ("WORK", "#15377E", "#457BDC"),
    "travel_flight": ("TRAVEL", "#076058", "#1DB7AB"),
    "finance_savings": ("MONEY", "#2E5147", "#7EBE64"),
    "graduation_diploma": ("DEGREE", "#483389", "#906EEC")
}


def ease(t):
    return 1 - (1-min(1,max(0,t)))**3


def emblem(key, t, base, light):
    tile = Image.new("RGBA",(720,720))
    d = ImageDraw.Draw(tile)
    def box(x,y,w,h,fill,rad=16):
        d.rounded_rectangle((x,y,x+w,y+h),rad,fill,ink,7)
    if key=="education_books":
        for i,f in enumerate([light,gold,paper]):
            x = 114 + i*27 + (-1)**i * 850 * (1-ease((t-i*.1)*2.6))
            y = 461-i*121
            box(x,y,435,120,f,39)
            box(x+49,y+15,395,89,paper,27)
            for dy in [39,54,69]:
                d.line((x+90,y+dy,x+437,y+dy),base,2)
            if i==2:
                d.polygon([(x+300,y+53),(x+357,y+53),(x+357,y+161),(x+330,y+133),(x+300,y+161)],base,ink,width=5)
    elif key=="office_job":
        box(256,142,208,136,ink)
        box(288,172,144,98,paper)
        box(94,219,532,334,gold,35)
        box(94,219,532,166,paper,35)
        for x in [168,478]:
            y = 336-89*(1-ease((t-.18)*3))
            box(x,y,74,105,light)
            box(x+19,y+49,36,31,ink,5)
        d.text((360,304),"WORK",font=SMALL,anchor="mm",fill=ink)
    elif key=="travel_flight":
        d.ellipse((110,110,610,610),light,ink,7)
        for w in (88,184):
            d.ellipse((360-w,110,360+w,610),outline=base,width=5)
        for y in [240,360,480]:
            w = (250**2-(y-360)**2)**.5
            d.line((360-w,y,360+w,y),base,6)
        # Paper plane ascends along a diagonal arc.
        x = -440*(1-ease(t*1.6))+48*t
        y = 231*(1-ease(t*1.6))-25*t
        for pts,fill in [([(41,348),(595,156),(259,442)],paper),
                         ([(259,442),(595,156),(267,554)],gold),
                         ([(267,554),(595,156),(387,446)],ink),
                         ([(292,401),(595,156),(477,545)],paper)]:
            d.polygon([(a+x,b+y) for a,b in pts],fill,ink,width=8)
    elif key=="finance_savings":
        for j in range(3):
            x = 57 + j*204
            for i in range(3+j*3):
                y = 510-i*40-390*(1-ease((t-.035*(i+j*3))*3.8))
                box(x,y,185,61,gold,30)
                for z in range(x+27,x+178,20):
                    d.line((z,y+28,z,y+49),ink,3)
        d.ellipse((194,236,475,517),paper,ink,8)
        d.ellipse((217,259,452,494),gold,ink,7)
        for y in (311,344):
            d.line((281,y,392,y),ink,13)
        d.arc((246,311,359,384),270,90,ink,13)
        d.line((282,377,371,449),ink,13)
    else:
        box(163,245,394,229,base,65)
        d.polygon([(46,259),(360,107),(674,259),(360,399)],ink,paper,width=8)
        x=583+39*sin(t*3)
        d.line([(360,255),(586,294),(x,460)],gold,13)
        d.polygon([(x,434),(x-34,544),(x+34,544)],gold,ink,width=5)
        d.ellipse((x-25,433,x+25,483),gold,ink,5)
    return tile


def render(key):
    title,base,light=designs[key]
    dest=ROOT/"broll"/(key+"_illustration.mp4")
    bg=Image.new("RGB",(720,1280),base)
    d=ImageDraw.Draw(bg)
    for i in range(20):
        w=148+i*34
        d.ellipse((360-w,612-w,360+w,612+w),outline=light,width=2)
    d.rounded_rectangle((42,129,678,1076),36,paper)
    d.line((81,227,639,227),ink,3)
    d.text((85,177),"FIELD NOTES",font=SMALL,fill=ink,anchor="lm")
    d.text((634,177),"STUDIO     +",font=SMALL,fill=ink,anchor="rm")
    d.ellipse((114,419,606,911),light)
    d.ellipse((139,444,581,886),paper)
    rng=np.random.default_rng(35)
    grain=rng.integers(-6,7,(1280,720,1),dtype=np.int16)
    bg=Image.fromarray((np.asarray(bg)+grain).clip(0,255).astype(np.uint8))
    with subprocess.Popen(["ffmpeg","-y","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24",
            "-s","720x1280","-r","24","-i","-","-an","-vcodec","libx264","-threads","3",
            "-crf","17","-preset","veryfast","-pix_fmt","yuv420p","-movflags","+faststart",str(dest)],stdin=subprocess.PIPE) as proc:
        for i in range(60):
            t=i/24
            frame=bg.copy()
            d=ImageDraw.Draw(frame)
            d.text((360,316-35*(1-ease(t*3))),title,font=FONT,anchor="mm",fill=base)
            tile=emblem(key,t,base,light)
            width=int((590+26*t)*(.65+.35*ease(t*3)))
            tile=tile.resize((width,width),Image.Resampling.BILINEAR).rotate(-9+6*sin(t*2.3),Image.Resampling.BILINEAR,expand=True)
            frame.paste(tile,(360-tile.width//2,int(670-tile.height//2+13*cos(t*3))),tile)
            for j,(x,y) in enumerate([(111,490),(587,812),(595,420)]):
                r=27+12*sin(4*t+j)
                d.polygon([(x,y-r),(x+7,y-6),(x+r,y),(x+7,y+6),(x,y+r),(x-7,y+6),(x-r,y),(x-7,y-6)],base)
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError(key)


if __name__=="__main__":
    for name in designs:
        render(name)
