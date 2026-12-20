"""Exercise long-file import, timed selection, review, encoding and ZIP in isolation."""
import json
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile
from app.config import settings
from app import main,queue
from app.pipeline.render import probe_media_info


class LongVideoTests(unittest.TestCase):
    def wait(self,jid,expected):
        for _ in range(1200):
            job=queue.get_job(jid)
            if job["status"] in (expected,"error"):
                self.assertEqual(job["status"],expected,job.get("error"))
                return job
            time.sleep(.1)
        self.fail("Timed out waiting for "+expected)

    def test_topic_review_export(self):
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(settings,STORAGE_DIR=tmp,DISABLE_PUBLISHING=True,
                    GROQ_API_KEY="",GEMINI_API_KEY="",PEXELS_API_KEY=""):
            source=Path(tmp)/"uploaded_videos"/"05abefd2_interview.mp4"
            source.parent.mkdir()
            subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i","testsrc2=size=320x180:rate=10",
                "-f","lavfi","-i","sine=frequency=330","-t","120","-c:v","libx264","-preset","ultrafast",
                "-c:a","aac",str(source)],check=True)
            # Known timecodes isolate selection and rendering from recognition accuracy.
            segments=[]
            for i,subject in enumerate(("shoes","portraits","cars","food","books","coffee")):
                start=i*20
                segments.append(dict(start=start,end=start+7,text=f"How do you photograph {subject} inside a dark room?"))
                segments.append(dict(start=start+7,end=start+17,text="Move the light closer because the subject should stand out."))
            with patch("app.queue.transcribe_audio",return_value=dict(language="en",duration=120,segments=segments)), \
                    patch("app.workspace.whisper_ready",return_value=True):
                jid=main.submit_job(main.JobCreateRequest(url=str(source),topic="portrait lighting",local_only=True,
                    clip_count=3,min_len=15,max_len=18,review_before_render=True,auto_edit=True,detect_length=True,
                    smart_edit=True,auto_clean_audio=False,framing="center",video_quality="best"))["job_id"]
                job=self.wait(jid,"awaiting_review")
                selected=job["review_candidates"]
                self.assertEqual(len(selected),1)
                self.assertAlmostEqual(selected[0]["start"],20,delta=.25)
                self.assertAlmostEqual(selected[0]["end"],37,delta=.25)
                queue.start_reviewed_render(jid,selected)
                self.wait(jid,"done")
            folder=Path(tmp)/jid
            self.assertAlmostEqual(probe_media_info(str(folder/"clip_1.mp4"))["duration"],17,delta=.15)
            with zipfile.ZipFile(next(folder.glob("*.zip"))) as archive:
                self.assertIsNone(archive.testzip())
                self.assertTrue({"clip_1.mp4","clip_1.srt","manifest.json","timeline/clip_1.fcpxml"}<=set(archive.namelist()))
            queue.jobs_db.pop(jid,None)
