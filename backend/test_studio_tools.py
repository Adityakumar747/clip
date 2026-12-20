"""Offline end-to-end checks for local project history, review, covers and narration."""
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.config import settings
from app.main import app
from app import studio
from app.pipeline.render import probe_media_info
from app.voice import VOICES, NAMES


class StudioTools(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = patch.multiple(settings, STORAGE_DIR=folder.name, GROQ_API_KEY="", GEMINI_API_KEY="",
                                PEXELS_API_KEY="", DISABLE_PUBLISHING=True)
        config.start()
        self.addCleanup(config.stop)
        self.c = TestClient(app)
        self.addCleanup(self.c.close)
        self.project = Path(folder.name) / "cffde120"
        self.project.mkdir()
        self.path = "/api/projects/cffde120/1"
        (self.project/"job.json").write_text('{"status":"done","params":{"project_name":"Sample"}}')
        shutil.copyfile(studio.DEMO,self.project/"clip_1.mp4")
        (self.project/"clip_1.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nFirst client\n")

    def test_review_version_and_revoke(self):
        info = self.c.post(self.path+"/share").json()
        key = {"Review-Key":info["url"].split("#")[1]}
        from review_server import app as reader
        reviewer = TestClient(reader)
        self.addCleanup(reviewer.close)
        self.assertEqual(reviewer.get("/api/review").status_code,200)
        self.assertEqual(reviewer.get("/api/projects").status_code,404)
        self.assertEqual(reviewer.get("/api/publisher/channels").status_code,404)
        self.assertEqual(reviewer.get("/api/review/notes",headers=key).json(),[])
        self.assertEqual(self.c.get("/api/review/media").status_code,404)
        (self.project/"clip_1.mp4").write_bytes(b"Updated video")
        r = self.c.get("/api/review/media",headers={**key,"Range":"bytes=10-30"})
        self.assertEqual(r.status_code,206)
        self.assertEqual(r.content,studio.DEMO.read_bytes()[10:31])
        note = dict(author="Reviewer",note="Great opening",seconds=2.4,decision="Approved")
        self.assertEqual(self.c.post("/api/review/notes",headers=key,json=note).status_code,200)
        note["seconds"]=200
        self.assertEqual(self.c.post("/api/review/notes",headers=key,json=note).status_code,422)
        link = self.c.get(self.path+"/tools").json()["links"][0]
        self.assertEqual(link["notes"][0]["decision"],"Approved")
        self.assertNotIn("digest",link)
        self.assertEqual(self.c.delete(self.path+"/share/"+info["id"]).status_code,200)
        self.assertEqual(self.c.get("/api/review/media",headers=key).status_code,404)
        self.assertEqual(self.c.get("/api/review/notes",headers=key).status_code,404)

    def test_cover_and_history(self):
        self.assertEqual(self.c.get("/api/projects").json()[0]["name"],"Sample")
        studio.archive_clip("cffde120",1)
        result = self.c.get(self.path+"/tools").json()
        self.assertEqual(result["transcript"],"First client")
        self.assertEqual(len(result["files"]),2)
        for entry in result["files"]:
            self.assertEqual(self.c.get(entry["url"]).status_code,200)
        cover = self.c.post(self.path+"/cover",json={"headline":"My first client"}).json()
        self.assertTrue(self.c.get(cover["url"]).content.startswith(b"\xff\xd8"))
        self.assertEqual(self.c.post(self.path+"/translate",json={"language":"hi"}).status_code,503)
        self.assertEqual(self.c.get("/api/projects/cffde120/history/job.json").status_code,404)

    def test_automation_blocked(self):
        from app.pipeline.publisher.scheduler import process_queue_item
        self.assertEqual(process_queue_item({"id":"draft"},manual=True)["status"],"skipped")

    @unittest.skipUnless(all((VOICES/(n+".onnx")).exists() for n in NAMES.values()),"Install Piper voices first")
    def test_local_dubs(self):
        for lang, text in (("en","My first client."),("hi","मुझे अपना पहला काम कैसे मिला?")):
            r = self.c.post(self.path+"/dub",json=dict(language=lang,text=text))
            self.assertEqual(r.status_code,200,r.text)
            info=probe_media_info(str(self.project/"history"/r.json()["url"].split("/")[-1]))
            self.assertTrue(info["has_audio"])
            self.assertAlmostEqual(info["duration"],probe_media_info(str(studio.DEMO))["duration"],delta=.12)



    def test_silent_upload_editor_and_export(self):
        import subprocess
        import time
        src = self.project / "src.mkv"
        subprocess.run(["ffmpeg","-v","error","-i",str(studio.DEMO),"-t","2","-an","-c:v","copy",str(src)], check=True)
        upload = self.c.post("/api/upload-video",files={"file":("short.mkv",src.read_bytes(),"video/x-matroska")})
        self.assertEqual(upload.status_code,200)
        params = dict(url=upload.json()["video_path"],auto_edit=True,auto_clean_audio=False,
                      review_before_render=True,video_quality="720p",framing="center",ai_provider="local")
        job = self.c.post("/api/jobs",json=params).json()["job_id"]
        url = "/api/jobs/"+job
        for _ in range(200):
            data = self.c.get(url).json()
            if data["status"] in ("error","awaiting_review"):
                break
            time.sleep(.1)
        self.assertEqual(data["status"],"awaiting_review",data.get("error"))
        self.assertIn(b"ftyp",self.c.get(url+"/source",headers={"Range":"bytes=0-31"}).content)
        clip = self.c.post(url+"/candidates/1/render",json={"candidate":data["review_candidates"][0]})
        self.assertEqual(clip.status_code,200,clip.text[:200])
        self.assertEqual(self.c.get(clip.json()["clip"]["download_url"]).status_code,200)
