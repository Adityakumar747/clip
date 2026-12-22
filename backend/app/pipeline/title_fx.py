"""Opening titles. The preview and the final export share the same compositor."""
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
import subprocess
import threading
import unicodedata

import numpy as np
from pydantic import BaseModel, Field, field_validator

from app.config import settings
from app.pipeline.captions import format_ass_time

ROOT = Path(__file__).resolve().parents[2]
FONTS = ROOT / "assets" / "fonts"
LOCK = threading.Semaphore(2)


class TitleFX(BaseModel):
    text: str = Field(min_length=1, max_length=48)
    behind: bool = True
    editorial: bool = False
    palette: Literal["","cherry","ocean","forest","indigo","amber"] = ""
    paper: str = Field(default="",pattern=r"^(?:#[0-9a-fA-F]{6})?$")
    layout: Literal["","left","right","center"] = ""
    motif: Literal["","study","notes","travel","career","finance"] = ""
    background: Literal["original", "blur", "mono", "darken", "warm"] = "original"
    color: str = Field(default="#FFDD45", pattern=r"^#[a-fA-F0-9]{6}$")
    font: Literal["Anton", "Poppins", "Bangers", "Bebas Neue", "Georgia", "Consolas", "Montserrat", "Outfit", "Space Grotesk"] = "Anton"
    motion: Literal["pop", "rise", "drift", "type", "bounce", "spin", "pulse", "fade", "slide", "wipe", "focus", "slam", "split", "fold", "glide", "stretch", "drop", "iris"] = "pop"
    finish: Literal["solid", "outline", "glow", "glitch", "shadow", "echo", "box", "retro", "duet", "paper", "ink", "chrome",
                      "trace", "wall", "cutout", "aura", "cover", "verse", "label", "tape",
                      "marker", "prism", "racing", "subtitle", "broadcast", "resin", "bracket"] = "solid"
    position: int = Field(ge=10, le=80, default=20)
    size: int = Field(ge=50, le=100, default=95)
    seconds: float = Field(ge=1, le=8, default=3)
    stack: bool = False
    spatial: bool = False
    face_safe: bool = False
    auto_text: bool = False
    tilt: int = Field(ge=-15, le=15, default=0)
    start: float = Field(ge=0, le=7200, default=0)

    @field_validator("text")
    @classmethod
    def title(cls, value):
        clean = " ".join(value.translate(str.maketrans("", "", "{}\\")).split())
        if not clean:
            raise ValueError("Enter a title")
        return clean


@lru_cache(maxsize=1)
def model():
    import onnxruntime as ort
    path = Path(settings.RVM_MODEL_PATH or ROOT / "models" / "rvm.onnx")
    if not path.is_file():
        raise RuntimeError("Install the RVM model or turn off Behind person.")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def ff(args, cwd=None):
    result = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *args],
                            cwd=cwd, stderr=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace")[-600:])


def matte(source, path, fx, still=False):
    """Keep recurrent state per video and process only the visible title window."""
    net = model()
    occlusion = []
    center = round(fx.position * 5.12)
    state = [np.zeros((1, 1, 1, 1), np.float32) for _ in range(4)]
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", str(fx.start), "-i", str(source),
           "-t", str(fx.seconds), "-vf", "fps=24,scale=288:512", "-pix_fmt", "rgb24",
           "-f", "rawvideo", "-"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as stream, path.open("wb") as out:
        try:
            while raw := stream.stdout.read(288 * 512 * 3):
                if still and out.tell():
                    continue
                rgb = np.frombuffer(raw, np.uint8).reshape(512, 288, 3)
                tensor = rgb.transpose(2, 0, 1)[None].astype(np.float32) / 255
                inputs = {f"r{i}i": item for i, item in enumerate(state, 1)}
                inputs.update(src=tensor, downsample_ratio=np.array([0.5], np.float32))
                alpha, *state = net.run(["pha", "r1o", "r2o", "r3o", "r4o"], inputs)
                if fx.face_safe and fx.behind:
                    band = alpha.reshape(512,288)[max(0,center-28):center+28,34:254]
                    occlusion.append(float(band.mean()))
                if fx.paper and fx.layout in ("left","right"):
                    # Feather only the exposed edge of a cropped shoulder.
                    ramp = np.linspace(0,1,32,dtype=np.float32)
                    ramp = ramp*ramp*(3-2*ramp)
                    if fx.layout=="right":
                        alpha[..., :32] *= ramp
                    else:
                        alpha[..., -32:] *= ramp[::-1]
                out.write((np.clip(alpha, 0, 1) * 255).astype(np.uint8).tobytes())
        finally:
            stream.stdout.close()
        if stream.wait() or not out.tell():
            raise RuntimeError("No frames at the selected title time.")
    # Leave the fill behind the person but keep the word legible on tight crops.
    return bool(occlusion and np.percentile(occlusion, 75) >= .38)


