"""Render the local Hindi fixture with a saved reference still, offline."""
from fastapi import UploadFile
from app.reference import extract
from check_cloud_story import apply, root, render, creative, patch, json

if __name__=="__main__":
    with (root/"media/reference-style-1.jpg").open("rb") as stream:
        style = extract(UploadFile(file=stream,filename="sample.jpg")).model_dump()
    with patch.object(creative,"apply_direction",apply):
        render("phase9","saffron",style)
    plan = json.loads((root/"renders/phase9/plan.json").read_text(encoding="utf8"))
    report = plan["creative_director"]
    assert report["reference_style"]==style
    assert report["vision"]=="groq"
    assert len({s["composition"] for s in report["scenes"]})>=5
    print(report["quality"])
