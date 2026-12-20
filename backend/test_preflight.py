from unittest import TestCase
from copy import deepcopy
from app.pipeline.preflight import preflight


class PreflightTests(TestCase):
    def setUp(self):
        self.clip=dict(keep_segments=[[0,2],[6,10]],speed=2,duration=3,edit_plan={"layers":{"titles":True}})
        self.segments=[dict(start=0,end=9,text="One two three",words=[
            dict(start=1,end=2.2,word="One"),dict(start=4,end=5,word="two",probability=.12),
            dict(start=7,end=8,word="three",probability=.2)])]

    def test_retime_and_exclude_trimmed_words(self):
        original=deepcopy(self.clip)
        report=preflight(self.clip,self.segments)
        self.assertEqual(self.clip,original)
        issues={x["code"]:x for x in report["issues"]}
        self.assertEqual(issues["mid_word"]["at"],1)
        self.assertEqual(issues["confidence"]["at"],1.5)
        self.assertEqual(issues["confidence"]["count"],1)

    def test_overlap_and_disabled(self):
        plan=self.clip["edit_plan"]
        plan["title_fx"]=[dict(start=1,seconds=1,position=50),dict(start=1.2,seconds=.5,position=55)]
        plan["layers"]["broll"]=True
        plan["broll"]=[dict(start=2,end=4)]
        self.clip["custom_subtitle_style"]={"position":"center"}
        self.clip["custom_captions"]=[dict(start=6,end=8,text="Hello"),dict(start=7,end=9,text="World")]
        report=preflight(self.clip,self.segments)
        self.assertEqual({x["code"] for x in report["issues"]},{"mid_word","overlap","caption_lane","graphics"})
        plan["layers"].update(titles=False,captions=False)
        self.assertEqual([x["code"] for x in preflight(self.clip,self.segments)["issues"]],["mid_word"])

    def test_flash_and_cutaway(self):
        self.clip["keep_segments"]=[[0,.5],[6,10]]
        self.clip["duration"]=2.25
        self.clip["edit_plan"].update(layers={"broll":True},broll=[dict(start=2,end=4)],
            title_fx=[dict(start=1.2,seconds=.5,position=15)])
        result=preflight(self.clip,[])
        self.assertEqual([(x["code"],x["at"]) for x in result["issues"]],[("flash",0),("cutaway",1.2)])

    def test_silent(self):
        self.assertEqual(preflight(self.clip,[])["issues"],[])
