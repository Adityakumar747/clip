"""Private reviewer, independent scheduler and storage tests. No network or live workspace."""
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import db, review_identity, space, studio
from app.config import settings
from app.main import app
from app.pipeline.publisher import scheduler
import publish_worker
import review_server


class Distribution(TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        stack.enter_context(patch.multiple(settings, STORAGE_DIR=str(self.root), DISABLE_PUBLISHING=False,
                                            STUDIO_CREDENTIAL_KEY=""))
        database = str(self.root/"studio.db")
        stack.enter_context(patch.object(db,"DB_PATH",database))
        stack.enter_context(patch.object(publish_worker,"DB_PATH",database))
        stack.enter_context(patch.object(studio,"probe_media_info",return_value={"duration":12}))
        self.upload = stack.enter_context(patch.object(scheduler,"upload_youtube_short",
            return_value={"success":True,"mode":"live","remote_id":"example"}))
        self.now = datetime(2026,1,1,tzinfo=timezone.utc)
        stack.enter_context(patch.object(scheduler,"_now",side_effect=lambda:self.now))
        self.client = TestClient(app)
        self.reviewer = TestClient(review_server.app)
        self.addCleanup(self.client.close)
        self.addCleanup(self.reviewer.close)
        self.job = self.root/"abc12345"
        self.job.mkdir()
        (self.job/"job.json").write_text('{"status":"done"}')
        self.clip = self.job/"clip_1.mp4"
        self.clip.write_bytes(b"example")
        self.url = "/api/projects/abc12345/1"
        self.library = self.root/"rendered_shorts"/"copy.mp4"
        self.library.parent.mkdir()
        self.library.write_bytes(self.clip.read_bytes())
        self.video = db.save_rendered_video("test","en","Clip","",str(self.library),12,"test",[],{})
        self.channel = db.save_channel("youtube","Test",credentials={
            "client_id":"test","client_secret":"fake","refresh_token":"fake"})
        self.note = dict(seconds=1,author="Spoof",decision="Approved")

    def invite(self,role="approver",username=""):
        response = self.client.post(self.url+"/share",json={"name":"Client","role":role,"username":username})
        self.assertEqual(200,response.status_code,response.text)
        result = response.json()
        return result, {"Review-Key":result["url"].split("#")[1]}

    def schedule(self):
        return scheduler.schedule_bulk_videos([self.video],channel_id=self.channel,time_slot="immediate",
                                              approved=True)[0]

    def check_worker(self):
        return publish_worker.run(threading.Event(),once=True)

    def test_password_scope_reviewer_identity_and_reimport(self):
        with studio.reviews() as conn:
            review_identity.set_account(conn,"customer","example passphrase")
        info,headers = self.invite(username="customer")
        self.assertIsNone(info["code"])
        for endpoint in ("notes","access","media"):
            self.assertEqual(401,self.reviewer.get("/api/review/"+endpoint,headers=headers).status_code)
        self.assertEqual(404,self.reviewer.get("/api/projects").status_code)
        self.assertEqual(404,self.reviewer.post("/api/publisher/queue").status_code)
        with self.assertRaises(ValueError):
            self.schedule()
        login = "/api/review/login"
        self.assertEqual(403,self.reviewer.post(login,headers=headers,
            json=dict(username="customer",password="wrong")).status_code)
        credentials = dict(username="customer",password="example passphrase")
        headers["Review-Session"] = self.reviewer.post(login,headers=headers,json=credentials).json()["session"]
        _,other = self.invite("viewer","customer")
        other["Review-Session"] = headers["Review-Session"]
        self.assertEqual(401,self.reviewer.get("/api/review/media",headers=other).status_code)
        other["Review-Session"] = self.reviewer.post(login,headers=other,json=credentials).json()["session"]
        self.assertEqual(403,self.reviewer.post("/api/review/notes",headers=other,json=self.note).status_code)
        reply = self.reviewer.post("/api/review/notes",headers=headers,json=self.note)
        self.assertEqual("customer",reply.json()[0]["author"])
        self.schedule()
        changed = dict(self.note,decision="Changes requested",note="New edit")
        self.reviewer.post("/api/review/notes",headers=headers,json=changed).raise_for_status()
        scheduler.set_enabled(True)
        self.assertEqual(0,self.check_worker())
        self.upload.assert_not_called()
        self.assertEqual(1,scheduler.get_status()["failed_count"])
        with studio.reviews() as conn:
            review_identity.set_account(conn,"customer",None)
        self.assertEqual(401,self.reviewer.get("/api/review/media",headers=headers).status_code)
        links = self.client.get(self.url+"/tools").json()["links"]
        events = next(link["events"] for link in links if link["required"])
        self.assertEqual(["Assigned approver","Signed in","Approved","Changes requested"],
                         [e["action"] for e in events])

    def test_changed_render_and_old_copy_need_new_review(self):
        info,headers = self.invite()
        self.reviewer.post("/api/review/notes",headers=headers,json=dict(self.note,code=info["code"])).raise_for_status()
        self.clip.write_bytes(b"recut")
        with self.assertRaises(ValueError):
            self.schedule()
        self.library.write_bytes(self.clip.read_bytes())
        with self.assertRaises(ValueError):
            self.schedule()
        new,headers = self.invite()
        studio.snapshot(new["id"]).write_bytes(b"tampered")
        reply=self.reviewer.post("/api/review/notes",headers=headers,json=dict(self.note,code=new["code"]))
        self.assertEqual(409,reply.status_code)
        self.library.write_bytes(b"example")
        with self.assertRaises(ValueError):
            self.schedule()

    def test_worker_restart_paused_missed_and_disabled(self):
        qid = self.schedule()
        self.assertEqual(0,self.check_worker())
        self.assertFalse(scheduler.get_status()["active"])
        self.assertTrue(scheduler.get_status()["standalone_online"])
        self.now += timedelta(minutes=20)
        self.assertFalse(scheduler.get_status()["standalone_online"])
        scheduler.set_enabled(True)
        self.assertEqual(0,self.check_worker())
        self.assertEqual([qid],scheduler.get_status()["missed_ids"])
        with patch.object(settings,"DISABLE_PUBLISHING",True):
            self.assertEqual(2,self.check_worker())
        self.upload.assert_not_called()

    def test_worker_upload_once(self):
        self.schedule()
        scheduler.set_enabled(True)
        self.assertEqual(0,self.check_worker())
        self.assertEqual([],scheduler.run_due_scheduled_uploads())
        self.upload.assert_called_once()
        self.assertEqual(1,scheduler.get_status()["published_count"])

    def test_cleanup_rechecks_protected_and_replaced_files(self):
        approval,_ = self.invite()
        guest,_ = self.invite("viewer")
        active,_ = self.invite("commenter")
        with studio.reviews() as conn:
            conn.execute("UPDATE shares SET expires=0 WHERE id!=?",(active["id"],))
        preview = self.job/"editor.mp4"
        preview.write_bytes(b"cache")
        (self.job/"source.mp4").write_bytes(b"source")
        temp = self.job/("all_clips_abc12345.zip."+"a"*32)
        temp.write_bytes(b"old")
        then = time.time()-space.WEEK-10
        for path in [preview,temp,*self.root.glob("review_media/*.mp4")]:
            os.utime(path,(then,then))
        with patch.object(space.shutil,"disk_usage") as usage:
            usage.return_value.free=2
            report=self.client.get("/api/storage").json()
            self.assertGreater(report["headroom"][self.job.name],report["free"])
        self.assertTrue(studio.snapshot(guest["id"]).exists())
        self.assertEqual(3,sum(not entry["protected_by"] for entry in report["cache"]))
        temp.write_bytes(b"new export")
        payload={"ids":[entry["id"] for entry in report["cache"]]}
        self.assertEqual(422,self.client.post("/api/storage/cleanup",json=payload).status_code)
        payload["confirm"]=True
        result=self.client.post("/api/storage/cleanup",json=payload).json()
        self.assertEqual(12,result["recovered"])
        self.assertFalse(preview.exists())
        self.assertFalse(studio.snapshot(guest["id"]).exists())
        for path in (self.clip,temp,studio.snapshot(active["id"]),studio.snapshot(approval["id"])):
            self.assertTrue(path.exists())
