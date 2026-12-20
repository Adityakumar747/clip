"""Targeted regressions for topic search, titles, language handling and monitored feeds."""
import tempfile
import unittest
from unittest.mock import patch
from app.config import settings
from app.pipeline.story_cut import local_shorts,title_layers
from app.pipeline.transcriber import apply_glossary,local_language,_romanize
from app.pipeline.publisher import watch


class RegressionTests(unittest.TestCase):
    def test_protected_claims(self):
        for line in ["Never buy this phone.", "Yeh phone mat lena.", "यह फोन मत खरीदो।","Do not pay 500 rupees."]:
            words=[{"word":t,"start":i*.25} for i,t in enumerate(line.split())]
            segments=[dict(start=0,end=3,text=line,words=words)]
            template=dict(start=.65,seconds=1,auto_text=True)
            items=title_layers([template],segments,[(0,3)],1)
            self.assertEqual(items[0]["text"],line.strip(".।").upper())
            self.assertEqual(title_layers([dict(template,start=0)],segments,[(.51,3)],1),[])

    def test_long_source(self):
        segments=[]
        for minute in range(60):
            start=minute*60
            segments.extend([
                dict(start=start,end=start+7,text=f"How do you photograph portraits in room {minute}?"),
                dict(start=start+7,end=start+18,text="Move the light closer because the background should stay dark."),
                dict(start=start+19,end=start+33,text="Here is the next test, but"),
            ])
        picked=local_shorts(segments,3,15,25,"portrait lighting")
        self.assertEqual(len(picked),3)
        self.assertTrue(all(c["end"]-c["start"]==18 for c in picked))
        self.assertEqual(local_shorts(segments,3,15,25,"pottery"),[])
        self.assertEqual(local_shorts(segments,3,15,25,"the of"),[])
        self.assertEqual(local_shorts([dict(start=0,end=16,text="123 7 1 12 13 55 40 60 50?")],1,15,25),[])
        complete=[dict(start=0,end=16,text="How do you launch a podcast? Start with an interview and a microphone.")]
        self.assertEqual(len(local_shorts(complete,1,15,20)),1)

    def test_explicit_hinglish_and_dictionary(self):
        self.assertIsNone(local_language("auto"))
        self.assertIsNone(local_language("hinglish"))
        from unittest.mock import Mock
        from types import SimpleNamespace
        from app.pipeline.transcriber import local_segments
        model=Mock()
        model.transcribe.side_effect=[
            ([SimpleNamespace(text="తెలుగు")],SimpleNamespace(language="hi")),
            ([SimpleNamespace(text="camera रखो")],SimpleNamespace(language="hi"))]
        words,_=local_segments(model,"take.wav","hinglish")
        self.assertEqual(words[0].text,"camera रखो")
        self.assertEqual(model.transcribe.call_args.kwargs["language"],"hi")
        self.assertEqual(_romanize("कैमरा लाइट रिकॉर्ड"),"camera light record")
        transcript={"language":"hinglish","segments":[dict(start=0,end=2,text="My klaaint paid 500.")]}
        self.assertEqual(apply_glossary(transcript,{"klaaint":"client"})["text"],"My client paid 500.")

    def test_watch(self):
        channel="UC"+"a"*22
        video="a"*11
        data=f"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015">
        <title>Studio</title><entry><yt:videoId>{video}</yt:videoId><yt:channelId>{channel}</yt:channelId>
        <title>Portrait tips</title><published>2026-12-17</published></entry></feed>""".encode()
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(settings,STORAGE_DIR=tmp,DISABLE_PUBLISHING=False), \
                patch.object(watch,"HTTPSConnection") as network:
            response=network.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=data
            watch.scan_due()
            network.assert_not_called()
            subscribed=watch.follow(watch.Follow(channel=channel))
            self.assertEqual(subscribed["entries"][0]["video"],video)
            watch.refresh(channel)
            self.assertEqual(len(watch.inbox()["entries"]),1)
            watch.hide(channel,video)
            watch.refresh(channel)
            self.assertEqual(watch.inbox()["entries"],[])
            self.assertFalse(watch.stop(channel)["channels"])
