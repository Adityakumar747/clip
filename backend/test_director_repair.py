"""Exercise repair on real encoded tracks without external services."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import config
from app.pipeline import director_review as qa


class RepairTests(unittest.TestCase):
    def setUp(self):
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory()))/"preview.mp4"
        self.plan = dict(expected_duration=2)

    def generate(self,audio):
        subprocess.run([
            "ffmpeg","-v","error","-nostdin","-f","lavfi","-i","testsrc2=s=160x120:r=25:d=2",
            "-f","lavfi","-i",audio,"-c:v","libx264","-pix_fmt","yuv420p",
            "-c:a","aac",str(self.file)
        ],check=True,timeout=20)

    def picture(self):
        return subprocess.check_output([
            "ffmpeg","-v","error","-i",str(self.file),"-map","0:v:0","-c:v","copy",
            "-f","hash","-"
        ],timeout=10)

    def test_change_gain_only(self):
        self.generate("sine=f=440:r=48000:d=2,volume=-12dB")
        video = self.picture()
        result = qa.review_and_repair(self.file,self.plan)
        self.assertEqual(result["status"],"pass",result)
        self.assertIn("gain",result["repairs"][0])
        self.assertLess(result["before_metrics"]["lufs"],-25)
        self.assertEqual(video,self.picture())
        self.assertEqual(qa.review_and_repair(self.file,self.plan)["repairs"],[])

    def test_loud(self):
        self.generate("sine=f=440:r=48000:d=2,volume=16dB")
        result = qa.review_and_repair(self.file,self.plan)
        self.assertEqual(result["status"],"pass",result)
        self.assertGreater(result["before_metrics"]["lufs"],-9)
        self.assertLess(result["metrics"]["true_peak_db"],-1)

    def test_verified_padding(self):
        self.generate("sine=f=440:r=48000:d=1.65,apad=pad_dur=0.9")
        video = self.picture()
        result = qa.review_and_repair(self.file,self.plan)
        self.assertEqual(result["status"],"pass",result)
        self.assertIn("silent",result["repairs"][0])
        self.assertAlmostEqual(result["metrics"]["audio_duration"],2,delta=.04)
        self.assertEqual(video,self.picture())

    def test_non_silent_tail_preserved(self):
        self.generate("sine=f=440:r=48000:d=2.6")
        old = self.file.read_bytes()
        result = qa.review_and_repair(self.file,self.plan)
        self.assertEqual(result["repairs"],[])
        self.assertEqual(result["status"],"review")
        self.assertEqual(old,self.file.read_bytes())

    def test_second_review_vetoes_replacement(self):
        self.generate("sine=f=440:r=48000:d=2,volume=-12dB")
        old = self.file.read_bytes()
        real = qa.review
        def verify(path,plan):
            result = real(path,plan)
            if path != self.file:
                result.update(status="review",issues=[dict(code="render_freeze")])
            return result
        with patch.object(qa,"review",side_effect=verify) as checked:
            result = qa.review_and_repair(self.file,self.plan)
        self.assertEqual(checked.call_count,2)
        self.assertEqual(result["repairs"],[])
        self.assertEqual(old,self.file.read_bytes())
