"""Offline media regressions using generated fixtures and a temporary workspace."""
import hashlib
import json
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
from fastapi.testclient import TestClient

from app import queue
from app.config import settings
from app.main import app
from app.pipeline import render
from app.pipeline.batch_style import batch_changes
from app.pipeline.reframe import get_center_crop
from app.studio import DEMO
from app.voice import NAMES, VOICES


def audio(path):
    result = subprocess.check_output(["ffmpeg","-loglevel","error","-i",str(path),
                                      "-vn","-ac","1","-ar","8000","-f","f32le","pipe:1"])
    return np.frombuffer(result,dtype=np.float32)


class ExportIntegrity(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.enterContext(patch.multiple(settings, STORAGE_DIR=folder.name, GROQ_API_KEY="",
                                         GEMINI_API_KEY="", PEXELS_API_KEY="", DISABLE_PUBLISHING=True))
        self.enterContext(patch.dict(queue.jobs_db,{},clear=True))
        self.src=self.root/"silent.mp4"
        subprocess.run(["ffmpeg","-loglevel","error","-f","lavfi","-i","testsrc2=s=640x360:r=24",
                        "-t","4","-c:v","libx264","-preset","ultrafast",str(self.src)],check=True)
        self.job=dict(job_id="3dd44a28",status="done",progress="Ready",params={"local_only":True,
                      "video_quality":"best","framing":"center"},_source_path=str(self.src),
                      _transcript={"silent":True,"segments":[]},clips=[],source_duration=4)
        self.job_id=self.job["job_id"]
        queue.jobs_db[self.job_id]=self.job
        queue._save_job_to_disk(self.job)
        self.project=self.root/self.job_id
        self.client=TestClient(app)
        self.addCleanup(self.client.close)

    def render(self,src=None,ratio="16:9",mode=None,quality="best",plan=None,**kwargs):
        src=str(src or self.src)
        w,h=map(int,ratio.split(":"))
        layout=get_center_crop(src,target_aspect=w/h)
        layout.update(aspect_ratio=ratio,split_left_x=.15,split_right_x=.85)
        if mode:
            layout[mode]=True
        out=self.root/"preview.mp4"
        render.render_clip(src,0,1.5,layout,"none","",str(out),video_quality=quality,edit_plan=plan,**kwargs)
        return out

    def test_silent_bus_music_sfx_and_mute(self):
        for music,sfx in [(False,True),(True,False),(True,True),(False,False)]:
            with self.subTest(music=music,sfx=sfx):
                plan={"layers":{"sfx":sfx,"music":music},"sfx":[{"at":.6,"type":"pop","volume":.65}]}
                out=self.render(plan=plan,music_preset="studio_lofi",music_volume=.2)
                info=render.probe_media_info(str(out))
                self.assertEqual(info["has_audio"],music or sfx)
                self.assertAlmostEqual(info["duration"],1.5,delta=.05)
                if music or sfx:
                    samples=audio(out)
                    self.assertGreater(np.abs(samples).max(),.001)
                    if not music:
                        self.assertLess(np.abs(samples[:3500]).max(),.0001)
                        self.assertGreater(np.abs(samples[4700:5800]).max(),.01)

    def test_best_quality_and_ratio_layouts(self):
        native=self.render(src=DEMO,ratio="9:16")
        info=render.probe_media_info(str(native))
        self.assertEqual((info["width"],info["height"]),(720,1280))
        for ratio,mode,size in [("16:9","fit",(1280,720)),("4:5","split",(720,900)),
                                ("1:1","screen",(720,720)),("9:16","screen",(720,1280))]:
            with self.subTest(ratio=ratio,mode=mode):
                info=render.probe_media_info(str(self.render(ratio=ratio,quality="720p",mode=mode)))
                self.assertEqual((info["width"],info["height"]),size)

    def test_framing_scenes_with_cut_and_uncertainty(self):
        layout=get_center_crop(str(self.src))
        layout.update(wide_intervals=[[.1,.4],[2,2.3]])
        out=self.root/"scenes.mp4"
        plan={"framing_scenes":[{"start":.4,"end":.9,"mode":"screen","crop_offset_x":.6},
                                {"start":1,"end":1.95,"mode":"split","split_left_x":.1,"split_right_x":.8}]}
        render.render_clip(str(self.src),0,3,layout,"none","",str(out),video_quality="best",
                           keep_segments=[[0,1],[2,3]],edit_plan=plan)
        info=render.probe_media_info(str(out))
        self.assertAlmostEqual(info["duration"],2,delta=.05)
        plan["framing_scenes"][1].update(start=.7,end=1.4)
        with self.assertRaisesRegex(ValueError,"overlap"):
            self.render(plan=plan)

    def test_late_title_preflight(self):
        plan={"layers":{"titles":True},"title_fx":[{"text":"Skip","start":1.3,"behind":False}]}
        with patch.object(render.subprocess,"run",side_effect=AssertionError("Ran encoder before validation")):
            with self.assertRaisesRegex(ValueError,"starts after"):
                self.render(plan=plan,speed=1.5)
        plan["layers"]["titles"]=False
        self.assertTrue(self.render(plan=plan,speed=1.5).is_file())

    def test_batch_locks_preserve_words_and_timing(self):
        plan={"layers":{"titles":True,"music":False},"locks":{"music":True},
              "title_fx":[{"start":1,"text":"Do not invest","seconds":2,"color":"#ededed"}]}
        clip={"edit_plan":plan,"speed":1,"start":0,"end":4,"keep_segments":[[0,4]]}
        request={"batch_fields":["titles","music","speed"],"speed":2,"music_preset":"studio_lofi",
                 "edit_plan":{"layers":{"titles":True,"music":True},
                              "title_fx":[{"text":"Wrong words","color":"#ccddff"}]}}
        changes=batch_changes(clip,request,[])
        self.assertNotIn("music_preset",changes)
        out=changes["edit_plan"]
        self.assertFalse(out["layers"]["music"])
        self.assertEqual(out["title_fx"][0],{"text":"Do not invest","color":"#ccddff","start":.5,"seconds":1})
        self.assertEqual(plan["title_fx"][0]["start"],1)

    def test_interrupted_batch_manifest_and_handoff(self):
        for i in (1,2,3):
            path=self.project/f"clip_{i}.mp4"
            path.write_bytes(b"old")
            path.with_suffix(".srt").write_text("old",encoding="utf8")
            self.job["clips"].append(dict(start=0,end=3,clip_index=i,filepath=str(path),srt_url="srt",
                keep_segments=[[0,1],[2,3]],speed=1,edit_plan={"layers":{}},title="Cut & <Review>"))
        queue._refresh_archive(self.job)
        path=self.project/f"all_clips_{self.job_id}.zip"
        for fail in (1,2,3):
            def fake(job,candidate,index):
                if index==fail:
                    raise RuntimeError("forced failure")
                file=Path(candidate["filepath"])
                file.write_bytes(f"new {index} {fail}".encode())
                file.with_suffix(".srt").write_bytes(b"updated subs")
                return candidate

            with self.subTest(fail=fail),patch.object(queue,"_render_candidate",side_effect=fake):
                with self.assertRaisesRegex(RuntimeError,"forced failure"):
                    queue.re_render_all_clips(self.job_id,speed=1.25)
                self.assertEqual(self.job["batch_results"][fail-1]["status"],"failed")
                with ZipFile(path) as z:
                    entries=json.loads(z.read("manifest.json"))["clips"]
                    for entry in entries:
                        for filename,digest in entry["sha256"].items():
                            self.assertEqual((self.project/filename).read_bytes(),z.read(filename))
                            self.assertEqual(hashlib.sha256(z.read(filename)).hexdigest(),digest)
                        xml=z.read(entry["timeline"])
                        self.assertNotIn(str(self.root).encode(),xml)
                        self.assertEqual(len(ET.fromstring(xml).findall(".//asset-clip")),2)
                self.assertEqual(self.client.get(f"/api/jobs/{self.job_id}/download-all").status_code,200)
        with patch.object(queue,"_create_zip_archive",side_effect=OSError("locked ZIP")):
            with self.assertRaisesRegex(OSError,"locked ZIP"):
                queue.re_render_all_clips(self.job_id,batch_fields=["music"])
        self.assertEqual(self.client.get(f"/api/jobs/{self.job_id}/download-all").status_code,409)

    @unittest.skipUnless(all((VOICES/(n+".onnx")).is_file() for n in NAMES.values()),"Requires local Piper voices")
    def test_dub_from_clean_source(self):
        plan={"layers":{"music":True,"sfx":True,"titles":True,"captions":True},
              "sfx":[{"at":.2,"type":"pop","volume":.45}],
              "title_fx":[{"text":"Original words","start":0,"seconds":3,"behind":False}]}
        candidate=dict(start=0,end=4,clip_index=1,aspect_ratio="16:9",edit_plan=plan,
                       music_preset="studio_lofi",music_volume=.23)
        clip=queue._render_candidate(self.job,candidate,1)
        self.job["clips"]=[clip]
        previous=Path(clip["filepath"]).read_bytes()
        path=f"/api/projects/{self.job_id}/1"
        self.assertTrue(self.client.get(path+"/dub-lines").json()["can_recompose"])
        body={"language":"en","lines":[{"start":.5,"end":1.8,"text":"One."},
                                       {"start":2,"end":3.8,"text":"Two.","speaker":"B"}]}
        result=self.client.post(path+"/dub",json=body)
        self.assertEqual(result.status_code,200,result.text)
        data=result.json()
        self.assertIsNone(data["warning"])
        subt=self.client.get(data["srt_url"]).text
        self.assertIn("One.",subt)
        self.assertIn("Two.",subt)
        self.assertIn("00:00:02,000",subt)
        dubbed=self.project/"history"/data["url"].split("/")[-1]
        self.assertAlmostEqual(render.probe_media_info(str(dubbed))["duration"],4,delta=.05)
        self.assertGreater(np.abs(audio(dubbed)[1500:2600]).max(),.01)
        self.assertEqual(self.client.get(data["url"]).status_code,200)
        clean=self.client.post(path+"/clean")
        self.assertEqual(clean.status_code,200,clean.text)
        self.assertEqual(Path(clip["filepath"]).read_bytes(),previous)
        body["lines"][1]["start"]=1.
        self.assertEqual(self.client.post(path+"/dub",json=body).status_code,422)
