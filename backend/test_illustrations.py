import unittest
from unittest.mock import patch

import cv2

from app.pipeline.broll import local_queries
from app.pipeline.creative_brain import _choices


class MotionLibrary(unittest.TestCase):
    @patch("app.pipeline.broll_catalog.library", return_value=[])
    def test_subjects_and_motion(self, _library):
        for text, query in [
            ("घर से बाहर पढ़ाया", "education books"),
            ("जॉब मिल गयी", "office job"),
            ("कैनडा आने का फैसला", "travel flight"),
            ("finished my graduation", "graduation diploma"),
            ("saving पैसे", "finance savings")
        ]:
            with self.subTest(text=text):
                self.assertEqual(_choices(text,set())[1][0], query)
                hit = local_queries([dict(start=0,text=query)],0,1,1)[0]["local"]
                self.assertIn("illustration",hit["credit"])
                video = cv2.VideoCapture(hit["filepath"])
                try:
                    self.assertGreaterEqual(video.get(cv2.CAP_PROP_FRAME_COUNT),60)
                    ok,a=video.read()
                    self.assertTrue(ok)
                    video.set(cv2.CAP_PROP_POS_FRAMES,28)
                    ok,b=video.read()
                    self.assertTrue(ok)
                    self.assertEqual(b.shape,(1280,720,3))
                    self.assertGreater(cv2.absdiff(a,b).mean(),1)
                finally:
                    video.release()
