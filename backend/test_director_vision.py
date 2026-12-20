import json
import tempfile
import unittest
from pathlib import Path
import cv2
import numpy as np

from app.pipeline.director_vision import _samples, _screen, analyze


class VisualTests(unittest.TestCase):
    def test_retime_and_skip_removed_frames(self):
        points = _samples(dict(start=0,end=2),[2,4],[(1,3),(9,11)],2)
        self.assertEqual(len(points),3)
        self.assertAlmostEqual(points[0],1.88)
        self.assertAlmostEqual(points[-1],9.88)

    def test_no_evidence(self):
        self.assertFalse(analyze(None,[(0,5)],1,[dict(start=0,end=3)])[0]["source_times"])
        with self.assertRaises(ValueError):
            analyze(None,[],0,[])

    def test_screen_detection(self):
        frame = np.full((220,360),245,np.uint8)
        self.assertFalse(_screen(frame))
        for y in range(15,215,20):
            cv2.putText(frame,"Open file  View folder", (7,y),cv2.FONT_HERSHEY_SIMPLEX,.42,20,1)
        self.assertTrue(_screen(frame))
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp)/"sample.avi")
            writer = cv2.VideoWriter(path,cv2.VideoWriter_fourcc(*"MJPG"),10,(360,220))
            try:
                self.assertTrue(writer.isOpened())
                for _ in range(30):
                    writer.write(cv2.cvtColor(frame,cv2.COLOR_GRAY2BGR))
            finally:
                writer.release()
            result = analyze(path,[(0,3)],1,[dict(start=0,end=3)])[0]
            self.assertEqual(result["kind"],"screen")
            self.assertGreater(result["brightness"],190)
            self.assertEqual(result["motion"],0.)
            json.dumps(result)
