import io
import unittest
import cv2
import numpy as np
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.reference import router
from app.pipeline.reference_cut import arrange, readable
from app.pipeline.title_fx import TitleFX
from app.pipeline.director_art import artwork


class TestReference(unittest.TestCase):
    def setUp(self):
        self.style=dict(accent="#ff5555",background="#fafafa",pace=2.4,energy=.5,
                        type_position="upper",family="paper",samples=24,contrast="light",cuts=3)
        self.plan=dict(layers={"titles":True},title_fx=[
            dict(TitleFX(text="Cost",editorial=True,motif="finance",auto_text=True).model_dump())])
        self.report=dict(scenes=[
            dict(start=0,end=3,role="hook",applied=["Opening collage"]),
            dict(start=4,end=5,role="reveal",phrase="Two years",applied=[])])

    def test_still_and_invalid_content(self):
        app=FastAPI()
        app.include_router(router)
        client=TestClient(app)
        frame=np.full((300,200,3),240,np.uint8)
        frame[40:80,10:180]=(30,30,192)
        data=cv2.imencode(".jpg",frame)[1].tobytes()
        def upload(name,content):
            return client.post("/api/reference-style",files={"file":(name,io.BytesIO(content))})
        self.assertEqual(upload("still.jpg",data).json()["samples"],1)
        self.assertEqual(upload("bad.mp4",data).status_code,422)
        self.assertEqual(upload("bad.exe",data).status_code,422)

    def test_rhythm_and_ending(self):
        arrange(self.plan,self.report,self.style,5,1)
        first,last=map(TitleFX.model_validate,self.plan["title_fx"])
        self.assertEqual(first.layout,"right")
        self.assertTrue(artwork(first))
        self.assertEqual(first.seconds,1.872)
        self.assertEqual(last.text,"Two years")
        self.assertLessEqual(last.start+last.seconds,5)
        self.assertNotEqual(readable("#FFFFFF","#FFFFFF"),"#FFFFFF")

    def test_protected_titles(self):
        for config in ({"locks":{"titles":True}},{"design":{"reduced":True}},{"layers":{"titles":False}}):
            plan=dict(self.plan,**config)
            before=repr(plan)
            arrange(plan,self.report,self.style,5,1)
            self.assertEqual(before,repr(plan))

    def test_leave_room_for_end_card_and_screen(self):
        for block in ("handle","screen"):
            self.setUp()
            if block=="handle":
                self.plan["design"]={"handle":"@creator"}
            else:
                self.report["scenes"][-1]["visual"]={"kind":"screen"}
            arrange(self.plan,self.report,self.style,5,1)
            self.assertEqual(len(self.plan["title_fx"]),1)

    def test_manual_and_cutaway(self):
        self.plan["title_fx"][0]["auto_text"]=False
        self.plan["broll"]=[dict(start=8,end=10)]
        before=repr(self.plan)
        arrange(self.plan,self.report,self.style,5,2)
        self.assertEqual(before,repr(self.plan))
