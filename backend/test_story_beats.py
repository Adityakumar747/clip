import unittest
from app.pipeline.story_beats import beats, stock_choices, orchestrate
from app.pipeline.story_cut import title_layers
from app.pipeline.pack_motion import Pack, plan_pack


def line(start, text):
    words = [dict(start=start+i*.4,end=start+(i+1)*.4,word=t) for i,t in enumerate(text.split())]
    return dict(start=start,end=words[-1]["end"],text=text,words=words)


class StoryBeatsTests(unittest.TestCase):
    def test_retained_cross_language_clauses(self):
        rows=[line(0,"Why now?"),line(3,"I typed code."),line(6,"लेकिन कीमत बदल गई।"),
              line(9,"Kyunki camera mehenga hai."),line(12,"For example a phone."),line(16,"Follow me.")]
        timeline=beats(rows,[(0,1),(6,18)])
        self.assertEqual([b.role for b in timeline],["hook","contrast","reason","example","cta"])
        self.assertEqual(timeline[1].start,1)
        self.assertEqual(timeline[2].start,4)
        hits=stock_choices(timeline,[dict(tags="typing"),dict(tags="कैमरा"),dict(tags="phone")],3)
        self.assertEqual([q["query"] for q in hits],["phone"])

    def test_local_vocabulary(self):
        from app.privacy import local_scope
        from app.pipeline.transcriber import upload_hint
        name = "abcd1234_Filming_in_Mumbai.mp4"
        self.assertEqual(upload_hint(name,"en",""),"")
        with local_scope(True):
            self.assertEqual(upload_hint(name,"en",""),"Filming in Mumbai.")
            self.assertEqual(upload_hint(name,"en","Personal note"),"Personal note")
            self.assertEqual(upload_hint(name,"auto",""),"")
            self.assertEqual(upload_hint("abcd1234_IMG_4860.mp4","en",""),"")

    def test_opening_content(self):
        s=line(0,"So a total lunar eclipse happens when the sun is near.")
        title=title_layers([dict(auto_text=True,start=0,seconds=2.45)],[s],[(0,5)],1)
        self.assertEqual(title[0]["text"],"TOTAL LUNAR ECLIPSE")

    def test_preserve_condition(self):
        for prefix, expected in [("It spans","240,000 miles"),("It never spans",None)]:
            rows=[line(0,"Hello."),line(10,prefix+" 240,000 miles.")]
            spec=plan_pack(Pack(id="sky",cards=False),rows,[(0,15)],1)
            self.assertEqual(spec.get("accent_word"),expected)

    def test_speed_and_sound(self):
        plan=dict(layers=dict(zooms=True,sfx=True), controls=dict(sfx_intensity="light"),
            title_fx=[dict(start=0,seconds=1.5)],design=dict(at=3,cards=True),
            story=dict(beats=[dict(role="reason",start=16,end=18)]),
            broll=[dict(start=6,end=8,role="example"),dict(start=12,end=14,role="contrast")],
            zooms=[dict(start=12,end=13)])
        orchestrate(plan,20,2)
        self.assertTrue(all(z["start"]>=16 for z in plan["zooms"]))
        self.assertTrue(all(r["end"]<=5.8 or r["start"]>=10.5 for r in plan["broll"]))
        self.assertIn("whoosh",[s["type"] for s in plan["sfx"]])
        plan["layers"]["sfx"]=False
        plan["sfx"]=[]
        orchestrate(plan,20,2)
        self.assertEqual(plan["sfx"],[])
