import json
import unittest
from unittest.mock import patch

from app.pipeline import cloud_story
from app.privacy import local_scope
from app.main import JobCreateRequest,submit_job
from fastapi import HTTPException


class CloudStoryTests(unittest.TestCase):
    def setUp(self):
        self.scene = dict(visual=dict(kind="speaker",source_times=[.1]),motion="focus",phrase="स्कूल")
        self.report = dict(scenes=[self.scene])
        self.lines = [dict(text="स्कूल"+"a"*230+"private-tail")]
        self.row=[0,"speaker","study","indigo","pencil","reveal","Red shirt","School memory"]

    def test_disabled_for_private_jobs(self):
        with local_scope(True),patch("app.pipeline.cloud_story.storyboard") as request:
            cloud_story.apply_cloud("",self.report,self.lines,"groq")
            request.assert_not_called()
        self.assertEqual(self.report["vision"],"offline")
        with self.assertRaises(HTTPException) as err:
            submit_job(JobCreateRequest(url="demo:creator",local_only=True,creative_director=True,vision_provider="groq"))
        self.assertEqual(err.exception.status_code,422)

    def test_selected_provider_receives_bounded_excerpt(self):
        with patch("app.pipeline.vision_api.chat",return_value=(json.dumps({"frames":[self.row]}),"fixture")) as chat, \
             patch("app.pipeline.cloud_story._contact_sheet",return_value="image"), \
             patch("app.pipeline.cloud_story.cv2.VideoCapture"):
            cloud_story.apply_cloud("",self.report,self.lines,"groq")
        self.assertEqual(chat.call_args.args[0],"groq")
        self.assertNotIn("private-tail",chat.call_args.args[1])
        self.assertEqual(self.report["vision"],"groq")
        self.assertEqual(self.scene["visual"]["palette"],"indigo")
        self.assertEqual(self.scene["motion"],"reveal")

    def test_invalid_falls_back(self):
        with patch("app.pipeline.cloud_story.storyboard",side_effect=ValueError):
            cloud_story.apply_cloud("",self.report,self.lines,"groq")
        self.assertEqual(self.report["vision"],"fallback")
        self.assertEqual(self.scene["visual"]["motif"],"study")
        self.row[2]="invalid"
        with self.assertRaises(ValueError):
            cloud_story.validate([self.row],[0],[self.scene],"groq","fixture")

    def test_protect_screen(self):
        self.scene["visual"]["kind"]="screen"
        fields=cloud_story.validate([self.row],[0],[self.scene],"groq","fixture")[0]
        self.assertEqual(fields["motif"],"none")
        self.assertEqual(fields["move"],"none")
