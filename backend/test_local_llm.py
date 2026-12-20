import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from app.config import settings
from app.privacy import local_scope
from app.pipeline import local_llm, story_cut
from app.pipeline.selector import select_clips_with_ai


def segments(*texts):
    return [dict(start=i*2, end=i*2+1.8, text=text) for i, text in enumerate(texts)]


class LocalTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.multiple(settings, LOCAL_LLM_MODEL="", LOCAL_LLM_API_KEY="",
                                         LOCAL_LLM_BASE_URL="", GROQ_API_KEY="", GEMINI_API_KEY=""))
        self.enterContext(local_scope(True))

    def test_retake_and_slate(self):
        lines = segments("Are we rolling?", "Why take this risk?", "I made this, um...",
                         "I made this for my family.", "I never wanted to stop.",
                         "I never wanted to stop.", "That was my motivation.")
        with patch.object(local_llm, "ask") as chat:
            _, arc = story_cut.story(lines, 0, 14, "local")
            chat.assert_not_called()
        self.assertEqual([c["line"] for c in arc["cuts"]], [0, 2])
        self.assertEqual(arc["hook"], "Why take this risk?")

    def test_block_nonlocal(self):
        settings.LOCAL_LLM_MODEL = "unit"
        for url in ["https://example.org", "http://127.0.0.1@example.org", "file:///tmp",
                    "http://localhost/v1?foo", "http://localhost:80@localhost"]:
            settings.LOCAL_LLM_BASE_URL = url
            with self.assertRaises(ValueError):
                local_llm.endpoint()

    def test_loopback_story_and_rank(self):
        calls = []
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                calls.append((self.path, data["model"], self.headers.get("Authorization")))
                if len(calls) == 3:
                    self.send_response(302)
                    self.send_header("Location", "/other")
                    self.end_headers()
                    return
                result = {"drop":[1,2,3,4,False,200],"hook":0,"payoff":4} if len(calls)==1 else {"order":[1,0]}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"choices":[{"message":{"content":json.dumps(result)}}]}).encode())

            def log_message(self, *args):
                pass

        server = self.enterContext(HTTPServer(("127.0.0.1",0), Handler))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        settings.LOCAL_LLM_MODEL = "unit"
        settings.LOCAL_LLM_API_KEY = "test"
        settings.LOCAL_LLM_BASE_URL = f"http://localhost:{server.server_port}/v1"
        settings.GROQ_API_KEY = "unused"
        lines = segments("Why now?", "A repeated aside.", "If needed.", "₹25.", "Finally done.")
        _, arc = story_cut.story(lines, 0, 10, "groq")
        self.assertEqual(arc["provider"], "loopback")
        self.assertEqual([x["line"] for x in arc["cuts"]], [1])
        clips = segments("We began the project during spring.", "The first frost arrived in October.")
        selected = select_clips_with_ai({"segments": clips}, requested_count=1, min_len=1, max_len=2)
        self.assertEqual(selected[0]["start"], 2)
        _, arc = story_cut.story(lines, 0, 10, "local")
        self.assertEqual(arc["method"], "local")
        self.assertEqual(calls, [("/v1/chat/completions", "unit", "Bearer test")]*3)

    def test_invalid_ranking(self):
        clips = [dict(hook_text="start", description="end")]*2
        with patch.object(local_llm, "ask", return_value='{"order":[1,1]}'):
            self.assertEqual(local_llm.rerank(clips, ""), clips)
