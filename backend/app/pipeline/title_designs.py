"""ASS title treatments. Drawing coordinates follow the same motion as the words."""


def decorate(fx, layer, line, index, count, size, color, face):
    finish = fx.finish
    black, white = "&H151416&", "&HFCFAFA&"
    # Keep dark type on light accents, or switch it to white on dark accents.
    r, g, b = bytes.fromhex(fx.color[1:])
    contrast = black if .299*r + .587*g + .114*b > 148 else white
    width = (size * face.getlength(line) / sum(face.getmetrics()) if face
             else size * sum(.29 if c in " ilI" else .61 for c in line))
    w = min(492, max(76, round(width/2) + 32))
    h = max(36, round(size*.37))

    def shape(path, fill, dy=0, dx=0, tags="", z=0):
        layer(z, dx, dy, rf"\p1\1c{fill}\bord0\shad0" + tags, path)

    def plate(x, y):
        return f"m 0 0 l {x*2} 0 {x*2} {y*2} 0 {y*2} 0 0"

    if finish == "trace":
        return rf"\bord3\3c{black}\shad2"
    if finish == "wall":
        if count == 1:
            for n in range(1, 4):
                layer(0, 0, n*round(size*.64), rf"\1a&HFF&\3c{color}\bord5\shad0\3a&H{n*28:02X}&")
        return r"\bord1\shad4"
    if finish == "cutout":
        return rf"\bord6\3c{contrast}\shad13\4a&H00&"
    if finish == "aura":
        layer(0,0,0,rf"\3c{color}\bord12\blur29\shad0")
        return rf"\1c{white}\3c{color}\bord3\shad0"
    if finish in ("cover", "verse"):
        hero = index == 0 if finish == "cover" or count < 3 else index == 1
        if hero:
            return r"\bord2\shad6\4a&H22&"
        return rf"\i1\1c{white}\bord3\shad6\4a&H10&"
    if finish == "marker":
        # Irregular marker stroke with a tapered return.
        if index == count-1:
            shape(f"m 0 21 b {w//2} -6 {w} 1 {w*2} 0 l {w*2-12} 13 "
                  f"b {w} 13 115 28 35 42 l 65 26 0 32 0 21", color, h-7)
        return rf"\1c{white}\bord4\shad5\4a&H20&"
    if finish == "tape":
        fill = white if index == 0 and count > 1 else color
        ink = black if fill == white else contrast
        shape(f"m 0 4 l {2*w} 0 {2*w-11} {h//2} {2*w} {h} {2*w-18} {2*h} "
              f"8 {2*h-3} 21 {h} 0 4", fill, tags=r"\shad8\4a&H22&")
        return rf"\1c{ink}\bord0\shad0"
    if finish == "label":
        if index == count-1:
            shape(plate(w, h), color, tags=r"\shad11\4a&H00&")
            return rf"\1c{contrast}\bord0\shad0"
        return rf"\1c{white}\bord5\shad9"
    if finish == "prism":
        for n, tint in ((3,"&HFF5F89&"), (2,"&H71E3FF&"), (1,"&HFCFAFA&")):
            layer(0, -n*6, n*9, rf"\1c{tint}\bord2\3c{black}\shad0")
        return rf"\bord3\3c{black}\shad0"
    if finish == "racing":
        if index == count-1:
            for n in range(3):
                length = max(50, w-80*n)
                shape(plate(length, 6-n), color, h+n*17, -n*72)
        return rf"\i1\1c{white}\bord4\shad8\4c{black}\4a&H00&"
    if finish == "subtitle":
        shape(plate(w,h), black, tags=r"\1a&H42&\blur2")
        return rf"\1c{color}\bord0\shad0"
    if finish == "broadcast":
        shape(plate(w,h),black,tags=r"\1a&H19&")
        shape(plate(8,h), color, dx=-w, z=1)
        return rf"\1c{white if index==0 else color}\shad0\bord0"
    if finish == "bracket":
        for sign in (-1, 1):
            shape(plate(5, h),color,dx=w*sign)
            for side in (-1, 1):
                shape(plate(22,5),color,side*h,(w-17)*sign)
        return rf"\1c{white}\bord3\shad4"
    if finish == "resin":
        layer(0,0,10,rf"\1c{color}\3c{black}\bord17\shad0")
        layer(1,0,0,rf"\1c{color}\3c{white}\bord12\shad0")
        return rf"\1c{color}\bord4\3c{black}\shad0"
    return ""
