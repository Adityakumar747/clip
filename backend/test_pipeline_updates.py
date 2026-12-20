"""Studio integration checks. All media and job data are temporary and all APIs stay offline."""
import json
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from app import queue
from app.pipeline import reframe, transcriber
from app.pipeline.render import render_clip, probe_media_info
from app.pipeline.selector import select_clips_with_ai, build_selection_prompt


def phrase(text, start, end):
    tokens = text.split()
    step = (end-start) / len(tokens)
    words = [dict(word=w, start=start+i*step, end=start+(i+1)*step) for i, w in enumerate(tokens)]
    return dict(start=start, end=end, text=text, words=words)


class StudioPipeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        settings = patch.multiple(queue.settings, STORAGE_DIR=tmp.name, GROQ_API_KEY="", GEMINI_API_KEY="", PEXELS_API_KEY="")
        settings.start()
        self.addCleanup(settings.stop)
        self.transcript = dict(duration=8, segments=[
            phrase("How did I start?", 0, 1.1),
            phrase("How did I start?", 1.3, 2.4),
            phrase("I made a demo clip for my first customer.", 2.5, 5),
            phrase("That is why I finally got the result.", 5.5, 8),
        ])

    def source(self):
        path = self.folder / "input.mp4"
        if not path.is_file():
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                            "testsrc2=size=480x270:rate=12:duration=8", "-f", "lavfi", "-i",
                            "sine=duration=8", "-c:v", "libx264", "-c:a", "aac", str(path)], check=True)
        return path

    def job(self, review=False, empty=False):
        with patch.object(queue.executor, "submit"):
            job_id = queue.create_job(dict(
                url=str(self.source()), min_len=5, max_len=15, clip_count=1, smart_edit=True,
                auto_clean_audio=False, auto_reframe=False, video_quality="720p", story_edit=True,
                review_before_render=review, ai_provider="local", zoom_intensity="off", sfx_intensity="off",
                title_fx=[dict(text="DEMO", behind=False, start=0., seconds=1.)],
            ))
        job = queue.get_job(job_id)
        self.addCleanup(queue.jobs_db.pop, job_id, None)
        choices = [] if empty else [dict(start=0, end=8, title="Example", score=8)]
        with patch.object(queue, "transcribe_audio", return_value=self.transcript), \
             patch.object(queue, "select_clips_with_ai", return_value=choices):
            queue.process_job_pipeline(job_id)
        self.assertEqual(job["status"], "awaiting_review" if review else "done", job.get("error"))
        return job

    def test_review_parity(self):
        direct = self.job()["clips"][0]
        self.assertLess(direct["duration"], 7.5)
        self.assertEqual(direct["edit_plan"]["title_fx"][0]["text"], "DEMO")
        one = self.job(True)
        candidate = one["review_candidates"][0]
        single = queue.render_single_candidate(one["job_id"], 1, candidate)
        batch = self.job(True)
        with patch.object(queue.executor, "submit", side_effect=lambda fn, jid: fn(jid)):
            queue.start_reviewed_render(batch["job_id"], [dict(candidate, clip_index=3)])
        self.assertEqual(batch["status"], "done", batch.get("error"))
        for clip in [single, batch["clips"][0]]:
            self.assertEqual(direct["keep_segments"], clip["keep_segments"])
            self.assertEqual(direct["edit_plan"], clip["edit_plan"])
            self.assertEqual(Path(direct["filepath"]).with_suffix(".srt").read_bytes(),
                             Path(clip["filepath"]).with_suffix(".srt").read_bytes())
        jid = batch["job_id"]
        self.assertEqual(queue.get_clip_editor_data(jid, 3)["clip_index"], 3)
        changed = queue.re_render_clip(jid, 3, keep_segments=[[0, 1], [2, 5]], speed=2,
                                       custom_captions=[dict(start=2, end=3, text="नमस्ते"),
                                                        dict(start=3, end=5, enabled=False, text="removed")],
                                       reframe_mode="split")
        self.assertAlmostEqual(probe_media_info(changed["filepath"])["duration"], 2, delta=.25)
        with zipfile.ZipFile(self.folder / jid / f"all_clips_{jid}.zip") as archive:
            self.assertEqual(set(archive.namelist()), {
                "clip_3.srt", "clip_3.mp4", "clips_summary.txt", "manifest.json",
                "timeline/clip_3.csv", "timeline/clip_3.markers.json", "timeline/clip_3.fcpxml", "timeline/clip_3.otio",
                "timeline/README.txt"})
            text = archive.read("clip_3.srt").decode("utf8")
            self.assertIn("00:00:00,500 --> 00:00:01,000", text)
            self.assertIn("नमस्ते", text)
            self.assertNotIn("removed", text)
        self.assertTrue(any((self.folder / jid / "history").glob("*.mp4")))
        restored = queue.re_render_clip(jid, 3, reset_to_original=True)
        self.assertEqual(restored["edit_plan"], direct["edit_plan"])
        self.assertEqual(restored["keep_segments"], direct["keep_segments"])

    def test_manual_recovery_and_broll(self):
        job = self.job(True, empty=True)
        self.assertFalse(job["review_candidates"])
        self.assertIn("manually", job["notice"])
        jid = job["job_id"]
        data = queue.get_clip_editor_data(jid, 1, True)
        self.assertTrue(data["captions"])
        media = self.folder / "broll_cache" / "cutaway.mp4"
        media.parent.mkdir()
        shutil.copyfile(self.source(), media)
        plan = dict(layers=dict(broll=True, transitions=True),
                    transitions=[dict(type="flash", at=.5, duration=.3)],
                    broll=[dict(start=1, end=2, layout="card", filepath=str(media))])
        clip = queue.render_single_candidate(jid, 1, dict(start=0, end=3, edit_plan=plan))
        self.assertTrue(Path(clip["filepath"]).is_file())
        self.assertEqual(len(job["review_candidates"]), 1)
        self.assertEqual(clip["edit_plan"]["broll"][0]["layout"], "card")
        plan["broll"][0]["filepath"] = str(self.source())
        with self.assertRaises(ValueError):
            queue.render_single_candidate(jid, 1, dict(start=0, end=3, edit_plan=plan))

    def test_mouth_movement_and_tracking(self):
        gray = np.zeros((60, 110), dtype=np.uint8)
        boxes = [(0, 0, 48, 48), (60, 0, 48, 48)]
        tracks, person = reframe._track_faces(gray, boxes, [], True, 0, None)
        self.assertEqual(person["x"], 24)
        gray[30:40, 72:96] = 200
        tracks, person = reframe._track_faces(gray, boxes, tracks, True, .2, person)
        self.assertEqual(person["x"], 84)
        info = reframe.get_center_crop(str(self.source()))
        info["path"] = [{"time": 0, "crop_x": 0}, {"time": 1, "crop_x": 60}, {"time": 2, "crop_x": 250}]
        output = str(self.folder / "speaker.mp4")
        render_clip(str(self.source()), 0, 3, info, "none", "", output, video_quality="720p",
                    keep_segments=[[0, .8], [1.5, 3]])
        self.assertAlmostEqual(probe_media_info(output)["duration"], 2.3, delta=.15)

    def test_topic_matching(self):
        for topic in ["client", "ग्राहक", "first customer"]:
            result = select_clips_with_ai(self.transcript, provider="local", min_len=5, topic=topic)
            self.assertTrue(result, topic)
        self.assertFalse(select_clips_with_ai(self.transcript, provider="local", min_len=5, topic="football"))
        prompt = build_selection_prompt("A transcript", 1, 5, 12, topic="camera angles")
        self.assertIn("camera angles", prompt)
        self.assertIn("answer", prompt)

    def test_script_and_language(self):
        seg = SimpleNamespace(start=0, end=2, text="आज क्या है?", words=[])
        with patch.object(transcriber, "extract_audio_wav", return_value="temp"), \
             patch.object(transcriber, "get_whisper_model") as load:
            model = load.return_value
            model.transcribe.return_value = ([seg], SimpleNamespace(language="hi", duration=2))
            for mode, code in (("auto", None), ("hi", "hi"), ("hinglish", None), ("en", "en")):
                result = transcriber.transcribe_audio("tmp", mode)
                self.assertEqual(model.transcribe.call_args.kwargs["language"], code)
                if mode == "hinglish":
                    self.assertEqual(result["text"], "aaj kya hai?")
                elif mode == "auto":
                    self.assertIsNone(model.transcribe.call_args.kwargs["initial_prompt"])
                    self.assertEqual(result["text"], seg.text)
                elif mode == "hi":
                    self.assertEqual(result["text"], seg.text)
