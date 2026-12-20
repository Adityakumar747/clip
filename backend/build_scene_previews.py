"""Compact motion studies for the second gallery. Use build_pack_samples for full jobs."""
from pathlib import Path
import sys, tempfile
from app.config import settings
from app.pipeline.title_fx import composite, TitleFX, ff
from app.pipeline.pack_motion import SCENES
from app.assistant import design

ROOT=Path(__file__).resolve().parent
OUT=ROOT.parent/"frontend/public/pack-previews"
def generate(names):
    source=ROOT/"assets/demo/creator.mp4"
    with tempfile.TemporaryDirectory() as folder:
        excerpt=Path(folder)/"excerpt.mp4"
        ff(["-i",str(source),"-t","6.5","-vf","fps=24,scale=360:640:force_original_aspect_ratio=increase,crop=360:640",
            "-c:v","libx264","-preset","veryfast","-c:a","aac",str(excerpt)])
        for key in names:
            pack,layers=design(key)
            clip=OUT/(key+".mp4")
            spec=dict(id=key,at=3.55,cards=True,headline=pack["layers"][0]["text"].title(),duration=17.33)
            if key in ("lagoon","saffron"):
                spec.update(text=spec["headline"],beats_fx=[dict(start=2.0,text="Soft light",role="contrast")])
            composite(excerpt,clip,[TitleFX.model_validate(t) for t in layers],design=spec,footage=source,duration=6.5)
            ff(["-ss","4.96","-i",str(clip),"-frames:v","1",str(clip.with_suffix(".webp"))])
            print(key,flush=True)

if __name__=="__main__":
    generate(sys.argv[1:] or list(SCENES))