def _type_units(text):
    """Keep matras, virama conjuncts, joiners and emoji modifiers on the same beat."""
    units = []
    for c in text:
        combining = unicodedata.category(c).startswith("M") or c in "\u200d\u200c" or "\U0001F3FB"<=c<="\U0001F3FF"
        if units and (combining or units[-1].endswith(("\u094d", "\u200d"))):
            units[-1] += c
        else:
            units.append(c)
    return units


def script(fx, path=None, foreground=False):
    # libass shapes Devanagari and Latin text using the platform font provider.
    text = fx.text
    parts = text.split()
    if fx.finish == "verse" and fx.stack and len(parts) >= 3:
        mid = max(range(1,len(parts)-1), key=lambda i:len(parts[i]))
        lines = [" ".join(parts[:mid]), parts[mid], " ".join(parts[mid+1:])]
    elif fx.stack and " " in text:
        mid = min((i for i, c in enumerate(text) if c == " "), key=lambda i: abs(i - (len(text)-1)/2))
        lines = [text[:mid], text[mid+1:]]
    else:
        lines = [text]
    size = int(min(330 if len(lines) == 1 else 220, 1220 / max(
        sum(1.22 if c in "MW@%" else .54 if c in " ilI" else 1 for c in line) for line in lines)) * fx.size / 100)
    y = round(19.2 * fx.position)
    color = "&H" + fx.color[5:7] + fx.color[3:5] + fx.color[1:3] + "&"
    devanagari = any("\u0900" <= c <= "\u097f" for c in text)
    hindi_font = "Noto Sans Devanagari" if (FONTS/"NotoSansDevanagari.ttf").is_file() else "Nirmala UI"
    font = hindi_font if devanagari else fx.font
    from PIL import ImageFont
    font_file = {"Noto Sans Devanagari":"NotoSansDevanagari.ttf",
                 "Anton": "Anton-Regular.ttf", "Bebas Neue": "BebasNeue-Regular.ttf",
                 "Bangers": "Bangers-Regular.ttf", "Poppins": "Poppins-Black.ttf",
                 "Outfit": "Outfit-Black.ttf", "Montserrat": "Montserrat-ExtraBold.ttf",
                 "Space Grotesk": "SpaceGrotesk-Bold.ttf"}.get(font)
    if font=="Georgia" and Path("C:/Windows/Fonts/georgiab.ttf").is_file():
        font_file=Path("C:/Windows/Fonts/georgiab.ttf")
    if font_file:
        face = ImageFont.truetype(str(FONTS / font_file), 100)
        width = max(face.getlength(line) for line in lines) / sum(face.getmetrics())
        safe_width = 800 if path else 865 if fx.motion in ("pulse", "drift", "spin") or fx.tilt else 940
        size = int(min(580 if len(lines) == 1 else 345, safe_width / max(width, .5)) * fx.size / 100)
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Hero,Anton,120,&H00FFFFFF,&H00FFFFFF,&H00101012,&H80101012,0,0,0,0,100,100,0,0,1,4,2,5,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    base_size, base_font = size, font
    for idx, line in enumerate(lines):
        size, font = base_size, base_font
        units = _type_units(line) if fx.motion=="type" else []
        if fx.behind and fx.finish == "cover" and len(lines)>1 and (idx==1) != foreground:
            continue
        cy = int(y + (idx - (len(lines)-1)/2) * size * (1.04 if fx.finish=="paper" or devanagari else .86))
        if fx.finish == "verse" and len(lines)==3 and idx!=1:
            size = round(size*.66)
            if not devanagari:
                font = "Georgia"
        if fx.finish == "cover" and len(lines)>1 and idx==1:
            cy = max(cy, 1140) if fx.behind else cy
            size = round(size*.78)
            if not devanagari:
                font = "Georgia"
        cy = max(int(size*.35) + 15, min(1900-size//2, cy))
        offset = .09 * idx
        duration = int(1000 * (fx.seconds-offset))
        motion = {
            "pop": r"\fscx65\fscy65\t(0,170,\fscx106\fscy106)\t(170,290,\fscx100\fscy100)",
            "bounce": r"\fscy45\t(0,160,\fscy120)\t(160,270,\fscy92)\t(270,400,\fscy100)",
            "spin": rf"\frz-24\fscx40\fscy40\t(0,350,\frz{fx.tilt}\fscx100\fscy100)",
            "fold": r"\frx82\fscy14\t(0,320,\frx-12\fscy108)\t(320,480,\frx0\fscy100)",
            "stretch": r"\fscx20\fscy143\t(0,220,\fscx105\fscy86)\t(220,390,\fscx100\fscy100)",
            "iris": rf"\clip(540,{cy},540,{cy})\t(0,460,\clip(0,0,1080,1920))",
            "pulse": r"\t(0,450,\fscx108\fscy108)\t(450,950,\fscx100\fscy100)",
        }.get(fx.motion, "")
        if fx.motion == "wipe":
            motion = r"\clip(0,0,0,1920)\t(0,540,\clip(0,0,1080,1920))"
        elif fx.motion == "focus":
            motion = r"\blur23\fscx119\fscy119\t(0,450,\blur0\fscx100\fscy100)"
        elif fx.motion == "slam":
            motion = r"\fscx174\fscy174\blur12\t(0,185,\blur0\fscx91\fscy91)\t(185,290,\fscx100\fscy100)"
        if font in ("Montserrat", "Outfit", "Space Grotesk"):
            motion += r"\b800"
        def layer(z, dx, dy, style, drawing=""):
            x, yy = 540+dx, cy+dy
            pos = {
                "drop": rf"\move({x},{yy-420},{x},{yy},0,300)",
                "glide": rf"\move({x},{yy+56},{x},{yy-56},0,{duration})",
                "rise": rf"\move({x},{yy+135},{x},{yy},0,340)",
                "split": rf"\move({x+(1040 if idx else -1040)},{yy},{x},{yy},0,390)",
                "slide": rf"\move({x-620},{yy},{x},{yy},0,350)",
                "drift": rf"\move({x-38},{yy},{x+38},{yy},0,{duration})",
            }.get(fx.motion, rf"\pos({x},{yy})")
            tags = rf"\fn{font}\fs{size}\frz{fx.tilt}\1c{color}\fad({310 if fx.motion=='fade' else 65},150)" + pos + motion + style
            content = drawing or line
            if fx.motion == "type" and not drawing:
                step = min(80, int(550/len(units)))
                content = "".join(r"{\1a&HFF&\3a&HFF&\4a&HFF&\t("+str(i*step)+","+str(i*step+20)+r",\1a&H00&\3a&H00&\4a&H00&)}"+c for i,c in enumerate(units))
            if path:
                # Each ASS span follows a projected scene anchor. Keep the entrance
                # envelope on the title clock instead of restarting at every sample.
                for j, (at, pose) in enumerate(path):
                    end = path[j+1][0] if j+1 < len(path) else fx.seconds
                    if end <= offset:
                        continue
                    dt = max(0,at-offset)
                    dx3,dy3,zoom,pitch,yaw,roll = pose
                    next_pose = path[min(j+1,len(path)-1)][1]
                    def anchor(t,px,py):
                        progress = min(1,max(0,t-offset)/.34)
                        ax = x + px * 3.75
                        ay = yy + py * 3.75
                        if fx.motion == "drop":
                            ay -= 420*(1-progress)
                        if fx.motion == "glide":
                            ay += 56-112*t/fx.seconds
                        if fx.motion == "split":
                            ax += (1040 if idx else -1040)*(1-progress)
                        if fx.motion == "rise":
                            ay += 135*(1-progress)
                        if fx.motion == "slide":
                            ax -= 620*(1-progress)
                        if fx.motion == "drift":
                            ax += 76*t/fx.seconds-38
                        return round(ax), round(ay)
                    sx,sy = anchor(at,dx3,dy3)
                    ex,ey = anchor(end,*next_pose[:2])
                    scale = 100*(1+zoom)
                    if fx.motion in ("pop", "bounce", "spin"):
                        scale *= min(1, .58+dt*2)
                    elif fx.motion == "pulse":
                        scale *= 1+.07*np.sin(dt*5)
                    if fx.motion == "spin":
                        roll += max(0,1-dt/.4)*28
                    alpha = int(255*(1-min(1,(dt+.05)/.18,(fx.seconds-at)/.16)))
                    spatial = (rf"\fn{font}\fs{size}\1c{color}\move({sx},{sy},{ex},{ey})"
                               rf"\frx{-pitch:.2f}\fry{yaw:.2f}\frz{fx.tilt-roll:.2f}"
                               rf"\fscx{scale:.1f}\fscy{scale:.1f}\alpha&H{alpha:02X}&"+style)
                    phrase = content if drawing else "".join(units[:max(1,int(dt*len(units)/.55))]) if fx.motion=="type" else line
                    events.append(f"Dialogue: {z},{format_ass_time(fx.start+max(offset,at))},{format_ass_time(fx.start+end)},Hero,,0,0,0,,{{{spatial}}}{phrase}\n")
                return
            events.append(f"Dialogue: {z},{format_ass_time(fx.start+offset)},{format_ass_time(fx.start+fx.seconds)},Hero,,0,0,0,,{{{tags}}}{content}\n")
        if foreground and fx.finish == "trace":
            layer(1, 0, 0, rf"\1a&HFF&\3c{color}\bord4\shad0\3a&H20&")
            continue
        if fx.finish == "glow":
            layer(0, 0, 0, rf"\bord14\3c{color}\blur22")
        if fx.finish == "glitch":
            layer(0, -12, -4, r"\1c&HFFEF00&\bord0\shad0")
            layer(0, 12, 4, r"\1c&H5D00FF&\bord0\shad0")
        if fx.finish == "echo":
            for n in (1, 2):
                layer(0, 0, n*max(25,int(size*.14)), rf"\1a&HFF&\3c{color}\bord3\shad0")
        from app.pipeline.title_designs import decorate
        custom = decorate(fx, layer, line, idx, len(lines), size, color, face if font_file else None)
        if fx.finish=="paper":
            r,g,b=(int(fx.color[i:i+2],16) for i in (1,3,5))
            if .299*r+.587*g+.114*b<112:
                custom=r"\b1\i1\bord6\3c&HDDFFF3&\shad5\4a&H24&"
        if fx.paper and fx.finish=="solid":
            custom = r"\bord0\shad0\b1"
        layer(2, 0, 0, custom or {
            "duet": (r"\1c&HFFFFFF&\bord1\shad2" if idx==0 and len(lines)>1 else r"\i1\bord2\shad6"),
            "paper": r"\b1\i1\bord2\shad4\4a&H30&",
            "ink": r"\bord13\3c&HFAFAFA&\shad12\4c&H161616&\4a&H00&",
            "chrome": r"\bord4\3c&HFBF6EA&\shad9\4c&HEE965E&\4a&H00&",
            "outline": rf"\1a&HFF&\3c{color}\bord6\shad0",
            "shadow": r"\bord6\shad13\4a&H10&",
            "retro": r"\i1\bord5\shad10\4c&H2020A0&\4a&H00&",
            "box": r"\bord15\blur9\3a&H33&",
            "glow": r"\bord1\shad0",
            "glitch": r"\bord1\shad0",
        }.get(fx.finish, ""))
    if fx.motif and fx.editorial and not foreground:
        from app.pipeline.director_art import artwork
        return header + artwork(fx) + "".join(events)
    return header + "".join(events)


def composite(source, output, fx, still=False, *, design=None, footage=None, duration=0, subtitles=None):
    source, output = Path(source).resolve(), Path(output).resolve()
    with LOCK, TemporaryDirectory(prefix="clip-title-") as temp:
        folder = Path(temp)
        titles = fx if isinstance(fx, list) else [fx]
        if len(titles)>5 or (not titles and not design):
            raise ValueError("Choose between one and five titles")
        fonts = FONTS.as_posix().replace(":", r"\:").replace("'", r"\'")
        inputs = ["-i", str(source)]
        filters = []
        previous, mask_index = "0:v", 0
        import cv2
        cap = cv2.VideoCapture(str(source))
        w, h = (int(cap.get(i)) for i in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()
        for i, cue in enumerate(titles):
            from app.pipeline.spatial import track
            cue, path = track(source, cue, still)
            (folder / f"title{i}.ass").write_text(script(cue, path), encoding="utf8")
            title = f"ass=title{i}.ass:fontsdir='{fonts}'"
            dest = f"v{i}"
            if not cue.behind and cue.background == "original":
                filters.append(f"[{previous}]{title}[{dest}]")
            else:
                mask_file = f"alpha{i}.raw"
                obscured = matte(source, folder / mask_file, cue, still)
                inputs += ["-f", "rawvideo", "-pix_fmt", "gray", "-s", "288x512", "-r", "24", "-i", mask_file]
                mask_index += 1
                effect = {"blur": "gblur=sigma=14", "mono": "hue=s=0",
                          "darken": "eq=brightness=-0.19", "warm": "colorbalance=rs=.25:bs=-.20"}.get(cue.background)
                if cue.editorial and cue.behind:
                    effect = f"drawbox=x=0:y=0:w=iw:h=ih:color=0x{cue.paper[1:] or 'FFF5EB'}:t=fill"
                bg = []
                if effect:
                    bg.append(f"{effect}:enable='between(t,{cue.start},{cue.start+cue.seconds})'")
                if cue.behind:
                    bg.append(title)
                after = "" if cue.behind else "," + title
                second_line = cue.finish == "cover" and cue.stack and " " in cue.text
                if cue.behind and (obscured or cue.finish == "trace" or second_line):
                    front = cue if second_line else cue.model_copy(update={"finish":"trace"})
                    (folder / f"front{i}.ass").write_text(script(front, path, foreground=True), encoding="utf8")
                    after = f",ass=front{i}.ass:fontsdir='{fonts}'"
                filters.extend([
                    f"[{previous}]format=yuv444p,split=2[clean{i}][bg{i}]",
                    f"[bg{i}]{','.join(bg)}[t{i}]",
                    f"[{mask_index}:v]tpad=start_duration={cue.start}:start_mode=clone[raw{i}]",
                ])

                # A limited-range black (16) leaks the source plate into the paper.
                alpha_range = ":in_range=full:out_range=full" if cue.paper else ""
                def expand_mask(label, result):
                    filters.extend([
                        f"[{label}]scale={w}:{h}{alpha_range},format=yuv444p,extractplanes=y,split=3[a{result}][b{result}][c{result}]",
                        f"[a{result}][b{result}][c{result}]mergeplanes=0x001020:yuv444p[{result}]",
                    ])
                base = f"t{i}"
                if cue.behind and cue.finish in ("cutout","aura"):
                    # Grow a second copy of the moving silhouette. Limit the border
                    # to this title's interval even when the last mask is repeated.
                    edge = ("dilation,dilation,dilation,boxblur=1" if cue.finish=="cutout"
                            else "dilation,dilation,dilation,dilation,boxblur=10:2")
                    filters.extend([
                        f"[raw{i}]split[inside{i}][grow{i}]",
                        f"[grow{i}]{edge}[edge{i}]",
                        f"[t{i}]split[pic{i}][color{i}]",
                        f"[color{i}]drawbox=x=0:y=0:w=iw:h=ih:color=0x{cue.color[1:]}:t=fill[ink{i}]",
                    ])
                    expand_mask(f"edge{i}",f"border{i}")
                    filters.append(f"[pic{i}][ink{i}][border{i}]maskedmerge=enable='between(t,{cue.start},{cue.start+cue.seconds})'[rim{i}]")
                    base = f"rim{i}"
                    expand_mask(f"inside{i}",f"m{i}")
                else:
                    expand_mask(f"raw{i}",f"m{i}")
                if cue.motif and cue.editorial and cue.behind:
                    # Scale the live subject and its alpha together. Leave the full frame
                    # intact outside the insert and keep captions on the final canvas.
                    factor = .37 if cue.paper else .356
                    sw, sh = 2*round(w*factor), 2*round(h*factor)
                    x = {"left":"0","right":"ow-iw"}.get(cue.layout,"(ow-iw)/2")
                    fit = f"scale={sw}:{sh},pad={w}:{h}:{x}:oh-ih,setsar=1"
                    filters.extend([
                        f"[clean{i}]{fit}[portrait{i}]",
                        f"[m{i}]extractplanes=y,{fit},split=3[ma{i}][mb{i}][mc{i}]",
                        f"[ma{i}][mb{i}][mc{i}]mergeplanes=0x001020:yuv444p[small{i}]",
                        f"[{base}][portrait{i}][small{i}]maskedmerge=enable='between(t,{cue.start},{cue.start+cue.seconds})'{after}[{dest}]"
                    ])
                else:
                    filters.append(f"[{base}][clean{i}][m{i}]maskedmerge{after}[{dest}]")
            previous = dest
        if design:
            from app.pipeline.pack_motion import add_graphics
            previous=add_graphics(design,footage,folder,inputs,filters,previous,w,h,duration)
        if subtitles:
            import shutil
            shutil.copyfile(subtitles,folder/"captions.ass")
            filters.append(f"[{previous}]subtitles=captions.ass:fontsdir='{fonts}'[words]")
            previous="words"
        graph = ";".join(filters + [f"[{previous}]format=yuv420p[v]"])
        ff([*inputs, "-filter_complex", graph, "-map", "[v]", "-map", "0:a?",
            "-c:a", "copy", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)], cwd=temp)
