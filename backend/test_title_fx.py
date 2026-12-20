"""Run with python -B test_title_fx.py. Requires RVM, ffmpeg and ffprobe."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.config import settings
from app.main import app
from app.pipeline.render import render_clip, probe_media_info
from app.pipeline.title_fx import ROOT, ff


class Titles(unittest.TestCase):
    def test_composition(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(settings, "STORAGE_DIR", tmp):
            video = Path(tmp) / "input.mp4"
            ff(["-loop", "1", "-i", str(ROOT / "assets/title-demo.jpg"), "-f", "lavfi", "-i",
                "sine=duration=3", "-t", "3", "-vf", "scale=360:640", "-pix_fmt", "yuv420p", str(video)])
            titles = [{"text": "CREATE", "position": 15, "background": "mono", "seconds": 1.6},
                      {"text": "STORY", "position": 64, "finish": "glow", "behind": False, "start": .4, "seconds": 2}]
            client = TestClient(app)
            info = client.post("/api/upload-video", files={"file": ("demo.mp4", video.read_bytes(), "video/mp4")}).json()
            preview = client.post("/api/title-preview", json={"filename":info["filename"], "title_fx":titles})
            self.assertEqual(preview.status_code, 200)
            self.assertEqual(preview.content[4:8], b"ftyp")
            with patch("app.main.get_job", return_value={"clips":[{"clip_index":1,"filepath":str(video)}]}):
                existing = client.post("/api/title-preview", json={"job_id":"12345678", "title_fx":titles})
                self.assertEqual(existing.status_code, 200)
            output = str(Path(tmp) / "out.mp4")
            render_clip(str(video), 0, 3, {"crop_w":360, "crop_h":640}, "none", "", output,
                        video_quality="720p", edit_plan={"title_fx":titles})
            meta = probe_media_info(output)
            self.assertTrue(meta["has_audio"])
            self.assertAlmostEqual(meta["duration"], 3, delta=.1)

    def test_validation(self):
        client = TestClient(app)
        for invalid in ([{"text":"ok"}] * 6, [{"text":"   "}], [{"text":"a","position":900}]):
            self.assertEqual(client.post("/api/title-preview", json={"title_fx":invalid}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
