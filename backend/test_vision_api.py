import unittest
from unittest.mock import patch
from urllib.parse import urlparse

from app.config import settings
from app.privacy import local_scope
from app.pipeline.vision_api import chat, configured


class VisionAPITests(unittest.TestCase):
    image="data:image/jpeg;base64,YWJj"
    def setUp(self):
        self.enterContext(patch.multiple(settings, OPENAI_API_KEY="o-key", GROQ_API_KEY="g-key",
                                         ANTHROPIC_API_KEY="a-key", GEMINI_API_KEY="m-key",
                                         OPENAI_VISION_MODEL="gpt-test", GROQ_VISION_MODEL="qwen/unit-test",
                                         ANTHROPIC_VISION_MODEL="claude-test", GEMINI_VISION_MODEL="gemini-test"))
        self.send=self.enterContext(patch("app.pipeline.vision_api.requests.post"))
        self.send.return_value.status_code=200

    def test_images(self):
        cases={
            "groq":("api.groq.com", "g-key", {"choices":[{"message":{"content":"{}"}}]}),
            "openai":("api.openai.com","o-key",{"output":[{"type":"reasoning"},
                        {"type":"message","content":[{"type":"output_text","text":"{}"}]}]}),
            "gemini":("generativelanguage.googleapis.com","m-key",{"candidates":[{"content":{"parts":[
                       {"thought":True,"text":"ignore"},{"text":"{}"}]}}]}),
            "anthropic":("api.anthropic.com","a-key",{"content":[{"type":"text","text":"```json\n{}\n```"}]})}
        self.assertEqual(set(configured()),set(cases))
        for provider,(host,key,response) in cases.items():
            with self.subTest(provider=provider):
                self.send.return_value.json.return_value=response
                self.assertEqual(chat(provider,"Return JSON",self.image),("{}",configured()[provider]))
                args,kwargs=self.send.call_args
                self.assertEqual(urlparse(args[0]).hostname,host)
                self.assertFalse(kwargs["allow_redirects"])
                self.assertIn(key,str(kwargs["headers"]))
                self.assertNotIn(key,str(args)+str(kwargs["json"]))
                self.assertIn("YWJj",str(kwargs["json"]))

    def test_local_only(self):
        with local_scope(True):
            for provider in configured():
                with self.assertRaises(ValueError):
                    chat(provider,"",self.image)
        self.send.assert_not_called()

    def test_boundary(self):
        settings.GEMINI_VISION_MODEL="../redirect"
        settings.OPENAI_API_KEY=" "
        self.assertEqual(set(configured()),{"groq","anthropic"})
        for provider,image in [("gemini",self.image),("openai",self.image),("unknown",self.image),
                               ("anthropic","https://example.org/frame.jpg")]:
            with self.assertRaises(ValueError):
                chat(provider,"",image)
        self.send.assert_not_called()

    def test_no_redirect_or_fallback(self):
        self.send.return_value.status_code=302
        with self.assertRaises(ValueError):
            chat("groq","",self.image)
        self.send.assert_called_once()
