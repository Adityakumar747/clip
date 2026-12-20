from unittest import TestCase
from unittest.mock import patch
from app.pipeline.creative import apply_direction
from app.pipeline.title_fx import TitleFX, script

class FrameDecisions(TestCase):
    def setUp(self):
        self.plan = dict(layers=dict(titles=True,broll=True,sfx=True,zooms=True),
                         controls=dict(broll_intensity="balanced",sfx_intensity="light"),
                         title_fx=[dict(start=0,seconds=2,text="Creator")],
                         design=dict(id="saffron",cards=False),
                         zooms=[dict(start=5,end=6)],broll=[],sfx=[])
        self.segments = [dict(text="पहले",start=0,end=4),dict(text="बोर्डिंग स्कूल",start=4,end=8)]

    def run_edit(self,kind):
        observation = dict(kind=kind,face_box=[.4,.25,.2,.3] if kind=="speaker" else None,
                           source_times=[5],objects=["books"])
        with patch("app.pipeline.director_vision.analyze",return_value=[{},observation]), \
             patch("app.pipeline.creative_brain.local_llm.configured",return_value=False), \
             patch("app.pipeline.creative.Path.is_file",return_value=True):
            return apply_direction(self.plan,self.segments,[(0,8)],1,True,source="asset")

    def test_keep_motion_and_screen_content(self):
        for kind in ("screen","action"):
            result=self.run_edit(kind)
            self.assertEqual(result["title_fx"],self.plan["title_fx"])
            self.assertEqual(result["broll"],[])
            self.assertEqual(result["zooms"],[])

    def test_live_portrait(self):
        result=self.run_edit("speaker")
        cue = TitleFX.model_validate(result["title_fx"][-1])
        self.assertEqual(cue.motif,"study")
        self.assertIn("बोर्डिंग स्कूल",script(cue))
        self.assertGreater(script(cue).count("Dialogue:"),10)
        self.assertNotIn("m 0 0 l 225",script(cue,foreground=True))

    def test_reduced_motion(self):
        self.plan["design"]["reduced"]=True
        cue=self.run_edit("speaker")["title_fx"][-1]
        self.assertFalse(cue["motif"])
        self.assertEqual(cue["motion"],"fade")
