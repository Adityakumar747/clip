"""Resolution-independent artwork for live portraits, drawn behind the matte."""
from app.pipeline.captions import format_ass_time


PALETTE = {"cherry":"#cf2048","ocean":"#07567c","forest":"#11634e","indigo":"#4431a4","amber":"#af460b"}


def artwork(cue, vectors=None):
    if not cue.editorial or not cue.motif:
        return ""
    start = cue.start
    end = start + cue.seconds
    ink, red, gold = "31241D", "431FD5", "5BD4FF"
    if cue.motif=="travel":
        red,gold = "824515","DDD76D"
    elif cue.motif=="finance":
        red,gold = "4C6435","9AECBE"
    elif cue.motif=="career":
        red,gold = "A62843","E2C3FC"
    if cue.palette:
        color = PALETTE[cue.palette]
        red = color[5:7]+color[3:5]+color[1:3]
    events = []

    def shape(path, color, x, y, delay=0, angle=0, shift=0, opacity="00", layer=0):
        # ASS vector coordinates use the same 1080 x 1920 space as the title.
        if start + delay >= end:
            return
        loc = rf"\move({x+shift},{y+abs(shift)//2},{x},{y},0,340)" if shift else rf"\pos({x},{y})"
        tags = (rf"\an7{loc}\bord0\shad0\1c&H{color}&\1a&H{opacity}&\fad(85,120)"
                rf"\frz{angle-12 if shift else angle}\t(0,420,0.6,\frz{angle})\p1")
        if vectors is not None:
            import re
            vectors.append(dict(d=re.sub(r"[mlb]",lambda m:{"m":"M","l":"L","b":"C"}[m[0]],path),
                                color="#"+color[4:6]+color[2:4]+color[:2],x=x,y=y,delay=delay,
                                angle=angle,shift=shift,opacity=1-int(opacity,16)/255,layer=layer))
        events.append(f"Dialogue: {layer},{format_ass_time(start+delay)},{format_ass_time(end)},Hero,,0,0,0,,{{{tags}}}{path}\n")

    def disk(x,y,r,color,**kw):
        k = round(.552*r)
        path = (f"m {r} 0 b {r+k} 0 {2*r} {r-k} {2*r} {r} "
                f"b {2*r} {r+k} {r+k} {2*r} {r} {2*r} "
                f"b {r-k} {2*r} 0 {r+k} 0 {r} b 0 {r-k} {r-k} 0 {r} 0")
        shape(path,color,x-r,y-r,**kw)

    if cue.paper:
        from app.pipeline.story_art import draw
        def bgr(v):
            return v[5:7]+v[3:5]+v[1:3]
        if sum(int(cue.paper[i:i+2],16)*k for i,k in zip((1,3,5),(.299,.587,.114))) < 128:
            ink = "FBFAF8"
        draw(cue.motif,shape,disk,ink,bgr(cue.color),bgr(cue.paper))
        return "".join(events)

    grid = " ".join(f"m {x} 0 l {x+2} 0 {x+2} 1920 {x} 1920" for x in range(0,1080,72))
    grid += " " + " ".join(f"m 0 {y} l 1080 {y} 1080 {y+2} 0 {y+2}" for y in range(0,1920,72))
    shape(grid,ink,0,0,opacity="E9")
    disk(540,945,464,red,delay=.06,shift=-110)
    disk(540,945,441,"EBF5FF",delay=.085,shift=-110)
    disk(540,945,411,gold,delay=.12,shift=-110)
    shape("m 0 0 b 165 -28 449 -48 693 -12 l 579 -6 b 452 -18 151 -4 0 12",red,188,406,.14,0,-350)
    if cue.motif=="study":
        # Animated notebook and pencil. Use silhouettes, never fabricated text.
        for x,y,angle,dx in [(30,510,12,-240),(820,818,-13,245)]:
            for path,color in [
                ("m 0 0 l 225 0 225 307 0 307",ink),
                ("m 12 12 l 214 12 214 292 12 292","FFFFFF"),
                ("m 23 12 l 41 12 41 292 23 292",red),
                ("m 65 69 l 181 69 181 94 65 94",red),
                (" ".join(f"m 65 {n} l 184 {n} 184 {n+5} 65 {n+5}" for n in range(130,236,30)),ink)]:
                shape(path,color,x,y,.19,angle,dx,layer=1)
        for path,color in [("m 0 0 l 62 0 62 314 31 396 0 314",ink),
                           ("m 8 9 l 54 9 54 307 8 307",gold),
                           ("m 8 316 l 54 316 31 370","FFFFFF"),
                           ("m 8 9 l 54 9 54 68 8 68",red)]:
            shape(path,color,991,408,.1,-31,165,layer=1)
    elif cue.motif=="travel":
        # Airmail ticket and route drawn under the live subject.
        for x,y in [(42,630),(811,842)]:
            for path,color in [
                ("m 0 0 l 230 0 230 324 0 324",ink),
                ("m 8 8 l 222 8 222 316 8 316","FFFFFF"),
                ("m 8 8 l 222 8 222 66 8 66",red),
                ("m 27 98 l 127 98 127 115 27 115 m 27 135 l 180 135 180 142 27 142",ink),
                (" ".join(f"m {k} 230 l {k+3+k%4} 230 {k+3+k%4} 298 {k} 298" for k in range(26,204,9)),ink)]:
                shape(path,color,x,y,.10,12 if x<500 else -12,-260 if x<500 else 250,layer=1)
        for j in range(14):
            disk(165+j*52,570-round(90*(1-((j-7)/7)**2)),6,ink,delay=.08+.025*j,layer=1)
        for path,color in [("m 0 63 l 265 0 143 206 105 114",ink),
                           ("m 23 67 l 241 16 109 100","FFFFFF"),
                           ("m 117 115 l 242 20 143 185","FFFFFF")]:
            shape(path,color,760,420,.24,6,-620,layer=1)
    elif cue.motif=="finance":
        for x,y,r,dx in [(138,713,108,-231),(919,572,92,182),(964,980,115,320)]:
            disk(x,y,r,ink,delay=.22,shift=dx,layer=1)
            disk(x,y,r-9,"54D4FF",delay=.22,shift=dx,layer=1)
            shape("m 0 0 l 88 0 88 11 60 11 68 26 88 26 88 37 68 37 60 54 33 67 76 112 52 112 4 60 36 54 49 37 0 37 0 26 49 26 34 11 0 11",
                  ink,x-44,y-56,.22,0,dx,layer=2)
    elif cue.motif=="career":
        for x,y,dx in [(35,570,-247),(802,765,278)]:
            for path,color in [
                ("m 76 0 l 178 0 178 74 76 74",ink),
                ("m 89 13 l 165 13 165 63 89 63","EBF5FF"),
                ("m 0 45 l 254 45 254 224 0 224",ink),
                ("m 10 55 l 244 55 244 214 10 214","FFFFFF"),
                ("m 10 55 l 244 55 244 126 10 126",red),
                ("m 108 104 l 146 104 146 149 108 149","5BD4FF")]:
                shape(path,color,x,y,.15,8,dx,layer=1)
    else:
        for i,x in enumerate([108,876]):
            shape("m 0 0 l 138 0 138 146 0 146",ink,x,528+i*210,.18,7,160 if i else -160)
            shape("m 30 66 l 56 90 114 24 119 51 58 125 17 81",gold,x,528+i*210,.18,7,160 if i else -160,layer=1)
    for x,y in [(68,990),(980,1140),(845,488)]:
        shape("m 36 0 l 44 30 76 38 44 46 36 80 29 46 0 38 29 30",red,x,y,.3,10,65,layer=1)
    return "".join(events)
