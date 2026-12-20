"""Offline integration check. See docs/plan/story-edit.md for media preparation."""
import os
os.environ["HF_HUB_OFFLINE"]="1"
from pathlib import Path
import tempfile, time, shutil, subprocess, json, sys
from unittest.mock import patch
from app.config import settings
from app.assistant import Start, start
from app.queue import get_job
from app.pipeline.broll_catalog import save, CatalogEntry

def render(root, template):
    media = root/"media"
    out = root/"renders"/template
    out.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory() as folder, patch.multiple(settings, STORAGE_DIR=folder,
            DISABLE_PUBLISHING=True,GROQ_API_KEY="",GEMINI_API_KEY="",PEXELS_API_KEY="",LOCAL_LLM_BASE_URL="",LOCAL_LLM_MODEL=""):
        videos = Path(folder)/"uploaded_videos"
        videos.mkdir()
        asset="abcd1234_Ernie_Wright_lunar_eclipse.mp4"
        shutil.copyfile(media/"interview.mp4",videos/asset)
        cache=Path(folder)/"broll_cache"
        cache.mkdir()
        for i,(at,tags) in enumerate([(16.4,"orbit tilted goes around Earth"),(21.7,"Earth shadow lands miles"),(61,"lunar eclipse moon alignment")]):
            name=f"{i:032x}.mp4"
            subprocess.run(["ffmpeg","-v","error","-ss",str(at),"-i",str(media/"broll.mp4.part"),
                "-an","-t","2.6","-vf","scale=1280:720","-preset","veryfast",str(cache/name)],check=True)
            save(CatalogEntry(filename=name,tags=tags,credit="NASA Goddard / SVS 14791"))
        jid=start(Start(asset=asset,mode="reel",template=template,language="en"))["job_id"]
        previous=None
        for _ in range(1200):
            job=get_job(jid)
            if previous!=job["status"]:
                print(job["status"],flush=True)
                previous=job["status"]
            if previous in ("awaiting_review","error"):break
            time.sleep(.5)
        if not job.get("clips"):
            raise RuntimeError((job.get("error"),job.get("progress"),job.get("notice")))
        review=job["review_candidates"][0]
        (out/"preflight.json").write_text(json.dumps(review.get("preflight"),ensure_ascii=False,indent=2),encoding="utf8")
        plan=review["edit_plan"]
        for ev in plan["broll"]:
            ev.pop("filepath",None)
        (out/"plan.json").write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding="utf8")
        for suffix in (".mp4",".srt"):
            shutil.copyfile(Path(folder)/jid/("clip_1"+suffix),out/("edit"+suffix))
        print(plan["keep_segments"],plan["design"],plan["broll"],flush=True)
        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(out/"edit.mp4"),"-f","null","-"],check=True)
        subprocess.run(["ffmpeg","-v","error","-y","-i",str(out/"edit.mp4"),"-vf","fps=1,scale=153:272,tile=6x5","-frames:v","1",str(out/"frames.jpg")],check=True)
        assert plan["story"]["beats"] and plan["broll"] and plan["sfx"]

if __name__=="__main__":
    render(Path(__file__).resolve().parents[1]/"video-projects/story-lab",sys.argv[1] if len(sys.argv)>1 else "sky")
