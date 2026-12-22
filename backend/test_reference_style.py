import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from app.pipeline.reference_style import analyze


class ReferenceStyleTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_still_palette_and_lane(self):
        for y,lane in ((48,"upper"),(182,"lower")):
            frame = np.full((216,216,3),245,np.uint8)
            cv2.putText(frame,"CREATE",(16,y),cv2.FONT_HERSHEY_SIMPLEX,1.35,(191,22,48),3)
            file = self.root/"sample.png"
            Image.fromarray(frame).save(file)
            result = analyze(file)
            self.assertEqual(result["type_position"],lane)
            self.assertEqual(result["family"],"paper")
            self.assertEqual(result["accent"],"#bf1630")
            self.assertEqual(result["background"],"#f5f5f5")
            self.assertEqual(result["pace"],2.8)
            self.assertEqual(result["samples"],1)

    def test_cut_rate(self):
        file = self.root/"reel.avi"
        video = cv2.VideoWriter(str(file),cv2.VideoWriter_fourcc(*"MJPG"),12,(160,240))
        try:
            self.assertTrue(video.isOpened())
            for j in range(84):
                video.write(np.full((240,160,3),220 if (j//12)%2 else 18,np.uint8))
        finally:
            video.release()
        result = analyze(file)
        self.assertEqual(result["cuts"],6)
        self.assertEqual(result["family"],"punch")
        self.assertEqual(result["pace"],1.2)
        self.assertLessEqual(result["energy"],1)

    def test_dark_and_safe_fallback(self):
        file = self.root/"mono.jpg"
        Image.new("RGB",(160,120),"#161616").save(file)
        result = analyze(file)
        self.assertEqual(result["contrast"],"dark")
        self.assertEqual(result["family"],"noir")
        self.assertEqual(result["type_position"],"lower")
        self.assertNotEqual(result["background"],result["accent"])

    def test_missing_or_invalid(self):
        file = self.root/"x.mp4"
        with self.assertRaises(ValueError):
            analyze(file)
        file.write_bytes(b"bad media")
        with self.assertRaises(ValueError):
            analyze(file)
