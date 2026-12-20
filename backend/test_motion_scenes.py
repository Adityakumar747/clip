from unittest import TestCase
from unittest.mock import patch
from PIL import Image
from pydantic import ValidationError
from app.pipeline.pack_motion import PACKS, Pack, graphics, SCENES
from app.pipeline.motion_scenes import compose
from app.pipeline.title_fx import TitleFX
from app.assistant import design


class CollectionTests(TestCase):
    def test_valid_catalog(self):
        self.assertEqual(len(set(PACKS)),len(PACKS))
        self.assertGreaterEqual(len(PACKS),32)
        for key in PACKS:
            row,titles=design(key)
            Pack(id=key,cards=row["cards"])
            for layer in titles:
                TitleFX.model_validate(layer)
        with self.assertRaises(ValidationError):
            Pack(id="../invalid")

    def test_all_scenes_and_accessibility(self):
        image=Image.new("RGB",(340,560),"#226699")
        for key in SCENES:
            with self.subTest(key=key):
                layers=list(compose(key,[image],"नए विचार",1,3,True))
                self.assertGreater(len(layers),1)
                for frame,_,_,a,b,dx,dy in layers:
                    self.assertEqual(frame.mode,"RGBA")
                    self.assertTrue(1<=a<b<=3)
                    self.assertEqual((dx,dy),(0,0))

    def test_disabled_and_custom_insert(self):
        self.assertEqual(list(graphics({"id":"fan","cards":False},None,7)),[])
        with patch("app.pipeline.pack_motion.frame_at",return_value=Image.new("RGB",(80,125))):
            layers=list(graphics(dict(id="fan",at=2,headline="My reel"),None,8))
            self.assertEqual(min(row[3] for row in layers),2)
            self.assertLessEqual(max(row[4] for row in layers),3.69)
