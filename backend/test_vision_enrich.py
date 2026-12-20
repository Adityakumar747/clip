import base64
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from app.config import settings
from app.pipeline import director_vision as vision, local_llm


class VisionModelTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.multiple(settings,LOCAL_LLM_BASE_URL="",LOCAL_LLM_MODEL="",
                                         LOCAL_VISION_MODEL="",LOCAL_LLM_API_KEY=""))
        self.scenes = [dict(phrase="स्कूल",visual=dict(kind="speaker",source_times=[0.])),
                       dict(query="finance savings",visual=dict(kind="screen",source_times=[.3]))]
        self.video = Path(self.enterContext(tempfile.TemporaryDirectory()))/"tiny.avi"
        writer = cv2.VideoWriter(str(self.video), cv2.VideoWriter_fourcc(*"MJPG"),10,(160,120))
        for i in range(8):
            writer.write(np.full((120,160,3),i*30,np.uint8))
        writer.release()

    def test_disabled(self):
        with patch.object(local_llm,"ask") as client:
            self.scenes.append(dict(visual=dict(kind="other",source_times=[0],objects=["airplane"])))
            self.assertEqual(vision.enrich(self.video,self.scenes),"offline")
            self.assertEqual([s["visual"]["motif"] for s in self.scenes],["study","none","travel"])
            client.assert_not_called()

    def test_non_loopback(self):
        settings.LOCAL_VISION_MODEL="vision"
        settings.LOCAL_LLM_BASE_URL="https://example.org/v1"
        with patch("requests.Session.post") as post:
            self.assertEqual(vision.enrich(self.video,self.scenes),"fallback")
            post.assert_not_called()

    def test_invalid_choice(self):
        settings.LOCAL_VISION_MODEL="vision"
        invalid = '{"frames":[[0,"speaker","travel","Face"],[1,"other","malformed","Desk"]]}'
        with patch.object(local_llm,"ask",return_value=invalid):
            self.assertEqual(vision.enrich(self.video,self.scenes),"fallback")
            self.assertEqual(self.scenes[0]["visual"]["motif"],"study")

    def test_local_image_transport(self):
        calls = []
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                calls.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(200)
                self.end_headers()
                reply = '{"frames":[[0,"speaker","travel","Speaker outdoors"],[1,"other","notes","Screen"]]}'
                self.wfile.write(json.dumps({"choices":[{"message":{"content":reply}}]}).encode())

            def log_message(self,*args):
                pass

        server=self.enterContext(HTTPServer(("127.0.0.1",0),Handler))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.shutdown)
        settings.LOCAL_VISION_MODEL="vision"
        settings.LOCAL_LLM_BASE_URL=f"http://localhost:{server.server_port}/v1"
        self.assertFalse(local_llm.configured())
        self.assertEqual(vision.enrich(self.video,self.scenes),"local_model")
        self.assertEqual(calls[0]["model"],"vision")
        image=calls[0]["messages"][0]["content"][1]["image_url"]["url"]
        pixels=cv2.imdecode(np.frombuffer(base64.b64decode(image.split(",")[1]),np.uint8),1)
        self.assertEqual(pixels.shape,(240,640,3))
        self.assertGreater(pixels[120,480].mean()-pixels[120,160].mean(),75)
        self.assertEqual(self.scenes[0]["visual"]["motif"],"travel")
        self.assertEqual(self.scenes[1]["visual"]["motif"],"none")
