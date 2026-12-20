"""Offline director checks. No real accounts, uploads or publication."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import numpy as np

from app.main import app, submit_job, JobCreateRequest
from app import queue
from app.config import settings
from app.pipeline.title_fx import TitleFX, ff, ROOT
from app.pipeline.spatial import camera_pose, track
from app.pipeline.beats import BED, beat_grid, sync
from app.pipeline.story_cut import story, title_layers
from app.pipeline.render import probe_media_info


class DirectorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for key in ('GROQ_API_KEY','GEMINI_API_KEY','PEXELS_API_KEY','STORAGE_DIR'):
            context = patch.object(settings,key,tmp.name if key=='STORAGE_DIR' else '')
            context.start()
            self.addCleanup(context.stop)

    def test_pose_and_beats(self):
        self.assertGreater(camera_pose(np.array([[1.,0.,9.],[0.,1.,0.],[0.,0.,1.]]))[0],6)
        self.assertLess(np.abs(camera_pose(np.eye(3))).max(),.1)
        grid = beat_grid(str(BED),8)
        self.assertGreater(len(grid),3)
        plan = {"zooms":[dict(start=grid[0]+.07,end=1.8)],"layers":{"zooms":True}}
        sync(plan,str(BED),1,6)
        self.assertAlmostEqual(plan["zooms"][0]["start"],grid[0],places=2)

    def test_story(self):
        lines = [dict(start=2*i,end=2*i+1.8,text=t) for i,t in enumerate([
            "How do you cut this video?", "First make a copy.", "First make a copy.", "Now trim.",
            "The result is a new cut."])]
        cuts, arc = story(lines,0,10,"auto")
        self.assertEqual(arc["removed_lines"],1)
        self.assertTrue(cuts)
        self.assertEqual(arc["payoff"],lines[-1]["text"])
        self.assertEqual(title_layers([TitleFX(text="SAMPLE",auto_text=True).model_dump()],[],[(0,3)],1),[])

    def test_preview_sound_and_faces(self):
        client = TestClient(app)
        resp = client.post('/api/title-preview',json={
            'title_fx':[dict(text="HELLO",face_safe=True,position=35,spatial=True,seconds=2)],
            'music_file':'studio_lofi','beat_sync':True})
        self.assertEqual(resp.status_code,200,resp.text[:140] if resp.status_code!=200 else "")
        path=self.folder/"preview.mp4"
        path.write_bytes(resp.content)
        self.assertTrue(probe_media_info(str(path))["has_audio"])
        adjusted,_ = track(path,TitleFX(text="HELLO",face_safe=True,position=35),True)
        self.assertLess(adjusted.position,26)

    def test_long_to_shorts(self):
        path=self.folder/"raw.mp4"
        ff(["-f","lavfi","-i","testsrc2=size=180x320:rate=8:duration=96",
            "-f","lavfi","-i","sine=duration=96","-c:a","aac","-c:v","libx264","-preset","ultrafast",str(path)])
        lines = []
        for i,title in enumerate(["How can typing improve your code?", "Why use a camera for lessons?"]):
            for j,text in enumerate([title,"Try this practical method before you start.","The result is 10 times better."]):
                start=i*50+j*3
                terms=text.split()
                words=[dict(start=start+k*.32,end=start+(k+1)*.32,word=t) for k,t in enumerate(terms)]
                lines.append(dict(start=start,end=start+2.85,text=text,words=words))
        data=JobCreateRequest(url=str(path),auto_edit=True,smart_edit=True,detect_length=True,story_edit=True,
            clip_count=2,min_len=7,max_len=16,auto_reframe=False,video_quality="720p",broll_intensity="balanced",
            music_file="studio_lofi",beat_sync=True,auto_clean_audio=False,
            title_fx=[dict(text="PLACEHOLDER",behind=False,face_safe=True,spatial=True,auto_text=True)])
        with patch.object(queue.executor,"submit"):
            job_id=submit_job(data)["job_id"]
        self.addCleanup(queue.jobs_db.pop,job_id,None)
        with patch.object(queue,"transcribe_audio",return_value={"segments":lines,"duration":96}):
            queue.process_job_pipeline(job_id)
        job=queue.jobs_db[job_id]
        self.assertEqual(job["status"],"done",job["error"])
        self.assertEqual(len(job["clips"]),2)
        self.assertTrue(any(c["edit_plan"]["broll"] for c in job["clips"]))
        for clip in job["clips"]:
            info=probe_media_info(clip["filepath"])
            self.assertTrue(info["has_audio"])
            self.assertTrue(7<=info["duration"]<=16)
            self.assertNotEqual(clip["edit_plan"]["title_fx"][0]["text"],"PLACEHOLDER")
            self.assertGreater(clip["edit_plan"]["beat_count"],0)


if __name__=="__main__":
    unittest.main()
