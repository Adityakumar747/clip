from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import shutil

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.pipeline.story_beats import beats, stock_choices
from app.pipeline.visual_stock import _subjects, _actions


class VisualStockTests(TestCase):
    def test_confidence_and_product_reveal(self):
        detections=[{},{"person":.47},{"bottle":.63},{"bottle":.58}]
        objects=_subjects(detections)
        self.assertEqual(objects,{"bottle":.63})
        self.assertIn("reveal",_actions(detections,objects,.06))
        self.assertNotIn("riding",_actions(detections,objects,.06))

    def test_ranking_and_review(self):
        rows=beats([dict(start=0,end=2,text="यह मोबाइल फोन है।")],[(0,2)])
        blurry=dict(tags="phone",visual=dict(objects={},quality=.1))
        close=dict(tags="phone",visual=dict(objects={"cell phone":.82},quality=.7))
        rejected=dict(tags="blue",visual=close["visual"])
        self.assertEqual(stock_choices(rows,[rejected],1),[])
        self.assertEqual(stock_choices(rows,[blurry,close],1)[0]["local"],close)
        self.assertEqual(stock_choices(rows,[dict(tags="phone")],1)[0]["query"],"phone")

    def test_real_object_analysis_and_opt_in(self):
        api="/api/broll-catalog"
        with TemporaryDirectory() as folder, patch.object(settings,"STORAGE_DIR",folder):
            client=TestClient(app)
            self.addCleanup(client.close)
            file=Path(folder)/"broll_cache"/("a"*32+".mp4")
            file.parent.mkdir()
            shutil.copyfile(Path(__file__).parent/"assets/broll/typing_keyboard_coding_laptop.mp4",file)
            item={"filename":file.name}
            self.assertEqual(client.post(api+"/analyze",json={"filename":"../x.mp4"}).status_code,422)
            result=client.post(api+"/analyze",json=item)
            self.assertEqual(result.status_code,200,result.text)
            data=result.json()
            self.assertIn("keyboard",data["objects"])
            self.assertIn("typing",data["actions"])
            self.assertEqual(client.get(api).json(),[])
            save=client.post(api,json=dict(**item,tags=data["tags"],credit="Test source"))
            self.assertEqual(save.status_code,200)
            self.assertEqual(client.get(api).json()[0]["visual"],data)
            self.assertEqual(client.delete(api,params=item).status_code,200)
            self.assertEqual(client.get(api).json(),[])
