"""Offline checks. No provider account, server startup or user database required."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, MagicMock

from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.main import app
from app.pipeline.publisher import scheduler, instagram, youtube


class PublishingTests(TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(TemporaryDirectory()))
        stack.enter_context(patch.object(settings, "STORAGE_DIR", str(root)))
        stack.enter_context(patch.object(db, "DB_PATH", str(root / "test.db")))
        self.upload = stack.enter_context(patch.object(scheduler, "upload_youtube_short"))
        self.upload.return_value = {"success": True, "mode": "live", "remote_id": "example"}
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.path = root / "rendered_shorts" / "clip.mp4"
        self.path.parent.mkdir()
        self.path.write_bytes(b"local video")
        self.video = db.save_rendered_video("test", "hi", "Test", "", str(self.path), 10, "test", [], {})
        self.channel = db.save_channel("youtube", "Sample", credentials={
            "client_id": "test", "client_secret": "test", "refresh_token": "sensitive"})
        self.request = {"video_ids": [self.video], "channel_id": self.channel, "time_slot": "immediate",
                        "approved": True}

    def schedule(self):
        result = self.client.post("/api/publisher/queue", json=self.request)
        self.assertEqual(200, result.status_code, result.text)
        return result.json()["queue_ids"][0]

    def test_opt_in_and_legacy(self):
        self.assertNotIn("sensitive", self.client.get("/api/publisher/channels").text)
        self.assertFalse(scheduler.get_status()["active"])
        scheduler.schedule_bulk_videos([self.video], time_slot="immediate")
        self.schedule()
        self.assertEqual([], scheduler.run_due_scheduled_uploads())
        self.client.post("/api/publisher/automation", json={"enabled": True}).raise_for_status()
        self.assertEqual(1, len(scheduler.run_due_scheduled_uploads()))
        self.assertEqual([], scheduler.run_due_scheduled_uploads())
        self.assertEqual(1, scheduler.get_status()["draft_count"])
        self.upload.assert_called_once()

    def test_claim_and_duplicate(self):
        qid = self.schedule()
        self.assertEqual(400, self.client.post("/api/publisher/queue", json=self.request).status_code)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: scheduler.process_queue_item({"id": qid}, manual=True), range(4)))
        self.assertEqual(1, sum(x["status"] == "published" for x in results))
        self.upload.assert_called_once()

    def test_modified_video_refused(self):
        qid = self.schedule()
        self.path.write_bytes(b"edited")
        result = scheduler.process_queue_item({"id": qid}, manual=True)
        self.assertEqual("failed", result["status"])
        self.upload.assert_not_called()

    def test_timezone_and_future(self):
        with patch.object(scheduler, "_now", return_value=datetime(2026, 1, 1, tzinfo=timezone.utc)):
            self.assertEqual("2026-01-01T16:30:00+00:00", scheduler.slots(1, "daily_10pm")[0])
            self.assertRaises(ValueError, scheduler.slots, 2, "custom", None, -3)
            self.request["time_slot"] = "daily_10pm"
            self.schedule()
            scheduler.set_enabled(True)
            self.assertEqual([], scheduler.run_due_scheduled_uploads())

    def test_uncertain_no_repost(self):
        self.upload.side_effect = TimeoutError("sensitive")
        qid = self.schedule()
        self.assertEqual(422, self.client.post(f"/api/publisher/queue/{qid}/run").status_code)
        scheduler.set_enabled(True)
        scheduler.run_due_scheduled_uploads()
        self.assertEqual("uncertain", db.list_publish_queue()[0]["status"])
        self.assertNotIn("sensitive", self.client.get("/api/publisher/queue").text)
        self.assertEqual(400, self.client.post("/api/publisher/queue", json=self.request).status_code)
        self.assertEqual([], scheduler.run_due_scheduled_uploads())

    def test_verified_metrics(self):
        qid = self.schedule()
        self.client.post(f"/api/publisher/queue/{qid}/run", json={"confirmed": True}).raise_for_status()
        with patch.object(youtube, "client") as api:
            api.return_value.videos.return_value.list.return_value.execute.return_value = {
                "items": [{"id": "example", "statistics": {"viewCount": "75", "likeCount": "8"}}]}
            self.assertEqual(1, self.client.post("/api/analytics/sync").json()["updated"])
        data = self.client.get("/api/analytics/summary").json()
        self.assertEqual(75, data["posts"][0]["metrics"]["views"])
        self.assertIsNone(data["posts"][0]["metrics"]["comments"])

    def test_instagram_wait_and_live_id(self):
        def response(data):
            obj = MagicMock()
            obj.json.return_value = data
            return obj

        credentials = json.dumps({"ig_user_id": "123", "access_token": "secret"})
        with patch.object(instagram.httpx, "post") as post, patch.object(instagram, "get_media") as get:
            post.side_effect = [response({"id": "12"}), response({"success": True}), response({"id": "1234"})]
            get.side_effect = [{"status_code": "FINISHED"}, {"permalink": "https://www.instagram.com/reel/test/"}]
            result = instagram.publish_instagram_reel(str(self.path), "Hello", credentials)
            self.assertEqual("1234", result["remote_id"])
            self.assertEqual({"creation_id": "12"}, post.call_args.kwargs["data"])
            post.side_effect = [response({"id": "12"}), response({"success": True})]
            get.side_effect = [{"status_code": "ERROR"}]
            self.assertFalse(instagram.publish_instagram_reel(str(self.path), "Hello", credentials)["success"])
            self.assertEqual(5, post.call_count)

    def test_stored_account_requires_key(self):
        from app.account_storage import unseal
        from contextlib import closing
        with closing(db.get_db_connection()) as conn:
            raw = conn.execute("SELECT credentials_json FROM channels WHERE id=?", (self.channel,)).fetchone()[0]
        self.assertNotIn("sensitive",raw)
        self.assertIn("sensitive",unseal(raw))
        with patch.object(settings,"STUDIO_CREDENTIAL_KEY","unusable"):
            self.assertFalse(db.has_credentials("youtube",raw))
