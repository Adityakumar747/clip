"""Vector scenes shared by ASS export and the live draft. Colors use ASS BGR."""
from math import cos, sin, pi


def draw(motif, shape, disk, ink, accent, paper):
    # Keep each moving object in one coordinate space so its registration holds
    # throughout the entrance. Frame heights are relative to a 1080x1920 plate.
    def rect(x, y, w, h):
        return f"m {x} {y} l {x+w} {y} {x+w} {y+h} {x} {y+h}"

    def star(x, y, r, color, delay):
        shape(f"m {r} 0 l {r+6} {r-6} {2*r} {r} {r+6} {r+6} {r} {2*r} {r-6} {r+6} 0 {r} {r-6} {r-6}",
              color, x-r, y-r, delay, shift=32, layer=1)

    def badge(x, y, radius, color, delay, dx):
        for size, tone in ((radius,ink),(radius-7,paper),(radius-14,color)):
            disk(x,y,size,tone,delay=delay,shift=dx,layer=1)

    def marks(x, y, radius, n, tone, delay, dx):
        # Engraved radial ticks.
        ticks=[]
        for j in range(n):
            a = 2*pi*j/n
            points=[]
            for d,v in ((0,0),(2,0),(2,12 if j%5 else 22),(0,12 if j%5 else 22)):
                points.extend((round(radius+(radius-v)*cos(a)-d*sin(a)),
                               round(radius+(radius-v)*sin(a)+d*cos(a))))
            ticks.append("m %d %d l %d %d %d %d %d %d"%tuple(points))
        shape(" ".join(ticks),tone,x-radius,y-radius,delay,shift=dx,layer=1)

    if motif == "finance":
        # Ribbed stacks and an engraved floating coin against a fan of bills.
        for n in range(3):
            x,y=40+65*n,580+34*n
            angle=11-10*n
            opts=dict(delay=.04*n,angle=angle,shift=-265+50*n)
            for path,tone in [(rect(0,0,510,226),ink),(rect(6,6,498,214),paper),
                              (rect(18,18,474,190),accent),(rect(23,23,464,180),paper),
                              (" ".join(rect(j,34,2,158) for j in range(40,480,10)),accent),
                              (rect(200,6,106,214),ink),(rect(208,6,90,214),accent)]:
                shape(path,tone,x,y,**opts)
        for i in range(6):
            y=1320-52*i
            opts=dict(delay=.05+.045*i,shift=-150,layer=1)
            shape("m 0 0 l 393 0 393 64 0 64",ink,-24,y,**opts)
            shape(rect(0,5,386,45),accent,-24,y,**opts)
            shape(" ".join(rect(k,8,3,39) for k in range(5,383,12)),paper,-24,y,**opts)
        badge(228,907,203,accent,.23,-310)
        marks(228,907,171,60,paper,.23,-310)
        shape("m 0 0 l 165 0 149 22 99 22 115 47 165 47 149 68 117 68 "
              "b 111 105 82 121 47 123 l 145 228 103 228 0 117 0 101 "
              "b 52 104 77 92 81 68 l 0 68 15 47 78 47 b 71 26 53 22 0 22",
              paper,153,794,.23,shift=-310,layer=1)
        star(457,807,49,ink,.41)
        star(865,514,68,accent,.29)
        star(960,630,28,ink,.36)

    elif motif == "travel":
        # Sunlit, snow-capped peaks and a dashed great-circle flight path.
        disk(891,935,349,accent,delay=.05,shift=240)
        shape("m 0 560 l 265 138 330 206 455 0 666 334 666 670 0 670",
              ink,460,734,.11,shift=260)
        shape("m 0 154 l 94 0 223 205 93 111 95 153 57 91",paper,821,734,.11,shift=260)
        shape("m 0 130 l 78 0 144 70 78 42 56 85 49 66",paper,647,872,.11,shift=260)
        shape("m 0 480 l 357 139 419 168 560 0 740 203 740 540 0 540",
              accent,321,1066,.22,shift=365)
        shape("m 0 268 l 266 0 182 133 263 105 106 268",paper,800,1152,.25,shift=240)
        for i in range(24):
            x=60+32*i
            y=843-round(338*sin(i/27*pi*.8))
            disk(x,y,7 if i else 17,ink,delay=.03+i*.016)
        for path,tone in [
            ("m 0 68 l 315 0 183 211 124 133 67 173 74 110",ink),
            ("m 25 71 l 274 17 80 103",paper),
            ("m 89 115 l 241 44 95 145",accent),
            ("m 131 126 l 289 20 184 191",paper)]:
            shape(path,tone,697,438,.22,angle=7,shift=-490,layer=1)
        star(1011,654,46,paper,.46)
        star(534,554,35,accent,.34)

    elif motif == "study":
        # Ruled exercise page, binder punches and a graduation cap with tassel.
        for i in range(2):
            x=710+42*i
            opts=dict(delay=.04+i*.07,angle=6-11*i,shift=230-66*i)
            shape(rect(0,0,365,680),ink,x,759,**opts)
            shape(rect(6,6,353,668),paper if i else accent,x,759,**opts)
            if i:
                shape(" ".join(rect(20,j,330,2) for j in range(80,670,39)),ink,x,759,opacity="93",**opts)
                shape(rect(74,7,4,664),accent,x,759,**opts)
                shape(" ".join(rect(28,j,15,22) for j in range(86,665,75)),ink,x,759,**opts)
        opts=dict(delay=.16,shift=300,layer=1)
        for path,tone in [
            ("m 96 130 l 392 130 392 266 b 309 325 170 325 96 266",ink),
            ("m 0 111 l 250 0 495 111 250 231",ink),
            ("m 14 111 l 250 9 481 111 250 219",paper),
            ("m 38 111 l 250 21 456 111 250 206",accent),
            ("m 250 105 l 434 143 434 340 421 340 421 154 250 119",ink),
            ("m 426 311 l 458 410 395 410",accent)]:
            shape(path,tone,553,475,**opts)
        disk(803,587,17,paper,**opts)
        disk(981,787,21,ink,**opts)
        star(570,725,48,accent,.36)
        star(312,535,74,ink,.29)
        star(243,601,24,accent,.43)

    elif motif == "career":
        # Letterpress staircase, rising arrow and an enameled briefcase.
        for j in range(5):
            x=35+j*120
            y=1310-j*96
            shape(rect(0,0,106,310+96*j),accent,x,y,.08*j,shift=-74)
            shape(rect(0,0,106,10),ink,x,y,.08*j,shift=-74)
        shape("m 0 306 l 203 115 317 175 502 18 458 19 457 0 565 0 "
              "l 545 109 516 100 527 46 328 219 212 159 24 338",ink,55,458,.1,shift=-188)
        opts=dict(delay=.21,angle=-6,shift=-240,layer=1)
        for path,tone in [
            (rect(132,0,152,95),ink),(rect(155,19,106,50),paper),
            (rect(0,57,418,277),ink),(rect(9,67,400,257),paper),
            (rect(10,71,398,128),accent),(rect(0,192,418,11),ink),
            (rect(175,164,67,78),ink),(rect(187,175,43,55),paper)]:
            shape(path,tone,63,795,**opts)
        star(770,510,49,accent,.31)

    else:
        # Layered contact sheets and a strip of punched film.
        for i,x in enumerate((14,772)):
            opts=dict(delay=.08+.12*i,angle=9-18*i,shift=340 if i else -340)
            shape(rect(0,0,330,582),ink,x,647,**opts)
            shape(" ".join(rect(x0,j,21,25) for x0 in (10,299) for j in range(16,568,46)),
                  paper,x,647,**opts)
            for j in range(3):
                shape(rect(44,12+192*j,242,171),accent if j!=i else paper,x,647,**opts)
        star(224,526,86,accent,.25)
        star(897,553,55,ink,.34)
        star(721,484,32,accent,.45)
