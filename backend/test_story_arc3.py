import unittest
from unittest.mock import patch
from app.pipeline.story_beats import beats
from app.pipeline.story_cut import local_shorts, story


def lines(*texts):
    return [dict(start=i*5,end=i*5+4.9,text=t) for i,t in enumerate(texts)]


class ArcTests(unittest.TestCase):
    def test_unpunctuated_answer(self):
        source=lines("आप कनाडा कैसे गए","मैंने वहाँ पढ़ाई शुरू की","लेकिन पहले आपको लोन चुकाना होगा")
        clips=local_shorts(source,1,7,20,"Canada")
        self.assertEqual((clips[0]["start"],clips[0]["end"]),(0,14.9))
        self.assertFalse(local_shorts(source,1,7,12,"Canada"))

    def test_causal_turns(self):
        text="Paisa kahan gaya kyuki rent badh gaya phir bhi kaam mila isi liye savings bachi"
        words=[dict(word=w,start=i*.3,end=i*.3+.27) for i,w in enumerate(text.split())]
        cues=beats([dict(start=0,end=5,text=text,words=words)],[(0,5)])
        self.assertEqual([b.role for b in cues],["hook","reason","contrast","reveal"])
        self.assertEqual(" ".join(b.text for b in cues),text)

    def test_protect_question_evidence_and_resolution(self):
        source=lines("How did we get here?","Fees cost two lakh.","Because housing is expensive.","I began to save.","Subscribe today.")
        with patch("app.pipeline.story_cut.semantic_plan",return_value={"drop":[0,1,2]}):
            _,arc=story(source,0,25,"local")
        self.assertFalse(arc["cuts"])
        self.assertEqual(arc["payoff"],"I began to save.")

    def test_distant_topics_do_not_merge(self):
        source=lines("क्या आप तैयार हैं","अब आपको काम मिल गया है")
        source[1].update(start=15,end=18)
        self.assertFalse(local_shorts(source,1,10,20))
