"""Run against temporary footage. Never start the scheduler or use a provider."""
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.config import settings
from app import storyboard as story


class AssemblyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        scope = patch.object(settings, "STORAGE_DIR", temp.name)
        scope.start()
        self.addCleanup(scope.stop)
        app = FastAPI()
        app.include_router(story.router)
        self.client = TestClient(app)
        self.folder = Path(temp.name)/"uploaded_videos"
        self.folder.mkdir()

    def wait(self, url):
        for _ in range(500):
            item = self.client.get(url).json()
            if item["status"] not in ("analyzing","rendering"):
                return item
            time.sleep(.1)
        self.fail("Timed out")

    def test_edit_render(self):
        names = ["1234abcd_one.mp4","cdef1234_two.mp4"]
        for n, name in enumerate(names):
            subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i",
                "testsrc2=size=176x320:rate=30" if n else "color=c=blue:s=320x180:r=24",
                *([] if n else ["-f","lavfi","-i","sine=frequency=523"] ),
                "-t","1","-c:v","libx264",str(self.folder/name)],check=True)
        new = self.client.post("/stories", json=dict(assets=names,analyze=False))
        self.assertEqual(new.status_code,200,new.text)
        url = "/stories/"+new.json()["id"]
        board = self.wait(url)
        self.assertEqual(board["status"],"ready")
        shots = [dict(board["shots"][i%2],start=.1,end=.9,transition=t,locked=(i==0))
                 for i,t in enumerate(["cut","white","fade","blur"])]
        data = dict(shots=shots,version=1)
        self.assertEqual(self.client.put(url,json=data).json()["version"],2)
        self.assertEqual(self.client.put(url,json=data).status_code,409)
        shots[0]["end"]=.7
        self.assertEqual(self.client.put(url,json=dict(shots=shots,version=2)).status_code,409)
        self.assertEqual(self.client.post(url+"/render",json=dict(version=2)).status_code,200)
        result=self.wait(url)
        self.assertEqual(result["status"],"done",result)
        video = result["result"]
        self.assertTrue(Path(video["video_path"]).is_file())
        from app.storyboard import rendered_story
        self.assertTrue(rendered_story(video["video_path"]))
        self.assertFalse(rendered_story(Path(video["video_path"]).with_name("ffffffff_story.mp4")))
        self.assertAlmostEqual(video["duration"],3.2,delta=.08)
        self.assertEqual((video["width"],video["height"],video["has_audio"]),(1080,1920,True))
        self.assertEqual(len(result["timeline"]),4)
        restored=self.client.post(url+"/undo",json=dict(version=2)).json()
        self.assertEqual(restored["shots"],board["shots"])
        self.assertIsNone(restored["result"])
        self.assertFalse(restored.get("timeline"))

    def test_language_and_trim(self):
        self.assertEqual(story.classify("कैसे शुरू करें", "tutorial"),"Hook")
        self.assertEqual(story.classify("dekho example", "launch"),"Proof")
        board={"assets":{"x":{"duration":5,"words":[{"start":1,"end":2}]}},"shots":[]}
        with self.assertRaises(story.HTTPException):
            story.validate_shots(board,[dict(asset="x",start=1.2,end=5,enabled=True)])

    def test_story_order_and_local_insert(self):
        def take(label,role,name):
            return story.Shot(asset="1234abcd_"+name+".mp4",start=0,end=4,role=role,label=label).model_dump()
        shots=[take("Step 2 use a camera","Proof","two"),take("Why save money?","Hook","first"),
               take("step one","Proof","one"),take("How to start a channel?","Hook","second"),
               take("","Cutaway","camera"),take("Follow me","CTA","end")]
        result=story._sequence(shots,dict(style="tutorial",brief="start a channel"))
        self.assertEqual(result,[shots[i] for i in (3,1,2,0,4,5)])
        self.assertEqual(story._step("स्टेप दो फिर"),2)

    def test_internal_pause(self):
        words=[dict(start=0,end=1,word="First"),dict(start=3,end=4,word="Second")]
        board=dict(assets={"take":dict(words=words,duration=4)},style="tutorial",shots=[])
        shots=story._tighten([story.Shot(asset="take",start=0,end=4).model_dump()],board)
        story.validate_shots(board,shots)
        self.assertEqual([(s["start"],s["end"],s["label"]) for s in shots],[(0,1.24,"First"),(2.84,4,"Second")])
