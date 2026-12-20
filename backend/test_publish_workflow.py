"""Isolated calendar, approval and snapshot regression checks. Uses fake providers."""
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.main import app
from app.pipeline.publisher import analytics, calendar, scheduler, youtube, instagram


class PublishWorkflow(TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(TemporaryDirectory()))
        stack.enter_context(patch.multiple(settings, STORAGE_DIR=str(root), DISABLE_PUBLISHING=False,
                                            STUDIO_CREDENTIAL_KEY=""))
        stack.enter_context(patch.object(db, "DB_PATH", str(root / "studio.db")))
        self.media = root / "rendered_shorts"
        self.media.mkdir()
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.now = datetime(2026, 1, 5, 2, 0, tzinfo=timezone.utc)
        for module in (analytics, scheduler):
            stack.enter_context(patch.object(module, "_now", side_effect=lambda: self.now))
        self.upload = stack.enter_context(patch.object(scheduler, "upload_youtube_short",
            return_value={"success": True,"mode":"live","remote_id":"example"}))
        self.reel = stack.enter_context(patch.object(scheduler, "publish_instagram_reel",
            return_value={"success": True,"mode":"live","remote_id":"instagram-example"}))
        self.stats = stack.enter_context(patch.object(youtube,"client"))
        self.instagram_stats = stack.enter_context(patch.object(instagram,"get_media"))
        self.credentials={"client_id":"test","client_secret":"secret","refresh_token":"fake"}
        self.channel=db.save_channel("youtube","Cinema",credentials=self.credentials)
        self.path="/api/publisher/rules/"+self.channel
        self.policy=dict(weekdays=[0,2,4],hours=[9,10,20],daily_cap=2,min_gap=120,
                         timezone="Asia/Kolkata",visibility="private")
        self.video=self.add("first")

    def test_retention_permission_and_repeat_views(self):
        import json
        from contextlib import closing
        from app.pipeline.publisher import retention
        qid=self.book(self.video)[0]
        endpoint="/api/analytics/retention/"+qid
        self.assertEqual(self.client.post(endpoint).status_code,404)
        with closing(db.get_db_connection()) as conn,conn:
            conn.execute("UPDATE publish_queue SET status='published',published_at=?,remote_id=? WHERE id=?",
                         (self.now.isoformat(),"abcd1234567",qid))
        with patch.object(retention,"unseal",return_value="{}"),patch.object(retention,"report_client") as account:
            self.assertEqual(self.client.post(endpoint).status_code,409)
            account.assert_not_called()
        token=json.dumps({"scopes":[retention.REPORT_SCOPE]})
        with patch.object(retention,"unseal",return_value=token),patch.object(retention,"report_client") as account:
            query=account.return_value.reports.return_value.query
            query.return_value.execute.return_value={"rows":[[.75,.2],[.01,1.3],[.02,None]]}
            res=self.client.post(endpoint)
            self.assertEqual(res.json()["points"],[[.01,1.3],[.75,.2]])
            self.assertEqual(query.call_args.kwargs["filters"],"video==abcd1234567")

    def add(self,name,payload=None):
        path=self.media/(name+".mp4")
        path.write_bytes(payload or name.encode())
        return db.save_rendered_video(name,"hi",name,"An opening",str(path),21.3,"podcast",[],
                                      {"template":"studio_depth","aspect_ratio":"9:16"})

    def offer(self,*videos,**changes):
        data=dict(video_ids=list(videos),platform="youtube",channel_id=self.channel,
                  privacy="private",time_slot="immediate",approved=True,timezone_name="Asia/Kolkata")
        return self.client.post("/api/publisher/queue",json={**data,**changes})

    def book(self,*videos,**changes):
        response=self.offer(*videos,**changes)
        self.assertEqual(200,response.status_code,response.text)
        return response.json()["queue_ids"]

    def plan(self,**body):
        response=self.client.post(self.path+"/preview",json=body)
        self.assertEqual(200,response.status_code,response.text)
        return response.json()

    def test_weekly_slots_reject_collisions_and_stale_approvals(self):
        self.assertIsNone(self.client.get(self.path).json())
        self.client.put(self.path,json=self.policy).raise_for_status()
        self.assertEqual(self.policy,self.client.get(self.path).json())
        preview=self.plan(count=3)
        self.assertEqual(["2026-01-05T03:30:00+00:00","2026-01-05T14:30:00+00:00",
                          "2026-01-07T03:30:00+00:00"],preview["dates"])
        self.assertEqual(400,self.offer(self.video).status_code)
        self.assertEqual(400,self.offer(self.video,planned_times=["2026-01-05T03:32:00+00:00"]).status_code)
        first=preview["dates"][:1]
        self.book(self.video,planned_times=first)
        self.assertEqual(400,self.offer(self.add("second"),planned_times=first).status_code)
        self.assertEqual(preview["dates"][1:],self.plan(count=2)["dates"])
        self.client.put(self.path,json={**self.policy,"daily_cap":1}).raise_for_status()
        self.assertEqual(1,scheduler.get_status()["draft_count"])
        self.assertEqual(0,scheduler.get_status()["pending_count"])
        self.client.put(self.path,content="null",headers={"Content-Type":"application/json"}).raise_for_status()
        self.assertIsNone(self.client.get(self.path).json())
        self.upload.assert_not_called()

    def test_missed_slots_hold_and_recover_atomically(self):
        ids=self.book(self.video,self.add("second"))
        self.now+=timedelta(days=2)
        scheduler.set_enabled(True)
        self.assertEqual([],scheduler.run_due_scheduled_uploads())
        status=scheduler.get_status()
        self.assertEqual(set(ids),set(status["missed_ids"]))
        self.assertFalse(status["worker_stale"])
        self.assertIsNone(status["next_scheduled_time"])
        self.upload.assert_not_called()
        plan=self.plan(count=2,missed=ids)
        self.assertTrue(plan["one_time"])
        self.assertEqual(["2026-01-07T06:30:00+00:00","2026-01-07T14:30:00+00:00"],plan["dates"])
        changed=self.client.post(self.path+"/preview",json={"count":2,"missed":ids,"confirm":list(reversed(plan["dates"]))})
        self.assertEqual(409,changed.status_code)
        self.assertEqual(2,scheduler.get_status()["missed_count"])
        self.plan(count=2,missed=ids,confirm=plan["dates"])
        self.assertEqual(0,scheduler.get_status()["missed_count"])
        self.now=datetime.fromisoformat(plan["dates"][0])+timedelta(seconds=6)
        self.assertTrue(scheduler.get_status()["worker_stale"])
        self.assertEqual(1,len(scheduler.run_due_scheduled_uploads()))
        self.upload.assert_called_once()
        self.assertEqual([],scheduler.run_due_scheduled_uploads())

    def test_saved_slots_respect_min_gap_when_worker_wakes_late(self):
        self.client.put(self.path,json={**self.policy,"min_gap":60}).raise_for_status()
        times=self.plan(count=2)["dates"]
        self.book(self.video,self.add("second"),planned_times=times)
        scheduler.set_enabled(True)
        self.now=datetime.fromisoformat(times[0])+timedelta(seconds=12)
        self.assertEqual("published",scheduler.run_due_scheduled_uploads()[0]["result"]["status"])
        self.now=datetime.fromisoformat(times[1])+timedelta(seconds=3)
        self.assertEqual("held",scheduler.run_due_scheduled_uploads()[0]["result"]["status"])
        self.now+=timedelta(seconds=15)
        self.assertEqual("published",scheduler.run_due_scheduled_uploads()[0]["result"]["status"])

    def test_timezone_dst_and_validation(self):
        self.now=datetime(2026,3,8,3,tzinfo=timezone.utc)
        gap=calendar.Policy(hours=[2],timezone="America/New_York")
        self.assertEqual(["2026-03-09T06:00:00+00:00"],calendar.propose(gap,1,self.now,[]))
        for invalid in [dict(hours=[24]),dict(hours=[2,2]),dict(weekdays=[]),
                        dict(weekdays=[7]),dict(timezone="Not/AZone")]:
            self.assertEqual(422,self.client.put(self.path,json={**self.policy,**invalid}).status_code)

    def test_content_duplicates_across_imports_and_channels(self):
        repeated=self.add("renamed",b"first")
        self.assertEqual(400,self.offer(self.video,repeated).status_code)
        self.assertEqual([],db.list_publish_queue())
        self.book(self.video)
        self.assertEqual(400,self.offer(repeated).status_code)
        channel=db.save_channel("youtube","Other",credentials=self.credentials)
        self.book(repeated,channel_id=channel)
        self.assertEqual(2,len(db.list_publish_queue()))
        self.upload.assert_not_called()

    def test_copy_and_visibility_match_review(self):
        qid=self.book(self.video,post_copy={self.video:"My text"})[0]
        self.assertEqual("My text",db.list_publish_queue()[0]["post_copy"])
        with scheduler.transaction() as conn:
            conn.execute("UPDATE publish_queue SET privacy='public' WHERE id=?",(qid,))
        self.assertEqual("failed",scheduler.process_queue_item({"id":qid},manual=True)["status"])
        self.upload.assert_not_called()
        qid=self.book(self.video,post_copy={self.video:"Original"})[0]
        with scheduler.transaction() as conn:
            conn.execute("UPDATE publish_queue SET post_copy='Changed' WHERE id=?",(qid,))
        self.assertEqual("failed",scheduler.process_queue_item({"id":qid},manual=True)["status"])
        self.upload.assert_not_called()

    def test_separate_platform_copy(self):
        qid=self.book(self.video,post_copy={self.video:"Description"})[0]
        scheduler.process_queue_item({"id":qid},manual=True)
        self.assertEqual("Description",self.upload.call_args.kwargs["description"])
        channel=db.save_channel("instagram","Insta",credentials={"ig_user_id":"123","access_token":"fake"})
        qid=self.book(self.video,post_copy={self.video:"Reel caption"},platform="instagram",
                      channel_id=channel,privacy="public")[0]
        scheduler.process_queue_item({"id":qid},manual=True)
        self.assertEqual("Reel caption",self.reel.call_args.args[1])
        self.instagram_stats.return_value={"like_count":15,"comments_count":0}
        analytics.sync()
        metrics=next(p for p in analytics.summary()["posts"] if p["platform"]=="instagram")["metrics"]
        self.assertEqual(0,metrics["comments"])
        self.assertIsNone(metrics["views"])

    def set_views(self,views):
        self.stats.return_value.videos.return_value.list.return_value.execute.return_value={
            "items":[{"id":"example","statistics":{"viewCount":str(views)}}]}

    def test_milestones_opt_in_preserve_old_edit_and_unknown_metrics(self):
        qid=self.book(self.video)[0]
        scheduler.process_queue_item({"id":qid},manual=True)
        db.update_rendered_video(self.video,hook_text="Edited later",duration=42,settings={"template":"new"})
        self.now+=timedelta(hours=24,minutes=1)
        self.set_views(5)
        analytics.sample_due()
        self.stats.assert_not_called()
        self.client.put("/api/publisher/snapshots",json={"enabled":True}).raise_for_status()
        self.assertTrue(analytics.summary()["sampling"])
        analytics.sample_due()
        analytics.sample_due()
        self.stats.assert_called_once()
        self.now+=timedelta(minutes=25)
        self.set_views(8)
        analytics.sync()
        self.now+=timedelta(days=6)
        self.set_views(14)
        analytics.sample_due()
        post=analytics.summary()["posts"][0]
        self.assertEqual("studio_depth",post["context"]["template"])
        self.assertEqual("An opening",post["context"]["hook"])
        self.assertEqual(21.3,post["context"]["duration"])
        self.assertEqual(3,post["sample_count"])
        self.assertEqual(5,post["windows"]["day"]["views"])
        self.assertEqual(14,post["windows"]["week"]["views"])
        self.assertIsNone(post["windows"]["week"]["likes"])
        self.assertEqual([5,8,14],[s["views"] for s in post["history"]])
        self.client.put("/api/publisher/snapshots",json={"enabled":False}).raise_for_status()
        self.assertFalse(analytics.summary()["sampling"])

    def test_late_snapshots_never_backfill_and_failure_preserves_history(self):
        qid=self.book(self.video)[0]
        scheduler.process_queue_item({"id":qid},manual=True)
        self.now+=timedelta(days=4)
        self.set_views(17)
        analytics.sync()
        self.stats.side_effect=ValueError("invalid client")
        self.assertEqual(1,analytics.sync()["unavailable"])
        post=analytics.summary()["posts"][0]
        self.assertEqual(17,post["metrics"]["views"])
        self.assertEqual({"day":None,"week":None},post["windows"])

    def test_disabled_worker_skips_requests_and_snapshot_preference(self):
        with patch.object(settings,"DISABLE_PUBLISHING",True):
            self.assertEqual(409,self.client.put("/api/publisher/snapshots",json={"enabled":True}).status_code)
            self.assertTrue(analytics.summary()["sampling_disabled"])
            analytics.sample_due()
            self.stats.assert_not_called()
