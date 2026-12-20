"""Local creator acceptance tests, using temporary storage and no external processors."""
from copy import deepcopy
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch
import wave
import zipfile

import cv2
import numpy as np
from fastapi.testclient import TestClient

from app import queue
from app.config import settings
from app.main import app, submit_job, JobCreateRequest
from app.assistant import design, templates
from app.pipeline import broll, story_cut
from app.pipeline.batch_style import batch_changes
from app.pipeline.pack_motion import selected_time, plan_pack, Pack
from app.pipeline.title_fx import ff
from app.voice import installed, narrate_cues, _path

ROOT=Path(__file__).resolve().parent


def wait_for(jid,final):
    for _ in range(480):
        job=queue.get_job(jid)
        if job["status"] in {final,"error","cancelled"}:
            return job
        time.sleep(.25)
    raise AssertionError("The job did not finish")


class PackFlow(unittest.TestCase):
    def test_story_drives_gallery_and_payoff_after_trim_and_speed(self):
        def line(start,text):
            words=[dict(word=w,start=start+i*.4,end=start+i*.4+.35)
                   for i,w in enumerate(text.split())]
            return dict(start=start,end=words[-1]["end"],text=text,words=words)
        speech=[line(0,"Welcome back."),line(5,"Try deleted."),
                line(16,"For example soft light."),line(24,"Never promise profit."),
                line(32,"Finally movement.")]
        def plan(**kw):
            return plan_pack(Pack(id="sky",**kw),speech,[(0,4),(10,46)],2)
        result=plan()
        self.assertEqual((result["insert_role"],result["text"],result["at"]),("example","soft light",5.6))
        self.assertEqual((result["accent_role"],result["accent_word"],result["accent_at"]),("reveal","movement",13.2))
        manual=plan(at=3.4,headline="Handpicked",accent_text="Manual")
        self.assertEqual((manual["at"],manual["text"],manual["accent_word"]),(3.4,"Handpicked","Manual"))
        self.assertNotIn("insert_role",manual)

    def test_identical_gallery_uses_one_portrait_unless_assets_supplied(self):
        from PIL import Image
        from app.pipeline.pack_motion import graphics, repeated_shot
        frames=[Image.new("RGB",(100,120),color) for color in ("red","blue","yellow")]
        self.assertFalse(repeated_shot(frames))
        with patch("app.pipeline.pack_motion.frame_at",return_value=frames[0]):
            layers=list(graphics(dict(id="sky",at=3,text="Hello"),None,12))
            self.assertEqual(len(layers),4) # paper, heading, orbit, one portrait

    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        config=patch.multiple(settings,STORAGE_DIR=temp.name,DISABLE_PUBLISHING=True,
            GROQ_API_KEY="",GEMINI_API_KEY="",PEXELS_API_KEY="")
        config.start()
        self.addCleanup(config.stop)

    def test_c15_c20_fallback_for_all_packs_and_invalid_time(self):
        with patch("app.workspace.depth_ready",return_value=False),patch("app.main.create_job",return_value="01234567") as create:
            for item in templates():
                _,layers=design(item["id"])
                layers[0]["background"]="blur"
                submit_job(JobCreateRequest(url="demo:creator",edit_pack={"id":item["id"]},title_fx=layers))
                request=create.call_args.args[0]
                self.assertTrue(request["depth_fallback"])
                self.assertTrue(all(not t["behind"] and t["background"]=="original" for t in request["title_fx"]))
        with self.assertRaisesRegex(ValueError,"inside"):
            plan_pack(Pack(id="sky",at=2),[],[[8,12]],2)
        self.assertAlmostEqual(selected_time([(15,16),(50,54)],.5),51.5)

    def test_timed_words_choose_studio_and_movement_and_skip_warnings(self):
        words=[(4.2,"In"),(4.3,"the"),(4.5,"studio,"),(5.8,"one"),(6.2,"soft"),(6.5,"light"),(6.8,"side."),
               (9,"Never"),(9.2,"practice."),(11.2,"little"),(11.6,"movement.")]
        segments=[dict(words=[dict(start=t,word=w) for t,w in words])]
        result=plan_pack(Pack(id="sky"),segments,[[0,17]],1)
        self.assertIn(result["text"],("studio","soft light"))
        self.assertEqual(result["accent_word"],"movement")
        self.assertAlmostEqual(result["accent_at"],11.6)
        result=plan_pack(Pack(id="comment"),segments,[[8,10]],1)
        self.assertNotIn("practice",result["text"])
        self.assertNotIn("accent_word",result)

    def test_c21_c22_actual_silent_edit_then_muted_export_unmodified_or_changed(self):
        src=self.folder/"uploaded_videos"/"cccccccc_pic.mp4"
        src.parent.mkdir()
        ff(["-f","lavfi","-i","testsrc2=size=270x480:rate=24:duration=5","-an","-c:v","libx264",str(src)])
        _,titles=design("sky")
        with patch("app.workspace.depth_ready",return_value=False):
            jid=submit_job(JobCreateRequest(url=str(src),local_only=True,smart_edit=True,auto_edit=True,
                edit_pack={"id":"sky","headline":"Your day","handle":"@studio","assets":[src.name]},
                title_fx=titles,review_before_render=True,video_quality="best",music_file="studio_lofi",
                framing="center",auto_reframe=False))["job_id"]
        job=wait_for(jid,"awaiting_review")
        self.assertEqual(job["status"],"awaiting_review",job.get("error"))
        cand=job["review_candidates"][0]
        self.assertTrue(cand.get("rendered_clip_url"),job.get("notice"))
        self.assertEqual(cand["edit_plan"]["title_fx"][0]["text"],"Your day")
        output=self.folder/jid/"clip_1.mp4"
        def frame():
            video=cv2.VideoCapture(str(output))
            video.set(cv2.CAP_PROP_POS_MSEC,2750)
            ok,im=video.read()
            video.release()
            self.assertTrue(ok)
            return im
        original=frame()
        stamp=output.stat().st_mtime_ns
        queue.start_reviewed_render(jid,[deepcopy(cand)])
        job=wait_for(jid,"done")
        self.assertEqual(job["status"],"done",job.get("error"))
        self.assertEqual(stamp,output.stat().st_mtime_ns)
        edited=deepcopy(job["review_candidates"][0])
        edited["edit_plan"]["design"].update(id="crimson",headline="City diary",edited=True)
        edited["edit_plan"]["layers"]["music"]=False
        queue.start_reviewed_render(jid,[edited])
        job=wait_for(jid,"done")
        self.assertEqual(job["status"],"done",job.get("error"))
        self.assertGreater(float(cv2.absdiff(original,frame()).mean()),30)
        self.assertGreater(output.stat().st_mtime_ns,stamp)
        clip=queue.re_render_clip(jid,1,music_preset=job["clips"][0]["music_preset"])
        self.assertFalse(clip["edit_plan"]["layers"]["music"])
        with zipfile.ZipFile(next(output.parent.glob("*.zip"))) as archive:
            self.assertIn(output.read_bytes(),[archive.read(n) for n in archive.namelist() if n.endswith(".mp4")])

    def test_c23_batch_graphic_does_not_copy_private_text_or_asset(self):
        clip=dict(speed=1,keep_segments=[[8,17]],edit_plan=dict(locks={"music":True},
                title_fx=[dict(text="Mine",start=.6,seconds=2)],layers={"music":False,"captions":False}))
        template=dict(layers=dict(titles=True,music=True,captions=True),title_fx=[dict(text="Other",color="#ABC000")],
                      design=dict(id="evergreen",headline="Private",assets=["not_mine.mp4"],keyword="Private"))
        changes=batch_changes(clip,dict(batch_fields=["titles","music"],edit_plan=template,
                                           music_preset="studio_lofi",subtitle_style="other"),[])
        plan=changes["edit_plan"]
        self.assertNotIn("subtitle_style",changes)
        self.assertNotIn("music_preset",changes)
        self.assertFalse(plan["layers"]["music"] or plan["layers"]["captions"])
        self.assertEqual((plan["design"]["assets"],plan["design"]["keyword"]),([],""))
        self.assertEqual(plan["title_fx"][0],dict(text="Mine",start=.6,seconds=2,color="#ABC000"))

    def test_batch_duration_matrix(self):
        for length,text in [(4,"short"),(17,"medium"),(48,"long")]:
            ranges=[[2,4],[8,8+length-2]]
            clip=dict(speed=1,keep_segments=ranges,edit_plan=dict(locks={"music":True},layers={"music":False},
                      keep_segments=ranges,title_fx=[dict(text=text,start=1,seconds=1.2)]))
            req=dict(batch_fields=["titles","music","speed"],speed=1.5,music_preset="studio_lofi",
                     edit_plan=dict(layers=dict(music=True,titles=True),design=dict(id="sky"),
                                    title_fx=[dict(text="Other",start=0,color="#AB22FF")]))
            changes=batch_changes(clip,req,[])
            plan=changes["edit_plan"]
            self.assertEqual(plan["keep_segments"],ranges)
            self.assertAlmostEqual(plan["design"]["duration"],length/1.5,places=3)
            self.assertFalse(plan["layers"]["music"])
            self.assertEqual(plan["title_fx"][0]["text"],text)
            self.assertAlmostEqual(plan["title_fx"][0]["start"],1/1.5,places=3)

    def test_c24_credit_match_and_withdraw(self):
        path=self.folder/"broll_cache"/("a"*32+".mp4")
        path.parent.mkdir()
        shutil.copyfile(ROOT/"assets/broll/sunset_sun_sunlight_evening.mp4",path)
        segments=[dict(start=1,end=4,text="abha सुबह")]
        client=TestClient(app)
        self.addCleanup(client.close)
        endpoint="/api/broll-catalog"
        tags=dict(filename=path.name,credit="Licensed collection",tags="abha सुबह")
        self.assertFalse(broll.local_queries(segments,0,5,3))
        self.assertEqual(client.post(endpoint,json=tags).status_code,200)
        self.assertEqual(broll.local_queries(segments,0,5,3)[0]["local"]["credit"],tags["credit"])
        self.assertEqual(client.delete(endpoint,params={"filename":path.name}).status_code,200)
        self.assertFalse(broll.local_queries(segments,0,5,3))
        self.assertTrue(path.exists())
        for term in ("cameras","कैमरे","camera"):
            result=broll.local_queries([dict(start=1,end=2,text=term)],0,5,1)
            self.assertIn("camera",result[0]["query"])

    def test_c28_semantic_overlap_and_atomic_fallback(self):
        lines=list(range(101))
        with patch.object(settings,"GROQ_API_KEY","unit-test"),patch.object(story_cut,"is_local",return_value=False),patch.object(story_cut,"_semantic_chunk") as chunk:
            for length,calls in [(2,0),(3,1),(85,1),(86,2)]:
                chunk.reset_mock()
                chunk.return_value={"drop":[]}
                item=story_cut.semantic_plan(lines[:length],"groq")
                self.assertEqual(item["method"],"semantic" if calls else "local")
                self.assertEqual(chunk.call_count,calls)
            first=dict(drop=[2,79,80,777],hook=1)
            chunk.side_effect=[first,dict(drop=[0,9],payoff=21)]
            result=story_cut.semantic_plan(lines,"groq")
            self.assertEqual(result["drop"],[2,79,88])
            self.assertEqual((result["hook"],result["payoff"]),(1,100))
            chunk.side_effect=[first,None]
            result=story_cut.semantic_plan(lines,"groq")
            self.assertTrue(result["fallback_reason"])
            self.assertEqual(result["drop"],[])

    def test_c29_distinct_local_voice_models(self):
        for lang,phrase in (("hi","आज हम एक नया वीडियो बना रहे हैं।"),("en","Watch the light change.")):
            if not all(installed(lang,s) for s in "AB"):
                self.skipTest("Optional local voice models missing.")
            self.assertNotEqual(_path(lang,"A"),_path(lang,"B"))
            sounds=[]
            for speaker in "AB":
                path=self.folder/(lang+speaker+".wav")
                a,b=narrate_cues([phrase,phrase],lang,path,speaker)
                self.assertTrue(.1<a<b)
                with wave.open(str(path)) as w:
                    self.assertAlmostEqual(b,w.getnframes()/w.getframerate())
                    sounds.append(w.readframes(w.getnframes()))
            self.assertNotEqual(*sounds)
