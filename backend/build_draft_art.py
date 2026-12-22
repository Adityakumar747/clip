"""Regenerate the browser artwork after editing the export vectors."""
import json
from pathlib import Path
from app.pipeline.director_art import artwork
from app.pipeline.title_fx import TitleFX

def draft_art():
    library = {}
    for name in ("study","career","travel","notes","finance"):
        shapes = []
        artwork(TitleFX(text="Preview",motif=name,editorial=True),shapes)
        library[name] = sorted(shapes,key=lambda s:s["layer"])
        shapes = []
        artwork(TitleFX(text="Preview",motif=name,editorial=True,paper="#F7F5EF",color="#CC2044"),shapes)
        library["ref_"+name] = sorted(shapes,key=lambda s:s["layer"])
    return library

if __name__=="__main__":
    path = Path(__file__).resolve().parents[1]/"frontend/src/components/Remotion/vectors.json"
    path.write_text(json.dumps(draft_art(),separators=(",",":"))+"\n",encoding="utf8")
