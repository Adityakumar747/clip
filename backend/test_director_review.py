"""Quality checks on encoded fixture videos."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from app import config  # Set FFmpeg path in this process.
from app.pipeline.director_review import review


class RenderChecks(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory()))/"qa.mp4"

    def generate(self, video, audio=None):
        args = ["ffmpeg","-v","error","-nostdin","-f","lavfi","-i",video]
        if audio:
            args += ["-f","lavfi","-i",audio,"-c:a","aac"]
        subprocess.run(args+["-t","4","-c:v","libx264","-pix_fmt","yuv420p",str(self.path)],
                       check=True, timeout=20)

    def test_dark_frozen_silent(self):
        self.generate("color=c=black:s=320x180:r=25","anullsrc=r=48000")
        result = review(self.path, {"expected_duration":6})
        json.dumps(result,allow_nan=False)
        self.assertEqual(result["status"],"review")
        self.assertTrue({"render_freeze","render_silence","render_black","render_length"}
                        <= {i["code"] for i in result["issues"]},result)

    def test_missing_audio(self):
        self.generate("testsrc2=s=320x180:r=25")
        self.assertEqual(review(self.path,{})["issues"][0]["code"], "render_audio")

    def test_clean(self):
        self.generate("testsrc2=s=320x180:r=25","sine=f=440:r=48000")
        result = review(self.path,dict(expected_duration=4))
        self.assertEqual(result["status"],"pass",result)
        self.assertLess(result["metrics"]["true_peak_db"],0)

    def test_unknown_file(self):
        self.assertEqual(review(self.path,{})["status"],"unavailable")
