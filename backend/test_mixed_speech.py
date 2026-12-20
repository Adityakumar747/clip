"""Offline decoding should retain timing and mixed-language vocabulary."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock
from app.pipeline.transcriber import local_segments, _romanize, _romanize_segments

def response(text,confidence):
    return [NS(text=text,words=[NS(probability=confidence)])],NS(language="hi")


class MixedSpeechTests(unittest.TestCase):
    def test_roman_script(self):
        self.assertEqual(_romanize("अगर आप भी २०२७ में कनाडा आने का प्लान कर रहे हो।"),
                         "agar aap bhi 2027 mein Canada aane ka plan kar rahe ho.")
        mapped=_romanize_segments([dict(text="education लोन",words=[dict(word="लोन",start=1,end=2)])])
        self.assertEqual(mapped[0]["words"],[dict(word="loan",start=1,end=2)])

    def test_retry_when_uncertain(self):
        model=Mock()
        model.transcribe.side_effect=[response("बहुत गलत",.13),response("आप कैसे हैं",.7)]
        lines,_=local_segments(model,"audio.wav","hinglish")
        self.assertEqual(lines[0].text,"आप कैसे हैं")
        opts=model.transcribe.call_args.kwargs
        self.assertEqual(opts["language"],"hi")
        self.assertEqual(opts["temperature"],0)
        self.assertGreater(opts["no_repeat_ngram_size"],0)

    def test_loop_guard(self):
        model=Mock()
        model.transcribe.side_effect=[response("है "*8,.93),response("अच्छा है",.9)]
        lines,_=local_segments(model,"audio.wav","hi")
        self.assertEqual(lines[0].text,"अच्छा है")

    def test_keep_better_first_attempt(self):
        model=Mock()
        model.transcribe.side_effect=[response("अच्छा है",.39),response("है",.12)]
        lines,_=local_segments(model,"audio.wav","hi")
        self.assertEqual(lines[0].text,"अच्छा है")
