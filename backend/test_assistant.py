"""Real MCP subprocess against a temporary loopback editor with publishing off."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import uvicorn
from fastapi.testclient import TestClient
from app.config import settings
from app.main import app
from app.assistant import templates
from clipstudio_mcp import Bridge


class AssistantTests(unittest.TestCase):
    def test_packs(self):
        with TestClientWithoutStartup() as client, patch("app.main.create_job",return_value="abc12345") as submit, patch("app.workspace.depth_ready",return_value=True):
            for pack in templates():
                r=client.post("/api/assistant/start",json=dict(mode="clips",asset="demo:creator",template=pack["id"]))
                self.assertEqual(r.status_code,200,r.text)
                job=submit.call_args.args[0]
                self.assertTrue(job["review_before_render"] and job["local_only"])
                self.assertEqual(job["title_fx"][0]["text"],pack["layers"][0]["text"])
        with self.assertRaises(ValueError):
            Bridge(read_only=True).call("edit_story",{})
        with self.assertRaises(ValueError):
            Bridge().call("project_status",{"job_id":"../other"})

    def test_stdio_reel(self):
        with tempfile.TemporaryDirectory() as folder, patch.multiple(settings,STORAGE_DIR=folder,
                DISABLE_PUBLISHING=True,GROQ_API_KEY="",GEMINI_API_KEY="",PEXELS_API_KEY=""):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                port=sock.getsockname()[1]
                server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=port,log_level="error",lifespan="off"))
                thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
                thread.start()
                try:
                    for _ in range(100):
                        if server.started: break
                        time.sleep(.05)
                    self.assertTrue(server.started)
                    self.exercise(folder,port)
                finally:
                    server.should_exit=True
                    thread.join(10)

    def exercise(self,folder,port):
        proc=subprocess.Popen([sys.executable,"-B",str(Path(__file__).parent/"clipstudio_mcp.py"),"--port",str(port)],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        def rpc(method,**params):
            req=dict(jsonrpc="2.0",id=1,method=method,params=params)
            proc.stdin.write(json.dumps(req).encode()+b"\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())["result"]
        def call(name,**params):
            result=rpc("tools/call",name=name,arguments=params)
            self.assertFalse(result.get("isError"),result)
            return json.loads(result["content"][0]["text"])
        try:
            self.assertEqual(rpc("initialize",protocolVersion="2025-06-18")["protocolVersion"],"2025-06-18")
            self.assertGreaterEqual(len(rpc("tools/list")["tools"]),15)
            self.assertEqual(call("list_assets"),[])
            job=call("start_edit",asset="demo:creator",template="editorial",mode="reel")
            jid=job["job_id"]
            for _ in range(400):
                status=call("project_status",job_id=jid)
                if status["status"] in {"awaiting_review","error"}:break
                time.sleep(.25)
            self.assertEqual(status["status"],"awaiting_review",status)
            source=dict(job_id=jid,index=1,candidate=True)
            data=call("read_timeline",**source)
            self.assertTrue(data["captions"])
            self.assertNotIn("custom_music_path",data["clip"])
            from app.queue import get_job
            with TestClientWithoutStartup() as client:
                candidate=get_job(jid)["review_candidates"][0]
                original=(Path(folder)/jid/"clip_1.mp4").read_bytes()
                proof=client.post(f"/api/jobs/{jid}/candidates/1/compare",json={"template":"crimson","candidate":candidate})
                self.assertEqual(proof.status_code,200,proof.text[:300])
                self.assertTrue(len(proof.json()["video"])>1000)
                self.assertEqual(proof.json()["changes"]["subtitle_style"],"editorial_bold")
                self.assertTrue((Path(folder)/jid/"clip_1.mp4").is_file())
            variant=call("render_variant",**source,revision=data["revision"],keep_segments=[[0,3]],
                         caption_corrections={"0":"My first edit"},title_fx=[],title="New copy",
                         zooms=[{"start":0.2,"end":1.4,"scale":1.08}],
                         sfx=[{"type":"pop","at":.5,"volume":.1}],layers={"music":False})
            self.assertEqual(variant["clip_index"],2)
            files=Path(folder)/jid
            self.assertTrue((files/"clip_2.mp4").stat().st_size>1000)
            self.assertIn("My first edit",(files/"clip_2.srt").read_text(encoding="utf-8-sig"))
            self.assertEqual((files/"clip_1.mp4").read_bytes(),original)
            self.assertEqual(data["revision"],call("read_timeline",**source)["revision"])
            self.assertTrue(rpc("tools/call",name="render_variant",arguments={**source,"revision":"old"})["isError"])
        finally:
            proc.stdin.close()
            proc.wait(10)
            proc.stdout.close()


def TestClientWithoutStartup():
    from contextlib import closing
    return closing(TestClient(app))
