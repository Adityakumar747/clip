import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.pipeline.base_cache import encode_base
from app.pipeline.director_retry import retry_cutaway
from app.pipeline.director_review import review
from app.pipeline.title_fx import ROOT, TitleFX, script


class TestDraft(unittest.TestCase):
    def setUp(self):
        self.folder=Path(self.enterContext(TemporaryDirectory()))
        self.output=self.folder/"result.mp4"

    def test_cache(self):
        source=self.folder/"source.mp4"
        source.write_bytes(b"asset")
        cache=self.folder/"cache"
        def call(cmd,**kwargs):
            Path(cmd[-1]).write_bytes(b"encoded")
            return subprocess.CompletedProcess(cmd,0)
        with patch("app.pipeline.base_cache.subprocess.run",side_effect=call) as invoke:
            cmd=["ffmpeg","-vf","scale=20:20",str(self.output)]
            encode_base(cmd,source,cache)
            encode_base([*cmd[:-1],str(self.folder/"other.mp4")],source,cache)
            self.assertEqual(invoke.call_count,1)
            encode_base(["ffmpeg","-vf","scale=30:30",str(self.output)],source,cache)
            source.write_bytes(b"replacement")
            encode_base(cmd,source,cache)
            self.assertEqual(invoke.call_count,3)

    def test_illustrations(self):
        variants=[script(TitleFX(text="Title",editorial=True,motif=m)) for m in
                  ("study","notes","finance","career","travel")]
        self.assertEqual(len(set(variants)),5)

    def test_black_recovery_and_locks(self):
        def video(path, black):
            cmd=["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=200x320:rate=30:duration=3",
                 "-f","lavfi","-i","sine=frequency=660:duration=3"]
            if black:
                cmd+=["-vf","drawbox=color=black:t=fill:enable='between(t,1,2)'"]
            subprocess.run([*cmd,"-c:v","libx264","-c:a","aac","-y",str(path)],check=True)
        video(self.output,True)
        shot=dict(id="direct_roll_0",start=.9,end=2.2,filepath=str(ROOT/"assets/broll/office_job_illustration.mp4"))
        plan=dict(layers=dict(broll=True),creative_director=dict(scenes=[]),broll=[shot],locks=dict(broll=True))
        clip=dict(speed=1,edit_plan=plan,duration=3)
        observed=review(self.output,plan)
        self.assertIn("render_black",[x["code"] for x in observed["issues"]])
        self.assertIs(retry_cutaway(self.output,clip,observed,lambda *_: self.fail()),observed)
        plan["locks"]={}
        result=retry_cutaway(self.output,clip,observed,lambda trial,path:video(path,False))
        self.assertEqual(result["status"],"pass")
        self.assertEqual(clip["edit_plan"]["broll"],[])
        self.assertEqual(review(self.output,plan)["status"],"pass")
