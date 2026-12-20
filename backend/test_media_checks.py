"""Local checks for C25, C26, C30 and C42. No job queue or accounts required."""
import csv
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

import cv2
import numpy as np

from app.config import settings  # Adds the local FFmpeg directory to PATH.
from app.pipeline import handoff, reframe, render, visual_search


def frame_at(path, seconds):
    cap = cv2.VideoCapture(str(path))
    try:
        cap.set(cv2.CAP_PROP_POS_MSEC, seconds*1000)
        ok, frame = cap.read()
        if not ok:
            raise AssertionError("Missing test frame")
        return frame
    finally:
        cap.release()


def fixture(path, frames):
    h,w = frames[0].shape[:2]
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (w,h))
    try:
        for frame in frames:
            writer.write(frame)
    finally:
        writer.release()


class MediaChecks(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(settings,"STORAGE_DIR",str(self.folder)))
        self.source = self.folder/"source.mp4"

    def test_turns_cross_talk_listener_motion_and_off_camera(self):
        # Labels A and B refer to the two measured face tracks within one shot.
        left = dict(x=30,weight=3.,moving=2,score=8,last=0)
        right = dict(x=145,weight=4.,moving=0,score=0,last=0)
        speakers = {}
        def choose(labels, visible=(left,right)):
            return reframe._speaker_choice(visible,left,right,labels,speakers,0,True)
        self.assertEqual(choose({"A"}),(left,False))
        right.update(score=22,moving=3)
        self.assertEqual(choose({"A"}),(left,False))  # listener laughs
        self.assertTrue(choose({"A","B"})[1])
        self.assertTrue(choose({"A"},[right])[1])  # A off camera
        self.assertEqual(choose({"B"}),(right,False))
        self.assertEqual(choose({"A"}),(left,False))
        self.assertTrue(choose({"A"},[])[1])
        left.update(weight=.2)
        self.assertTrue(choose({"A"})[1])

    def test_labelled_speaker_turns_and_visibility(self):
        from measure_speakers import benchmark
        boxes={"A":[60,60,48,48],"B":[290,60,48,48]}
        labels=[dict(start=i*2,end=(i+1)*2,speaker=s,faces=boxes) for i,s in enumerate("ABA")]
        frames=[]
        for i in range(60):
            image=np.full((220,400,3),85,np.uint8)
            for key,(x,y,w,h) in boxes.items():
                image[y:y+h,x:x+w]=145
                if key==labels[i//20]["speaker"] and i//2%2:
                    image[y+29:y+42,x+11:x+37]=8
            frames.append(image)
        fixture(self.source,frames)
        with patch.object(reframe.cv2,"CascadeClassifier") as classifier:
            face=classifier.return_value
            face.empty.return_value=False
            face.detectMultiScale3.return_value=(list(boxes.values()),[],[5.,5.])
            metrics=benchmark(self.source,labels)
        self.assertEqual(metrics["wrong_person_seconds"],0,metrics)
        self.assertEqual(metrics["visible_percent"],100,metrics)
        self.assertEqual(metrics["switches_per_minute"],20,metrics)
        self.assertLess(metrics["wide_seconds"],3,metrics)

    def test_vertical_tracking_and_cut_reset_in_encoded_video(self):
        top = np.zeros((400,200,3),np.uint8)
        bottom = np.full_like(top,160)
        top[25:73,76:124] = (0,0,255)
        bottom[310:358,76:124] = (0,255,0)
        fixture(self.source,[top]*10+[bottom]*10)
        with patch.object(reframe.cv2,"CascadeClassifier") as classifier:
            face = classifier.return_value
            face.empty.return_value = False
            face.detectMultiScale3.side_effect = [
                ([(76,y,48,48)],[],[4.]) for y in [25]*5+[310]*5]
            layout = reframe.compute_smart_reframe_path(str(self.source),0,2,16/9,active_speaker=True)
        self.assertEqual(layout["path"][0]["crop_y"],0)
        self.assertGreater(layout["path"][5]["crop_y"],240)
        self.assertFalse(layout["wide_intervals"])
        out = self.folder/"horizontal.mp4"
        layout["aspect_ratio"] = "16:9"
        render.render_clip(str(self.source),0,2,layout,"none","",str(out),video_quality="best")
        for when,channel in [(.5,2),(1.5,1)]:
            frame = frame_at(out,when)
            self.assertGreater(frame[56,100,channel],210)
        # Real Haar on the same non-face footage should use the safe wide fallback.
        result = reframe.compute_smart_reframe_path(str(self.source),0,2,16/9,True)
        self.assertEqual(result["wide_intervals"],[[0,2]])

    def test_asymmetric_split_and_slide_corners_all_ratios(self):
        # Both pins lie to the left of centre. A fixed half-frame crop misses B.
        slide = np.zeros((360,640,3),np.uint8)
        slide[150:210,64:128] = (0,0,255)
        slide[150:210,238:300] = (0,255,0)
        for x in [0,600]:
            for y in [0,320]:
                slide[y:y+40,x:x+40] = (255,0,0)
        fixture(self.source,[slide]*20)
        plan = {"framing_scenes":[dict(start=0,end=1,mode="split",split_left_x=.15,split_right_x=.42),
                                  dict(start=1,end=2,mode="screen",crop_offset_x=.42)]}
        for ratio in ["9:16","4:5","1:1","16:9"]:
            with self.subTest(ratio=ratio):
                out = self.folder/(ratio.replace(":","-")+".mp4")
                w,h = map(int,ratio.split(":"))
                layout = reframe.get_center_crop(str(self.source),w/h)
                layout["aspect_ratio"] = ratio
                render.render_clip(str(self.source),0,2,layout,"none","",str(out),
                                   video_quality="best",edit_plan=plan)
                axis = 0 if h>w else 1
                first,second = np.array_split(frame_at(out,.5),2,axis=axis)
                for frame,channel in [(first,2),(second,1)]:
                    y,x = frame.shape[:2]
                    self.assertGreater(frame[y//2,x//2,channel],200)
                frame = frame_at(out,1.5)
                split_at = int(frame.shape[axis]*.66)//2*2
                screen,guest = np.split(frame,[split_at],axis=axis)
                mask = (screen[:,:,0]>170).astype(np.uint8)
                self.assertEqual(cv2.connectedComponents(mask)[0]-1,4)
                y,x = guest.shape[:2]
                self.assertGreater(guest[y//2,x//2,1],200)

    def test_silent_motocycle_reveal_evidence_and_saved_label(self):
        asset = Path(__file__).parent/"assets/broll/motorcycle_road_bike_motorbike.mp4"
        frame = frame_at(asset,.75)
        fixture(self.source,[np.zeros_like(frame)]*10+[frame]*20)
        self.assertFalse(render.probe_media_info(str(self.source))["has_audio"])
        hits = visual_search.visual_shorts(self.source,"visual: motorcycle reveal",1,1,3,self.folder)
        self.assertEqual(len(hits),1)
        hit = hits[0]
        self.assertEqual(hit["hook_text"],"")
        evidence = hit["evidence"]
        self.assertEqual(evidence["quote"],"")
        self.assertGreater(evidence["objects"]["motorcycle"],.4)
        self.assertTrue(1 <= evidence["at"] < 3)
        with patch.object(visual_search,"_project",return_value=(self.source,self.folder)):
            result = visual_search.discover("fixture",visual_search.Query(text="बाइक"))
            self.assertEqual(result["count"],1)
            item = result["items"][0]
            self.assertEqual(item["at"],evidence["at"])
            image = cv2.imdecode(np.frombuffer(visual_search.still("fixture",item["id"]).body,np.uint8),1)
            self.assertGreater(image.std(),15)
            visual_search.save_tag("fixture",item["id"],visual_search.Tag(label="Launch"))
            self.assertEqual(visual_search.discover("fixture",visual_search.Query(text="launch"))["count"],1)
            self.assertEqual(visual_search.discover("fixture",visual_search.Query(text="giraffe"))["count"],0)

    def test_reopen_retimed_edit_with_cross_cut_caption(self):
        fixture(self.source,[np.zeros((90,160,3),np.uint8)]*20)
        self.source.with_suffix(".srt").write_text(
            "1\n00:00:00,500 --> 00:00:01,250\nनमस्ते & hello\n\n",encoding="utf8")
        clip = dict(filepath=str(self.source),speed=2,keep_segments=[[1,3],[6,8]],output_fps="10/1")
        info = dict(frame_rate="30000/1001",duration=9)
        path = self.folder/"editor.zip"
        with zipfile.ZipFile(path,"w") as out:
            record = handoff.add_media(out,clip,info,"Original #1.mov")
        with zipfile.ZipFile(path) as z:
            doc = ET.fromstring(z.read(record["timeline"]))
            rows = list(csv.DictReader(z.read("timeline/source.csv").decode().splitlines()))
        self.assertIn("Original #1.mov",record["relink"])
        self.assertEqual(doc.find(".//media-rep").get("src"),"file:///RELINK/Original%20%231.mov")
        self.assertEqual([f.get("frameDuration") for f in doc.findall(".//format")],["1001/30000s","1/10s"])
        self.assertEqual(doc.find(".//sequence").get("duration"),"2s")
        def seconds(node,key):
            return Fraction(node.get(key)[:-1])
        captions = []
        for cut,row in zip(doc.findall(".//asset-clip"),rows,strict=True):
            points = cut.findall("timeMap/timept")
            self.assertEqual(seconds(points[0],"value")*Fraction(30000,1001),int(row["Source in frame"]))
            self.assertEqual(seconds(points[1],"value")*Fraction(30000,1001),int(row["Source out frame"]))
            self.assertEqual(seconds(cut,"offset")*10,int(row["Output in frame"]))
            cue = cut.find("caption")
            self.assertEqual(cue.findtext("text/text-style"),"नमस्ते & hello")
            at = seconds(cut,"offset")+seconds(cue,"offset")-seconds(cut,"start")
            captions.append((at,at+seconds(cue,"duration")))
        self.assertEqual(captions,[(Fraction(1,2),1),(1,Fraction(6,5))])
