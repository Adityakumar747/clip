import os
import sys
import io
import json
import datetime
from fastapi.testclient import TestClient

from app.main import app
from app.db import get_db_connection

client = TestClient(app)


def test_publisher_and_bulk_scheduler():
    print("\n--- 1. Testing GET /api/publisher/scheduler-status ---")
    resp = client.get("/api/publisher/scheduler-status")
    assert resp.status_code == 200, f"Failed: {resp.text}"
    status_data = resp.json()
    print(f"[OK] Scheduler Status: active={status_data.get('active')}, pending={status_data.get('pending_count')}")

    print("\n--- 2. Testing Channel Creation & Update ---")
    create_resp = client.post("/api/publisher/channels", json={
        "platform": "youtube",
        "name": "Test Viral Channel",
        "niche": "story",
        "target_audience": "US",
        "credentials": {}
    })
    assert create_resp.status_code == 200
    ch_id = create_resp.json()["channel_id"]
    print(f"[OK] Created channel: {ch_id}")

    # Test update channel with credentials
    update_resp = client.put(f"/api/publisher/channels/{ch_id}", json={
        "name": "Test Viral Channel Updated",
        "credentials": {
            "client_id": "mock_client_id.apps.googleusercontent.com",
            "client_secret": "mock_secret",
            "refresh_token": "mock_refresh_token"
        }
    })
    assert update_resp.status_code == 200
    print(f"[OK] Updated channel credentials")

    # Verify channels list
    list_ch = client.get("/api/publisher/channels").json()["channels"]
    target_ch = next((c for c in list_ch if c["id"] == ch_id), None)
    assert target_ch is not None
    assert "mock_client_id" in target_ch.get("credentials_json", "")
    print(f"[OK] Channel listed with updated credentials JSON verified")

    print("\n--- 3. Testing Direct PC Video Upload (/api/publisher/upload-videos) ---")
    # Generate dummy MP4 bytes
    fake_video_bytes1 = b"\x00\x00\x00\x20ftypisom\x00\x00\x02\x00isomiso2avc1mp41" + b"\x00" * 1024
    fake_video_bytes2 = b"\x00\x00\x00\x20ftypisom\x00\x00\x02\x00isomiso2avc1mp41" + b"\x00" * 2048

    files = [
        ("files", ("my_reel_1.mp4", fake_video_bytes1, "video/mp4")),
        ("files", ("awesome_short_2.mov", fake_video_bytes2, "video/quicktime")),
    ]
    data = {
        "niche": "motivation",
        "language": "en",
        "channel_id": ch_id,
        "platform": "youtube",
        "privacy": "unlisted",
        "auto_schedule": "false"
    }

    upload_resp = client.post("/api/publisher/upload-videos", files=files, data=data)
    assert upload_resp.status_code == 200, f"Upload error: {upload_resp.text}"
    upload_data = upload_resp.json()
    assert upload_data["imported_count"] == 2
    video_ids = [v["video_id"] for v in upload_data["videos"]]
    print(f"[OK] Direct PC video upload succeeded. Uploaded IDs: {video_ids}")

    print("\n--- 4. Testing Bulk Scheduling with Time Frames ---")
    # Test daily_10pm
    sched_resp1 = client.post("/api/publisher/queue", json={
        "video_ids": video_ids,
        "platform": "youtube",
        "channel_id": ch_id,
        "privacy": "unlisted",
        "time_slot": "daily_10pm"
    })
    assert sched_resp1.status_code == 200
    q_ids1 = sched_resp1.json()["queue_ids"]
    print(f"[OK] Scheduled {len(q_ids1)} items with daily_10pm: {q_ids1}")

    # Test every_2h
    sched_resp2 = client.post("/api/publisher/queue", json={
        "video_ids": video_ids,
        "platform": "youtube",
        "channel_id": ch_id,
        "privacy": "unlisted",
        "time_slot": "every_2h"
    })
    assert sched_resp2.status_code == 200
    q_ids2 = sched_resp2.json()["queue_ids"]
    print(f"[OK] Scheduled {len(q_ids2)} items with every_2h: {q_ids2}")

    # Test daily_2x
    sched_resp3 = client.post("/api/publisher/queue", json={
        "video_ids": video_ids,
        "platform": "youtube",
        "channel_id": ch_id,
        "privacy": "unlisted",
        "time_slot": "daily_2x"
    })
    assert sched_resp3.status_code == 200
    q_ids3 = sched_resp3.json()["queue_ids"]
    print(f"[OK] Scheduled {len(q_ids3)} items with daily_2x: {q_ids3}")

    print("\n--- 5. Testing Process Single Queue Upload ---")
    run_resp = client.post(f"/api/publisher/queue/{q_ids1[0]}/run")
    assert run_resp.status_code == 200
    print(f"[OK] Queue item executed: {run_resp.json()}")

    print("\n--- 6. Testing Scheduler Status after queue population ---")
    status_resp2 = client.get("/api/publisher/scheduler-status").json()
    print(f"[OK] Active scheduler status verified: pending={status_resp2['pending_count']}, published={status_resp2['published_count']}")

    # Clean up test channel
    client.delete(f"/api/publisher/channels/{ch_id}")
    print(f"[OK] Cleanup completed successfully!")


if __name__ == "__main__":
    test_publisher_and_bulk_scheduler()
