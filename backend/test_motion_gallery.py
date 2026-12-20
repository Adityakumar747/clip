"""Offline checks for all shipped styles, including foreground and background passes."""
import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from app.pipeline.title_fx import ROOT, TitleFX, script, composite, ff

FRONT = ROOT.parent / "frontend"
LOOKS = json.loads((FRONT / "src/lib/titleLooks.json").read_text(encoding="utf8"))


class MotionGallery(unittest.TestCase):
    def test_gallery(self):
        self.assertEqual(len(LOOKS), len({t["id"] for t in LOOKS}))
        self.assertEqual(len(LOOKS), len({t["label"] for t in LOOKS}))
        for item in LOOKS:
            with self.subTest(style=item["id"]):
                fx = TitleFX.model_validate(item["fx"])
                self.assertIn("Dialogue:", script(fx))
                stem = FRONT / "public/looks" / item["id"]
                poster = cv2.imread(str(stem.with_suffix(".webp")))
                self.assertEqual(poster.shape[:2], (640, 360))
                cap = cv2.VideoCapture(str(stem.with_suffix(".mp4")))
                try:
                    self.assertGreaterEqual(cap.get(cv2.CAP_PROP_FRAME_COUNT), 70)
                    self.assertAlmostEqual(cap.get(cv2.CAP_PROP_FPS), 24, delta=.05)
                    ok, frame = cap.read()
                    self.assertTrue(ok)
                    self.assertEqual(frame.shape, poster.shape)
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 65)
                    ok, end = cap.read()
                    self.assertTrue(ok)
                    self.assertGreater(float(cv2.absdiff(frame,end).mean()), 1)
                finally:
                    cap.release()

    def test_dual_pass(self):
        fx = TitleFX(text="ISLAND escape", finish="cover", behind=True, stack=True)
        self.assertIn("ISLAND", script(fx))
        self.assertNotIn("escape", script(fx))
        self.assertIn("escape", script(fx, foreground=True))
        self.assertNotIn("ISLAND", script(fx, foreground=True))
        fx = TitleFX(text="hello", finish="trace")
        self.assertIn(r"\1a&HFF&", script(fx,foreground=True))
        self.assertNotIn(r"\1a&HFF&", script(fx))

    def test_localized_title(self):
        for phrase in ("आज की कहानी","My first cut","Meri first clip"):
            fx = TitleFX(text=phrase,finish="verse",stack=True)
            drawing = script(fx)
            for word in phrase.split():
                self.assertIn(word, drawing)
            self.assertEqual(drawing.count("Dialogue:"),3)

    def test_cutaway_placement(self):
        from app.pipeline.director import place_cutaways
        events = [{"start":2,"end":4},{"start":4.1,"end":6.5}]
        titles = [{"start":1,"seconds":2,"behind":True}]
        result = place_cutaways(events,titles,11,1.25)
        self.assertEqual(len(result),2)
        self.assertGreater(result[0]["start"],3*1.25)
        self.assertLess(result[0]["end"],result[1]["start"])
        self.assertEqual(place_cutaways(events,titles,2.5,1.25),[])

    def test_local_broll(self):
        from app.pipeline.broll import local_queries
        for word in ("sunset","शाम","shaam"):
            hits=local_queries([dict(text=word,start=2)],0,8,2)
            self.assertEqual(hits[0]["layout"],"fullscreen")
            self.assertTrue(Path(hits[0]["local"]["filepath"]).is_file())

    def test_subject_rim_and_time_window(self):
        with tempfile.TemporaryDirectory() as path:
            src = Path(path)/"src.mp4"
            out = Path(path)/"out.mp4"
            ff(["-i", str(ROOT / "assets/demo/creator.mp4"), "-vf", "fps=24,scale=360:640",
                "-t", "2.1", "-an", "-c:v", "libx264", str(src)])
            cue = TitleFX(text="LIGHT", finish="cutout", behind=True, start=.5, seconds=1, position=14)
            composite(src,out,cue)
            def frames(file):
                cap = cv2.VideoCapture(str(file))
                try:
                    return [frame for ok,frame in iter(cap.read,(False,None)) if ok]
                finally:
                    cap.release()
            original, final = frames(src), frames(out)
            self.assertEqual(len(original),len(final))
            diff = [float(np.mean(cv2.absdiff(a,b))) for a,b in zip(original,final)]
            self.assertGreater(diff[24], 3 * max(diff[4],diff[-2]))


if __name__=="__main__":
    unittest.main()
