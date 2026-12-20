import unittest
from unittest.mock import patch
from app.pipeline.creative import apply_direction
from app.assistant import Start
from app.main import JobCreateRequest


class ToolTests(unittest.TestCase):
    def setUp(self):
        from app.config import settings
        self.enterContext(patch.multiple(settings,LOCAL_LLM_MODEL="",LOCAL_LLM_BASE_URL=""))
        self.plan = dict(layers=dict(titles=True,broll=True,sfx=True,zooms=True),
                         controls=dict(broll_intensity="balanced",sfx_intensity="light"),
                         title_fx=[dict(start=0,seconds=2,text="Creator")],
                         zooms=[dict(start=8,end=9)],broll=[],sfx=[])
        self.shots = [dict(text=t,start=i*8,end=(i+1)*8) for i,t in enumerate([
            "My first project", "I work on a laptop", "But family matters"])]
    def run_plan(self):
        return apply_direction(self.plan,self.shots,[(0,24)],2,True)

    def setUpModel(self, result):
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from app.config import settings
        class Responder(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"choices":[{"message":{"content":json.dumps(result)}}]}).encode())

            def log_message(self, *args):
                pass
        server = self.enterContext(HTTPServer(("127.0.0.1",0),Responder))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.shutdown)
        self.enterContext(patch.multiple(settings,LOCAL_LLM_MODEL="test",LOCAL_LLM_API_KEY="",
                          LOCAL_LLM_BASE_URL=f"http://127.0.0.1:{server.server_port}/v1"))

    def test_local_connection_changes_real_tracks(self):
        self.setUpModel({"edits":[[1,0,-1,"focus","bell"]]})
        result = self.run_plan()
        self.assertEqual(result["creative_director"]["status"],"local_model")
        self.assertFalse(result["broll"])
        self.assertIn("bell",[e["type"] for e in result["sfx"]])

    def test_spoken_word_anchor(self):
        self.shots[1]["words"] = [dict(start=t,end=t+.5,word=w) for t,w in
                                 [(8,"working"),(8.5,"with"),(9,"my"),(9.5,"new"),(10,"laptop"),(11,"today"),(12,"again")]]
        result = self.run_plan()
        self.assertAlmostEqual(result["broll"][0]["start"],9.76)

    def test_disabled_defaults(self):
        self.assertFalse(Start.model_fields["creative_director"].default)
        self.assertFalse(JobCreateRequest.model_fields["creative_director"].default)

    def test_tracks_at_double_speed(self):
        result = self.run_plan()
        self.assertEqual(result["creative_director"]["status"],"offline")
        self.assertEqual(result["broll"][0]["start"],8)
        self.assertFalse(result["zooms"])
        self.assertTrue(result["sfx"])
        self.assertEqual(result["title_fx"][0]["text"],"Creator")
        self.assertTrue(any(t["start"]==8 for t in result["title_fx"]))
        self.assertFalse(self.plan["broll"])

    def test_protected_layers(self):
        self.plan["locks"] = dict(titles=True,broll=True,sfx=True,zooms=True)
        result = self.run_plan()
        for key in self.plan:
            self.assertEqual(result[key],self.plan[key])

    def test_savings_illustration_obeys_speed(self):
        self.shots[2]["text"]="But family savings matter"
        with patch("app.pipeline.broll_catalog.library",return_value=[]):
            shot = self.run_plan()["broll"][-1]
        self.assertEqual(shot["query"], "finance savings")
        self.assertEqual(shot["start"],16)
        self.assertIn("illustration",shot["credit"])

    def test_keep_base_on_error(self):
        with patch("app.pipeline.creative_brain.direct",side_effect=ValueError), self.assertLogs("app.pipeline.creative"):
            result = self.run_plan()
        self.assertEqual(result.pop("creative_director")["status"],"unavailable")
        self.assertEqual(result,self.plan)

    def test_no_insert_over_card(self):
        self.plan["design"] = dict(cards=True,at=4,reduced=True)
        result = self.run_plan()
        self.assertTrue(all(r["start"]>=13 for r in result["broll"]))
        self.assertTrue(all(t["motion"]=="fade" for t in result["title_fx"][1:]))
