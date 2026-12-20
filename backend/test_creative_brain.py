"""Creative Director tests require neither footage nor API keys."""
import unittest
from unittest.mock import patch
from app.pipeline.creative_brain import direct

SOURCE = [
    dict(start=0, end=3, text="Why did I quit?"),
    dict(start=3, end=7, text="लेकिन शहर में अकेला हूँ।"),
    dict(start=7, end=10, text="DELETE THIS"),
    dict(start=10, end=16, text="Isliye maine coding aur photography seekhi."),
]


class CreativeBrainTests(unittest.TestCase):
    def setUp(self):
        model = patch("app.pipeline.creative_brain.local_llm")
        self.addCleanup(model.stop)
        client = model.start()
        self.configured = client.configured
        self.configured.return_value = False
        self.ask = client.ask

    def plan(self):
        return direct(SOURCE, [(0, 7), (10, 16)], 1)

    def test_multilingual(self):
        plan = self.plan()
        self.assertEqual(plan["status"], "offline")
        hook, contrast, reveal = plan["scenes"]
        self.assertEqual(hook["query"], "")
        self.assertEqual(contrast["motion"], "contrast")
        self.assertEqual(contrast["query"], "city skyline")
        self.assertEqual(reveal["role"], "reveal")
        self.assertEqual(reveal["sound"], "bell")
        self.assertEqual(reveal["start"], 7)
        self.assertEqual(reveal["end"], 13)
        self.ask.assert_not_called()

    def test_speed_and_spacing(self):
        scenes = direct(SOURCE, [(0, 7), (10, 16)], 2)["scenes"]
        self.assertEqual(scenes[-1]["end"], 6.5)
        self.assertEqual(scenes[1]["sound"], "none")
        self.assertEqual(scenes[-1]["query"], "")
        with self.assertRaises(ValueError):
            direct([], [], 0)

    def test_local_directives(self):
        self.configured.return_value = True
        self.ask.return_value = '{"edits":[[2,0,1,"focus","whoosh"]]}'
        plan = self.plan()
        self.assertEqual(plan["status"], "local_model")
        self.assertEqual(plan["scenes"][2]["query"], "typing laptop")
        self.assertEqual(plan["scenes"][2]["sound"], "whoosh")
        self.assertNotIn("DELETE THIS", self.ask.call_args.args[0])

    def test_invalid_plan_is_atomic(self):
        expected = self.plan()["scenes"]
        self.configured.return_value = True
        for raw in ["broken", '{"edits":[[2,0,99,"focus","hit"]]}',
                    '{"edits":[[2,0,1,"focus","hit"],[1,-1,-1,"shell","pop"]]}']:
            self.ask.return_value = raw
            plan = self.plan()
            self.assertEqual(plan["status"], "fallback")
            self.assertEqual(plan["scenes"], expected)

    def test_empty_or_unrelated(self):
        self.assertEqual(direct([], [], 1)["scenes"], [])
        scenes = direct([dict(start=0,end=4,text="Start here."),
                         dict(start=4,end=7,text="The recipe needs vinegar.")], [(0,7)], 1)["scenes"]
        self.assertFalse(any(scene["query"] for scene in scenes))
