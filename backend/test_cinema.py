from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from app.pipeline.cinema import write_script,align_titles
from app.pipeline.pack_motion import Pack,plan_pack
from app.pipeline.story_beats import orchestrate

def segment(s):
    words=[dict(word=w,start=i*.65,end=i*.65+.6) for i,w in enumerate(s.split())]
    return dict(text=s,words=words,start=0,end=words[-1]["end"])

class CinemaTests(TestCase):
    def test_cues_follow_trimmed_speech(self):
        source=segment("discard this Canada jaane se pehle education loan aur family savings socho lekin ground reality kya hai India mein career kaise banana chahiye phir bataunga")
        result=plan_pack(Pack(id="lagoon"),[source],[(1.3,source['end'])],1)
        self.assertNotIn("discard",str(result))
        self.assertTrue(result["beats_fx"])
        for cue in result["beats_fx"]:
            self.assertIn(cue["text"],source["text"])
            self.assertTrue(cue["start"]<=result["at"]-2 or cue["start"]>=result["at"]+3.29)
        plan=dict(design=result,title_fx=[dict(start=result["beats_fx"][0]["start"],seconds=1.2)])
        align_titles(plan)
        self.assertFalse(any(abs(b["start"]-plan["title_fx"][0]["start"])<1 for b in result["beats_fx"]))

    def test_script_and_manual(self):
        spec=plan_pack(Pack(id="saffron",at=4,headline="नई शुरुआत",reduced=True),[],[(0,10)],1)
        with TemporaryDirectory() as folder:
            write_script(spec,Path(folder),10)
            script=(Path(folder)/"cinema.ass").read_text(encoding="utf8")
            self.assertIn("नई शुरुआत",script)
            self.assertIn("Noto Sans Devanagari",script)
            self.assertNotIn(r"\move(",script)
        self.assertTrue(spec["manual_at"])

    def test_disabled_emphasis_and_cards(self):
        row=segment("kaise learn editing without expensive courses lekin storytelling kaise improve karein")
        data=plan_pack(Pack(id="lagoon",cards=False,emphasis=False),[row],[(0,8)],1)
        self.assertFalse(data["beats_fx"])
        self.assertFalse(data["cards"])

    def test_restart_requires_unfinished_tail_and_protects_figures(self):
        from app.pipeline.story_cut import story
        def at(t,s):
            row=segment(s)
            for w in row["words"]:
                w["start"]+=t
                w["end"]+=t
            row.update(start=t,end=row["end"]+t)
            return row
        rows=[at(0,"एक कहानी सुनिए।"),at(16,"अपना फैसला करें।"),at(19,"तो चलिए शुरू करते हैं"),at(23,"जो कि")]
        self.assertIn((19,25),story(rows,0,25,"local")[0])
        rows[-1]=at(23,"सिर्फ 40 जो कि")
        self.assertNotIn((19,25),story(rows,0,25,"local")[0])

    def test_turbo_uses_hindi_windows(self):
        from unittest.mock import Mock
        from types import SimpleNamespace
        from app.pipeline.transcriber import local_segments
        model=Mock()
        model.model.n_mels=128
        model.transcribe.return_value=([SimpleNamespace(text="Hindi aur English")],SimpleNamespace(language="hi"))
        local_segments(model,"input.wav","hinglish")
        self.assertEqual(model.transcribe.call_args.kwargs["chunk_length"],16)
        self.assertEqual(model.transcribe.call_args.kwargs["language"],"hi")
