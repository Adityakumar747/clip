"""Layer choreography for the second collection. No external media dependencies."""
import math
from PIL import Image, ImageDraw, ImageOps, ImageFilter
from app.pipeline.pack_motion import SCENES, lettering, surface, with_shadow, tape, typed


def compose(key, frames, words, start, end, reduced=False, keyword=""):
    if key in ("lagoon","saffron"):
        from app.pipeline.cinema import insert_layers
        for layer in insert_layers(key,frames,start,end,False):
            yield (*layer[:-2],0,0) if reduced else layer
        return
    row=SCENES[key]
    bg,ink=row["paper"],row["ink"]
    span=end-start
    scene=Image.new("RGBA",(900,1600),bg)
    d=ImageDraw.Draw(scene)
    layers=[]
    def add(im,x,y,dx=0,dy=0,delay=.08,stop=1):
        layers.append((im,x,y,start+delay*span,start+stop*span,0 if reduced else dx,0 if reduced else dy))
    def label(s,x,y,width,size,face="heavy",color=None,dx=0,dy=-90,delay=.04,angle=0,fill=None):
        h=int(size*1.65)
        im=surface(width,h)
        draw=ImageDraw.Draw(im)
        if fill:
            draw.rounded_rectangle((0,0,width-1,h-1),min(h//2,18),fill=fill)
        lettering(draw,(width/2,h/2),s,face,size,width-(42 if fill else 8),color or ink)
        if angle:
            im=im.rotate(angle,resample=Image.Resampling.BICUBIC,expand=True)
        add(im,x,y,dx,dy,delay)
    def photo(i,w,h,r=12,border=0,mono=False):
        source=frames[i%len(frames)]
        im=ImageOps.fit(source,(w,h),centering=(.5,.4))
        if mono:
            im=ImageOps.grayscale(im).convert("RGB")
        im=ImageOps.expand(im,border,"white").convert("RGBA")
        mask=Image.new("L",im.size)
        ImageDraw.Draw(mask).rounded_rectangle((0,0,im.width-1,im.height-1),r,fill=255)
        im.putalpha(mask)
        return im
    def grid(step=52):
        for x in range(0,900,step):
            d.line((x,0,x,1600),fill=ink,width=1)
        for y in range(0,1600,step):
            d.line((0,y,900,y),fill=ink,width=1)
        scene.paste(Image.blend(scene,Image.new("RGBA",scene.size,bg),.86))
    def ring(w,h,angle,weight=6):
        im=surface(w,h)
        ImageDraw.Draw(im).ellipse((4,4,w-4,h-4),outline=ink,width=weight)
        return im.rotate(angle,resample=Image.Resampling.BICUBIC,expand=True)
    def ticks(x,y,w,h):
        for a in (-1,1):
            for b in (-1,1):
                u,v=x+a*w//2,y+b*h//2
                l=surface(84,84)
                ImageDraw.Draw(l).line((42,42-b*42,42,42,42-a*42,42),fill=ink,width=6)
                add(l,u,v,a*180,b*180,.16)
    def kicker(s,y=118):
        lettering(d,(450,y),"  ".join(s.upper()),"body",23,765,ink)
    if key=="fan":
        for y in range(36,1430,36):
            for x in range(18,900,36):
                d.ellipse((x,y,x+2,y+2),fill="#A7D9FE")
        kicker("Portfolio")
        label(words,450,274,800,165,dy=-250)
        add(ring(850,350,13),450,735,-200,105)
        layout=[(450,722,0,462,614)] if len(frames)==1 else [
            (147,782,16,220,350),(753,782,-16,220,350),(277,704,8,271,435),
            (623,704,-8,271,435),(450,657,0,307,507)]
        for i,(x,y,angle,w,h) in enumerate(layout):
            add(with_shadow(photo(i,w,h,26,8),angle),x,y,450-x,460,.075+i*.045)
        for x,y in [(158,480),(736,987)]:
            star=surface(90,90)
            ImageDraw.Draw(star).polygon([(45,0),(55,34),(90,45),(55,55),(45,90),(35,55),(0,45),(35,34)],fill="#13B6C7")
            add(star,x,y,0,170,.28)
    elif key=="byline":
        kicker("Profile")
        d.line((64,168,836,168),fill=ink,width=4)
        d.ellipse((80,300,820,1040),fill=ink)
        label(words,450,246,810,131,"slant",dx=-680)
        add(with_shadow(photo(0,473,613,25,14),-5),457,748,590,300)
        add(with_shadow(photo(-1,212,240,8,9,True),12),201,886,-390,185,.2)
        label("IN FRAME",602,1074,340,50,"body","white",360,0,.27,4,ink)
    elif key=="reply":
        scene=Image.new("RGBA",scene.size,"#17061349")
        add(ring(732,201,-7),450,270,350,0)
        label(words.upper(),450,264,774,134,"narrow","#FF3087",-490,90,.07,-4)
        label("IN THE MIX",616,392,290,38,"body","white",310,0,.14,5,"#17161A")
        message=keyword or words
        n=1 if reduced else min(6,len(message))
        for i in range(n):
            add(typed(message[:math.ceil(len(message)*(i+1)/n)],i==n-1),450,1060,0,0,
                .18+.32*i/n,1 if i==n-1 else .18+.32*(i+1)/n)
    elif key=="olive":
        for y in range(125,1180,52):
            d.line((55,y,845,y),fill="#D9D5C3",width=2)
        label(words,450,245,770,155,"serif",angle=4)
        add(with_shadow(photo(0,517,619,3,21),5),440,739,-420,365)
        add(tape(),404,412,0,-115,.21)
        add(ring(369,108,9,4),601,1068,150,0,.27)
        label("field notes",601,1067,321,53,"serif",dy=80,delay=.22,angle=7,fill=bg)
    elif key=="contact":
        kicker("Contact sheet")
        label(words.upper(),450,275,758,127,"narrow")
        for i in range(3):
            im=photo(i,247,620,0,0,i!=1)
            if len(frames)==1:
                im=photo(0,741,620,0).crop((247*i,0,247*(i+1),620))
            add(im,188+i*262,696,0,440*(-1)**i,.08+i*.06)
            label(f"0{i+1}   /   03",188+i*262,1071,220,30,"body")
        for x in range(52,850,44):
            d.rectangle((x,1135,x+21,1152),fill="#F5E9D5")
    elif key=="cover":
        scene=photo(0,900,1600,0)
        scene.alpha_composite(Image.new("RGBA",scene.size,"#14071F4A"))
        label(words.upper(),450,224,863,213,"serif")
        label("THE EDIT",450,1020,615,110,"serif",dy=285)
        label("P O R T R A I T   S E R I E S",450,1124,600,30,"body")
    elif key=="portal":
        for i in range(4):
            add(ring(847-i*47,847-i*47,0,3+i),450,663,0,330-i*50,.02+i*.04)
        add(photo(0,631,631,316),450,663,0,490,.1)
        label(words,450,1044,795,135,"heavy","white",dy=240)
    elif key=="ticket":
        grid(60)
        card=Image.new("RGBA",(746,959),"#FFFEF8")
        g=ImageDraw.Draw(card)
        card.alpha_composite(photo(0,670,494,3),(38,205))
        lettering(g,(373,99),words,"heavy",116,666,ink)
        for x in range(0,746,30):
            g.line((x,760,x+14,760),fill=ink,width=3)
        for x in range(48,410,12):
            g.line((x,802,x,899),fill=ink,width=x%7+1)
        lettering(g,(568,853),"DEPARTURE","body",37,234,ink)
        add(with_shadow(card,-6),450,658,-540,388)
        add(ring(290,128,19),633,942,150,-206,.27)
    elif key=="duo":
        for i in range(2):
            im=photo(i,840,528,18,0,i==0)
            add(im,450,375+534*i,(-1)**i*670,0,.05+i*.08)
        label(words.upper(),450,645,819,84,"heavy",bg,-730,0,.22,6,ink)
    elif key=="waveform":
        kicker("Sound check")
        add(photo(0,518,518,259),450,560,0,-365)
        add(ring(565,565,0),450,560,0,200,.15)
        for group in range(4):
            bar=surface(207,220)
            for i in range(15):
                a=round(87*abs(math.cos(i*.32+group)*math.sin(i*.7+.3)))+6
                ImageDraw.Draw(bar).rounded_rectangle((14*i,110-a,14*i+7,110+a),4,fill=ink)
            add(bar,138+208*group,898,0,220,.08+group*.06)
        label(words,450,1065,755,106)
    elif key=="lens":
        add(photo(0,748,823,14),450,622,0,410)
        ticks(450,622,790,864)
        label(words.upper(),450,1128,751,93,"body")
        label("AF",142,274,92,32,"body",bg,0,-100,.2,0,ink)
    elif key=="typecase":
        for i in range(5):
            label(words.upper(),450,230+i*199,844,208,"narrow",ink if i!=2 else "white",
                  850*(-1)**i,0,.02+i*.055)
    elif key=="scan":
        grid()
        kicker("Detail view")
        add(photo(0,659,708,0,0,True),450,667,0,300)
        ticks(450,667,721,774)
        label(words,450,1117,796,99,"body")
        add(Image.new("RGBA",(788,7),ink),450,844,0,-534,.27)
    elif key=="indexcard":
        for i,c in enumerate(["#D4DDFF","#FFFDF5"]):
            card=Image.new("RGBA",(720,877),c)
            g=ImageDraw.Draw(card)
            for y in range(115,875,52):
                g.line((0,y,720,y),fill="#BCCAF6",width=2)
            g.line((80,0,80,877),fill="#FFA79B",width=2)
            if i:
                card.alpha_composite(photo(0,528,433,3),(114,128))
                g.rectangle((80,632,680,750),fill="#FFE340")
                lettering(g,(380,687),words,"heavy",105,569,ink)
            add(with_shadow(card,9-i*12),450,666,(-1)**i*478,355,.02+i*.1)
    elif key=="ribbon":
        scene=Image.new("RGBA",scene.size,"#15152B43")
        label(words.upper(),450,282,982,107,"heavy",bg,-890,0,.08,9,ink)
        label(words.upper(),450,992,959,99,"slant",ink,900,0,.19,-8,bg)
    elif key=="analog":
        kicker("Video diary")
        im=photo(0,809,780,94)
        g=ImageDraw.Draw(im)
        for y in range(4,780,7):
            g.line((0,y,809,y),fill="#2B20214F",width=2)
        add(im,450,644,0,365)
        label("PLAY  >",217,353,201,37,"body","white")
        add(Image.new("RGBA",(770,9),"#FFFFFF87"),450,874,0,-485,.24,.85)
        label(words,450,1123,742,94,"serif")
    elif key=="exhibit":
        d.rectangle((158,148,742,900),outline=ink,width=2)
        add(with_shadow(photo(0,434,598,1,39),0),450,534,0,-383)
        label(words,450,1020,737,103,"serif")
        label("F I G U R E    0 1",450,1121,361,27,"body",dy=160)
    elif key=="spot":
        d.polygon([(380,0),(520,0),(900,1150),(0,1150)],fill="#F5CC94")
        im=photo(0,596,756,298)
        im.paste(photo(0,596,756,0).crop((0,420,596,756)),(0,420))
        add(im,450,621,0,460)
        label(words,450,1031,740,110,"serif",bg,0,180,.17,0,ink)
    elif key=="pin":
        grid(42)
        for i in range(2):
            add(with_shadow(photo(i,394,517,3,15,i==1),9-17*i),280+i*340,539+i*251,(-1)**i*539,320,.04+i*.09)
            add(Image.new("RGBA",(27,27),ink),294+i*340,257+i*251,0,-150,.22+i*.06)
        add(ring(410,106,24),450,653,-423,0,.22)
        label(words,450,1115,754,103,"slant",dy=175)
    elif key=="prismcut":
        im=ImageOps.grayscale(photo(0,659,755,0))
        for i,c in enumerate(["#F71D8E",ink,"#FFFFFF"]):
            add(ImageOps.colorize(im,bg,c).convert("RGBA"),405+45*i,615,(-1)**i*520,0,.025+i*.09)
        label(words.upper(),450,1045,805,137,"narrow",dx=-450)
    else:
        raise ValueError("Unknown motion scene")
    # A continuous vignette keeps captions legible on light paper.
    if key not in ("reply","ribbon"):
        fade=Image.new("L",(1,1600))
        fade.putdata([round(218*min(1,max(0,(y-1100)/211))**2) for y in range(1600)])
        scene.paste("#111426",(0,0,900,1600),fade.resize(scene.size))
    yield scene,450,800,start,end,0,0
    yield from layers
