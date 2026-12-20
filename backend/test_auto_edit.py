"""Offline tests using a generated signal and timestamped words. No model downloads."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import queue
from app.main import JobCreateRequest, submit_job
from app.pipeline.director import build_edit_plan
from app.pipeline.render import render_clip


def words(token="30"):
    return [{"start": 2, "end": 2.4, "text": token,
             "words": [{"word": token, "start": 2, "end": 2.4}]}]


class AutoEditTests(unittest.TestCase):
    def test_speech(self):
        for segments in ([], words("hello")):
            plan = build_edit_plan(segments, 0, 5, speech_driven=True)
            self.assertEqual((plan["zooms"], plan["sfx"]), ([], []))
        for token in ("30", "सिर्फ", "lekin"):
            plan = build_edit_plan(words(token), 0, 5, speech_driven=True,
                                   existing_keep_segments=[[0, 0.5], [1.5, 5]])
            self.assertEqual(plan["zooms"][0]["start"], 1)
            self.assertEqual(plan["sfx"][0]["at"], 1)
        plan = build_edit_plan(words(), 0, 5, speech_driven=True, zoom_intensity="off")
        self.assertFalse(plan["zooms"])
        self.assertEqual(plan["sfx"][0]["trigger"], "30")

    def test_auto_edit_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(queue.settings, "STORAGE_DIR", tmp):
            source = str(Path(tmp, "test.mp4"))
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                            "testsrc2=size=360x640:rate=15:duration=5", "-f", "lavfi", "-i",
                            "sine=duration=5", "-c:v", "libx264", "-c:a", "aac", source], check=True)
            request = JobCreateRequest(url=source, auto_edit=True, auto_reframe=False,
                                       video_quality="720p", auto_clean_audio=False)
            with patch.object(queue.executor, "submit"):
                job_id = submit_job(request)["job_id"]
            job = queue.jobs_db[job_id]
            self.addCleanup(queue.jobs_db.pop, job_id, None)
            with patch.object(queue, "transcribe_audio", return_value={"segments": words(), "duration": 2.4}), \
                    patch.object(queue, "select_clips_with_ai") as selector:
                queue.process_job_pipeline(job_id)
                selector.assert_not_called()
            self.assertEqual(job["status"], "done", job.get("error"))
            self.assertEqual(job["requested_count"], 1)
            clip, = job["clips"]
            self.assertIsNone(clip["score"])
            self.assertEqual(clip["end"], 5)
            self.assertEqual(clip["edit_plan"]["sfx"][0]["at"], 2)
            self.assertTrue(Path(clip["filepath"]).is_file())
            self.assertEqual(clip["edit_plan"]["zooms"][0]["trigger"], "30")

            frames = []
            for zoom in ("off", "subtle"):
                path = str(Path(tmp, zoom + ".mp4"))
                plan = build_edit_plan(words(), 0, 5, speech_driven=True, zoom_intensity=zoom,
                                       sfx_intensity="off", auto_clean_audio=False)
                render_clip(source, 0, 5, {"crop_w": 360, "crop_h": 640}, "none", "", path,
                            video_quality="720p", edit_plan=plan)
                frames.append(subprocess.check_output(["ffmpeg", "-loglevel", "error", "-ss", "3",
                    "-i", path, "-frames:v", "1", "-f", "rawvideo", "-"]))
            self.assertTrue(all(frames))
            # Ignore minor codec differences. The punch-in should move visible content.
            delta = sum(abs(a - b) for a, b in zip(frames[0][::16], frames[1][::16]))
            self.assertGreater(delta / len(frames[0][::16]), 2)


if __name__ == "__main__":
    unittest.main()
