"""Isolated review, caption, upload, layout and storage checks."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image
from app.config import settings
from app.main import app
from app import studio,workspace


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        config=patch.multiple(settings,STORAGE_DIR=temp.name,GROQ_API_KEY="",GEMINI_API_KEY="",
                              PEXELS_API_KEY="",DISABLE_PUBLISHING=True)
        config.start()
        self.addCleanup(config.stop)
        self.client=TestClient(app)
        self.addCleanup(self.client.close)
        self.jid="addce021"
        self.base=Path(temp.name)
        self.project=self.base/self.jid
        self.project.mkdir()
        (self.project/"job.json").write_text('{"status":"done","params":{"local_only":true}}')
        self.video=self.project/"clip_1.mp4"
        shutil.copyfile(studio.DEMO,self.video)
        self.url=f"/api/projects/{self.jid}/1"

    def test_caption_exports(self):
        self.video.with_suffix(".srt").write_text(
            "1\n00:00:00,000 --> 00:00:01,200\nNever use\n\n2\n00:00:01,200 --> 00:00:02,000\nthis setting.\n\n"
            "3\n00:00:02,000 --> 00:00:03,000\nThanks.\n",encoding="utf8")
        vtt=self.client.get(self.url+"/captions/key.vtt")
        self.assertTrue(vtt.text.startswith("WEBVTT\n\n"),vtt.text)
        self.assertIn("Never use",vtt.text)
        self.assertIn("00:00:01.200",vtt.text)
        self.assertIn("this setting.",vtt.text)
        self.assertNotIn("Thanks",vtt.text)
        self.assertIn("Thanks",self.client.get(self.url+"/captions/full.srt").text)

    def test_review_roles(self):
        digest=studio.file_hash(self.video)
        note=dict(author="Guest",seconds=0.2,decision="Approved")
        for role in ("viewer","commenter","approver"):
            r=self.client.post(self.url+"/share",json=dict(role=role,name="Editor"))
            self.assertEqual(r.status_code,200,r.text)
            secret=r.json()
            headers={"Review-Key":secret["url"].split("#")[1]}
            def send(**extra):
                return self.client.post("/api/review/notes",headers=headers,json={**note,**extra})
            self.assertEqual(send().status_code,403)
            if role=="viewer":
                self.assertEqual(send(note="Hello",decision="Comment").status_code,403)
            if role=="approver":
                with self.assertRaises(ValueError):
                    studio.require_signoff(self.jid,1,digest)
                self.assertEqual(send(code=secret["code"]).status_code,200)
                studio.require_signoff(self.jid,1,digest)
                with self.assertRaises(ValueError):
                    studio.require_signoff(self.jid,1,"new version")
                self.assertEqual(send(code=secret["code"],decision="Changes requested",note="Recut").status_code,200)
                with self.assertRaises(ValueError):
                    studio.require_signoff(self.jid,1,digest)
                self.client.delete(self.url+"/approval")
                studio.require_signoff(self.jid,1,digest)

    def test_covers(self):
        for layout,aspect,height in [("underline","9:16",1920),("poster","4:5",1350),("banner","4:5",1350)]:
            r=self.client.post(self.url+"/cover",json=dict(layout=layout,aspect=aspect,frame=1,
                                        headline="अपने वीडियो को बेहतर बनाएं" if layout=="poster" else "For creators"))
            self.assertEqual(r.status_code,200,r.text)
            with Image.open(self.project/"history"/r.json()["url"].split("/")[-1]) as im:
                self.assertEqual(im.size,(1080,height))

    def test_storage(self):
        old=time.time()-10*86400
        for letter in "abc":
            meta,part,_=workspace.paths(letter*64)
            meta.write_text('{"result":true}' if letter=="b" else '{}')
            part.write_bytes(b"123456")
            if letter!="c":
                for file in (part,meta):
                    os.utime(file,(old,old))
        report=self.client.get("/api/storage").json()
        self.assertEqual(report["stale"],{"a"*64:6})
        body=dict(ids=[i*64 for i in "abc"])
        self.assertEqual(self.client.post("/api/storage/cleanup",json=body).status_code,422)
        body.update(confirm=True)
        self.assertEqual(self.client.post("/api/storage/cleanup",json=body).json()["recovered"],6)
        self.assertTrue(self.video.is_file())
        for letter in "bc":
            self.assertTrue(workspace.paths(letter*64)[1].is_file())

    def test_chunk_integrity_resume_and_draft_race(self):
        data=self.video.read_bytes()
        chunk=len(data)//2+1
        with patch.object(workspace,"CHUNK",chunk):
            parts=[data[:chunk],data[chunk:]]
            body=dict(filename="take.mp4",size=len(data),hashes=[hashlib.sha256(x).hexdigest() for x in parts])
            def begin():
                return self.client.post("/api/transfers",json=body).json()
            token=begin()["id"]
            url="/api/transfers/"+token
            self.assertEqual(self.client.put(url+"?offset=0",content=b"x"*chunk).status_code,422)
            self.assertEqual(self.client.put(url+"?offset=0",content=parts[0]).status_code,200)
            self.assertEqual(begin()["offset"],chunk)
            self.assertEqual(self.client.put(url+f"?offset={chunk}",content=parts[1]).status_code,200)
            result=self.client.post(url+"/finish").json()
            self.assertEqual(Path(result["video_path"]).read_bytes(),data)
            self.assertEqual(begin()["result"]["filename"],result["filename"])
        payload=dict(version=0,draft={"title":"My video"})
        self.assertEqual(self.client.put("/api/drafts/take",json=payload).json()["version"],1)
        self.assertEqual(self.client.put("/api/drafts/take",json=payload).status_code,409)
