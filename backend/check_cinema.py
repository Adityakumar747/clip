"""Run two locally supplied recordings through the real offline review path."""
import os
os.environ["HF_HUB_OFFLINE"]="1"
import sys,json,time,shutil,subprocess,tempfile
from pathlib import Path
from unittest.mock import patch
from app.config import settings
from app.assistant import Start,start
from app.queue import get_job

root=Path(__file__).resolve().parents[1]/"video-projects/story-lab"

def verify_export(out,plan):
    import re
    video = str(out / "edit.mp4")
    streams = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-of", "json", "-show_entries",
        "stream=codec_type,width,height,duration", video
    ]))["streams"]
    by_type = {s["codec_type"]: s for s in streams}
    frame = by_type["video"]
    assert (frame["width"], frame["height"]) == (1080, 1920)
    duration = plan["design"]["duration"]
    for kind in ("video", "audio"):
        assert abs(float(by_type[kind]["duration"]) - duration) < .1, kind
    captions = (out / "edit.srt").read_text(encoding="utf8")
    times = [int(h)*3600 + int(mm)*60 + int(s) + int(ms)/1000
             for h, mm, s, ms in re.findall(r"(\d+):(\d+):(\d+),(\d+)", captions)]
    assert len(times) == plan["preflight"]["cues"] * 2 > 0
    assert times == sorted(times) and times[-1] <= duration + .05
    assert all(start < end for start, end in zip(times[::2], times[1::2]))
    print(out.name, len(times)//2, "captions checked, A/V duration OK")


def render(lang,template,reference_style=None):
    enabled = lang in ("director","phase5","phase6","phase7","phase9")
    out=root/"renders"/lang
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, patch.multiple(settings,STORAGE_DIR=tmp,DISABLE_PUBLISHING=True,
            GROQ_API_KEY="",GEMINI_API_KEY="",PEXELS_API_KEY="",LOCAL_VISION_MODEL="",LOCAL_LLM_MODEL="",LOCAL_LLM_BASE_URL=""):
        folder=Path(tmp)/"uploaded_videos"
        folder.mkdir()
        asset="abcd1234_take.mp4"
        shutil.copyfile(root/"media"/(("director" if lang in ("baseline","phase5","phase6","phase7","phase9") else lang)+".mp4"),folder/asset)
        jid=start(Start(asset=asset,mode="reel",template=template,language="hi" if lang in ("director","baseline","phase5","phase6","phase7","phase9") else lang,creative_director=enabled,reference_style=reference_style))["job_id"]
        last=None
        for _ in range(2400):
            job=get_job(jid)
            if job["status"]!=last:
                print(lang,job["status"],flush=True)
                last=job["status"]
            if last in ("awaiting_review","error"):break
            time.sleep(.5)
        if enabled and job["status"]=="awaiting_review":
            from app.queue import start_reviewed_render
            assert not job.get("clips"), "A draft unexpectedly encoded before approval"
            print("Live draft ready, zero output clips. Approving export.", flush=True)
            start_reviewed_render(jid,job["review_candidates"])
            for _ in range(2400):
                job=get_job(jid)
                if job["status"] in ("done","error","cancelled"):
                    break
                time.sleep(.5)
        folder=Path(tmp)/jid
        if (folder/"transcript.json").exists():
            shutil.copyfile(folder/"transcript.json",out/"transcript.json")
        if enabled and job["status"]!="done":
            raise RuntimeError((job.get("status"),job.get("error"),job.get("progress")))
        if not job.get("clips"):
            raise RuntimeError((job.get("error"),job.get("notice"),job.get("progress")))
        candidate=job["clips"][0] if enabled else job["review_candidates"][0]
        plan=dict(candidate["edit_plan"], preflight=candidate.get("preflight"))
        print(candidate["duration"],plan["design"],candidate.get("preflight"),flush=True)
        (out/"plan.json").write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding="utf8")
        for ext in (".mp4",".srt"):
            shutil.copyfile(folder/("clip_1"+ext),out/("edit"+ext))
        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(out/"edit.mp4"),"-f","null","-"],check=True)
        subprocess.run(["ffmpeg","-v","error","-y","-i",str(out/"edit.mp4"),"-vf","fps=1/2,scale=160:284,tile=5x4","-frames:v","1",str(out/"frames.jpg")],check=True)
        verify_export(out, plan)
        if enabled:
            assert plan["creative_director"]["status"]=="offline"
            assert plan["creative_director"]["quality"]["status"] in ("pass","review")
        else:
            assert "creative_director" not in plan
        assert plan["design"]["id"]==template and plan["story"]["beats"]

if __name__=="__main__":
    for name in sys.argv[1:] or ["hinglish","hi"]:
        render(name,"lagoon" if name=="hinglish" else "saffron")
