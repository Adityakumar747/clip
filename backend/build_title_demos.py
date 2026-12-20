"""Build motion cards with the same title compositor used for exports.
Source stock is kept outside the distributed application. See docs/plan/motion.md.
"""
import json
import tempfile
from pathlib import Path
from app.pipeline.title_fx import ROOT, TitleFX, composite, ff

frontend = ROOT.parent / "frontend"
out = frontend / "public" / "looks"
sources = ROOT / "assets/demo/edit"
looks = json.loads((frontend / "src/lib/titleLooks.json").read_text(encoding="utf8"))
offsets = {
    "travel": [2.6, .8, 3.4, 1.4], "41351": [.24,1.8,0], "41664": [6.5,0,3.2],
    "41634": [3.8,12,6,1], "41630": [5,1,11], "41290": [.1,2],
    "39930": [1.5,5.2], "1594": [4,14], "49878":[6,0,10]
}

def build(only=None):
    out.mkdir(parents=True,exist_ok=True)
    featured = "poster sunrise sprint candy midnight diary headline horizon tempo island diamond daybook".split()
    order = sorted(looks,key=lambda t:featured.index(t["id"]) if t["id"] in featured else len(featured))
    used = {}
    with tempfile.TemporaryDirectory(dir=out.parent.parent) as tmp:
        src = Path(tmp) / "shot.mp4"
        for item in order:
            id, video = item["id"], item["footage"]
            timings = offsets.get(video,[0])
            count = used.get(video,0)
            start = item.get("startAt", timings[count%len(timings)])
            used[video] = count+1
            if only and id not in only:
                continue
            grade = "eq=contrast=1.11:saturation=1.23"
            if video == "49878":
                grade += ":gamma=1.5"
            if video in ("41630","41634"):
                grade += ":brightness=.025"
            width = 432 if video=="41630" else 360
            ff(["-ss",str(start),"-i",str(sources/(video+".mp4")), "-t","3","-an",
                "-vf",f"fps=24,scale={width}:640:force_original_aspect_ratio=increase,crop=360:640,setsar=1,{grade}",
                "-pix_fmt","yuv420p","-preset","ultrafast","-crf","14",str(src)])
            path = out / (id+".mp4")
            tmpvid = Path(tmp) / "final.mp4"
            composite(src, tmpvid, TitleFX(**item["fx"]))
            ff(["-ss","1.04","-i",str(tmpvid),"-frames:v","1","-quality","86",str(out/(id+".webp"))])
            tmpvid.replace(path)
            print(id,flush=True)

if __name__=="__main__":
    build()
