import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.config import settings
from app.main import app
from app.connections import _verified
from app.pipeline import vision_api
from app.privacy import local_scope

URL="/api/connections"
HEADERS={"X-ClipStudio":"connections","origin":"http://localhost:3000"}


class Connections(unittest.TestCase):
    def setUp(self):
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(settings, STORAGE_DIR=str(self.folder),
            GROQ_API_KEY="server-default", OPENAI_API_KEY="", GEMINI_API_KEY="", ANTHROPIC_API_KEY="",
            STUDIO_CREDENTIAL_KEY="", DISABLE_PUBLISHING=True))
        self.client=TestClient(app,base_url="http://127.0.0.1:8000",client=("127.0.0.1",54321))
        self.addCleanup(self.client.close)
        self.enterContext(patch.dict(_verified,{},clear=True))
        self.post=self.enterContext(patch("app.pipeline.vision_api.requests.post"))
        self.post.return_value.status_code=200
        self.post.return_value.json.return_value={"choices":[{"message":{"content":'{"color":"blue"}'}}]}
        self.body=dict(model="qwen/test",api_key="private-key-123456")

    def profile(self):
        r=self.client.get(URL)
        self.assertEqual(r.status_code,200,r.text)
        self.assertNotIn(self.body["api_key"],r.text)
        self.assertNotIn("server-default",r.text)
        self.assertEqual(r.headers["cache-control"],"no-store")
        return next(p for p in r.json()["providers"] if p["id"]=="groq")

    def test_round_trip(self):
        url=URL+"/groq"
        self.assertEqual(self.profile()["source"],"environment")
        result=self.client.post(url+"/test",json=self.body,headers=HEADERS)
        self.assertTrue(result.json()["ok"])
        self.assertEqual(self.post.call_args.kwargs["headers"]["Authorization"],"Bearer private-key-123456")
        self.assertFalse(self.profile()["verified"])
        result=self.client.put(url,json=self.body,headers=HEADERS)
        self.assertEqual(result.status_code,200,result.text)
        self.assertTrue(self.profile()["verified"])
        self.assertEqual(self.client.get("/api/vision/providers").json()["providers"]["groq"],"qwen/test")
        for file in self.folder.rglob("*"):
            if file.is_file():
                self.assertNotIn(b"private-key-123456",file.read_bytes())
        self.client.put(url,json={"model":"another"},headers=HEADERS)
        self.assertFalse(self.profile()["verified"])
        self.assertEqual(vision_api.chat("groq","describe","data:image/jpeg;base64,YWJj")[1],"another")
        self.assertEqual(self.post.call_args.kwargs["headers"]["Authorization"],"Bearer private-key-123456")
        self.client.delete(url,headers=HEADERS)
        self.assertEqual(self.profile()["source"],"environment")
        vision_api.chat("groq","describe","data:image/jpeg;base64,YWJj")
        self.assertEqual(self.post.call_args.kwargs["headers"]["Authorization"],"Bearer server-default")

    def test_local_scope_and_validation(self):
        for headers in [{},dict(HEADERS,origin="https://untrusted.invalid"),dict(HEADERS,host="untrusted.invalid")]:
            self.assertEqual(self.client.put(URL+"/groq",headers=headers,json=self.body).status_code,403)
        with local_scope(True):
            with self.assertRaises(ValueError):
                vision_api.chat("groq","prompt","data:image/jpeg;base64,YWJj")
        for data in [dict(self.body,model="../url"),dict(self.body,api_key=[self.body["api_key"]]),dict(self.body,model=self.body["api_key"])]:
            r=self.client.put(URL+"/groq",headers=HEADERS,json=data)
            self.assertEqual(r.status_code,422)
            self.assertNotIn(self.body["api_key"],r.text)
        self.post.assert_not_called()

    def test_corruption_disables_fallback(self):
        self.client.put(URL+"/groq",headers=HEADERS,json=self.body)
        next(self.folder.rglob("*.sealed")).write_text("broken")
        self.assertFalse(self.profile()["configured"])
        self.assertNotIn("groq",vision_api.configured())

    def test_bad_response(self):
        self.post.return_value.status_code=401
        r=self.client.post(URL+"/groq/test",headers=HEADERS,json=self.body)
        self.assertEqual(r.status_code,502)
        self.assertNotIn(self.body["api_key"],r.text)
        self.assertEqual(self.profile()["source"],"environment")

    def test_bridge(self):
        r=self.client.post(URL+"/bridge/check",headers=HEADERS)
        self.assertEqual(r.status_code,200,r.text)
        self.assertIn("start_edit",r.json()["tools"])
