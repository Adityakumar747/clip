import os
import json
import logging
import datetime
from typing import List, Dict, Any, Optional
from app.db import get_db_connection, update_publish_queue_status, list_publish_queue
from app.pipeline.publisher.youtube import upload_youtube_short
from app.pipeline.publisher.instagram import publish_instagram_reel

logger = logging.getLogger(__name__)


def schedule_bulk_videos(
    video_ids: List[str],
    platform: str = "youtube",
    channel_id: Optional[str] = None,
    privacy: str = "unlisted",
    time_slot: str = "daily_10pm",  # "immediate", "daily_10pm", "daily_8pm", "custom", etc.
    start_date_iso: Optional[str] = None,
    custom_interval_hours: Optional[float] = None
) -> List[str]:
    """
    Enqueues 1 to 100+ videos for automated scheduled publishing.
    Supports immediate drops, hourly cadences, peak daily slots,
    multi-post daily slots (2x/day, 3x/day), and custom intervals.
    """
    queue_ids = []
    conn = get_db_connection()

    base_time = datetime.datetime.now()
    has_explicit_start = False
    if start_date_iso:
        try:
            base_time = datetime.datetime.fromisoformat(start_date_iso)
            has_explicit_start = True
        except Exception:
            pass

    # Peak hour definitions (hour in 24h format)
    DAILY_HOUR_MAP = {
        "daily_9am": 9,
        "daily_12pm": 12,
        "daily_3pm": 15,
        "daily_6pm": 18,
        "daily_8pm": 20,
        "daily_10pm": 22,
    }

    # Hourly interval definitions (in hours)
    HOURLY_MAP = {
        "every_1h": 1.0,
        "every_2h": 2.0,
        "every_3h": 3.0,
        "every_4h": 4.0,
        "every_6h": 6.0,
        "every_12h": 12.0,
    }

    for idx, vid_id in enumerate(video_ids):
        sched_time: Optional[str] = None

        if time_slot == "immediate":
            sched_time = None

        elif time_slot in HOURLY_MAP:
            interval = HOURLY_MAP[time_slot]
            sched_dt = base_time + datetime.timedelta(hours=idx * interval)
            sched_time = sched_dt.isoformat()

        elif time_slot in DAILY_HOUR_MAP:
            target_hour = DAILY_HOUR_MAP[time_slot]
            # If today's target hour has already passed and no explicit future start was given, start tomorrow
            day_offset = idx
            if not has_explicit_start and base_time.hour >= target_hour:
                day_offset += 1
            target_day = base_time.date() + datetime.timedelta(days=day_offset)
            sched_dt = datetime.datetime.combine(target_day, datetime.time(target_hour, 0, 0))
            sched_time = sched_dt.isoformat()

        elif time_slot == "daily_2x":
            # 2 videos per day at 12:00 PM and 8:00 PM
            slots = [12, 20]
            day_num = idx // 2
            slot_idx = idx % 2
            target_hour = slots[slot_idx]
            day_offset = day_num
            if not has_explicit_start and idx == 0 and base_time.hour >= slots[0]:
                if base_time.hour >= slots[1]:
                    day_offset += 1
                else:
                    target_hour = slots[1]
            target_day = base_time.date() + datetime.timedelta(days=day_offset)
            sched_dt = datetime.datetime.combine(target_day, datetime.time(target_hour, 0, 0))
            sched_time = sched_dt.isoformat()

        elif time_slot == "daily_3x":
            # 3 videos per day at 9:00 AM, 3:00 PM, and 9:00 PM
            slots = [9, 15, 21]
            day_num = idx // 3
            slot_idx = idx % 3
            target_hour = slots[slot_idx]
            target_day = base_time.date() + datetime.timedelta(days=day_num)
            sched_dt = datetime.datetime.combine(target_day, datetime.time(target_hour, 0, 0))
            sched_time = sched_dt.isoformat()

        elif time_slot == "custom" and custom_interval_hours:
            sched_dt = base_time + datetime.timedelta(hours=idx * custom_interval_hours)
            sched_time = sched_dt.isoformat()

        else:
            interval = custom_interval_hours or 4.0
            sched_dt = base_time + datetime.timedelta(hours=idx * interval)
            sched_time = sched_dt.isoformat()

        import uuid
        q_id = f"q_{uuid.uuid4().hex[:8]}"
        conn.execute(
            "INSERT INTO publish_queue (id, video_id, channel_id, platform, privacy, scheduled_time, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (q_id, vid_id, channel_id, platform, privacy, sched_time, "pending")
        )
        queue_ids.append(q_id)

    conn.commit()
    conn.close()
    return queue_ids


def process_queue_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """Executes the upload for a single queue item."""
    q_id = item["id"]
    platform = item.get("platform", "youtube")
    privacy = item.get("privacy", "unlisted")
    video_path = item.get("video_path")
    title = item.get("video_title") or "Viral Short"
    tags = ["shorts", "viral", item.get("niche", "story")]

    # Get channel credentials if channel_id is attached
    channel_creds = "{}"
    if item.get("channel_id"):
        conn = get_db_connection()
        ch = conn.execute("SELECT credentials_json FROM channels WHERE id = ?", (item["channel_id"],)).fetchone()
        conn.close()
        if ch and ch["credentials_json"]:
            channel_creds = ch["credentials_json"]

    try:
        update_publish_queue_status(q_id, status="uploading")

        if platform == "youtube":
            res = upload_youtube_short(
                video_path=video_path,
                title=title,
                description=f"Watch this viral story. Like and subscribe for more daily shorts!",
                tags=tags,
                privacy=privacy,
                credentials_json=channel_creds
            )
        else:
            res = publish_instagram_reel(
                video_path=video_path,
                caption=f"{title} 🔥\nFollow for more daily reels!",
                credentials_json=channel_creds
            )

        if res.get("success") and res.get("mode") == "live":
            update_publish_queue_status(
                q_id,
                status="published",
                external_url=res.get("url"),
                log_message=f"Live post uploaded successfully: {res.get('url')}"
            )
            return {"status": "published", "result": res}
        else:
            err_msg = res.get("error") or "Upload could not be verified"
            update_publish_queue_status(
                q_id,
                status="failed",
                log_message=err_msg
            )
            return {"status": "failed", "error": err_msg}

    except Exception as e:
        logger.error(f"Error processing queue item {q_id}: {e}")
        update_publish_queue_status(q_id, status="failed", log_message=str(e))
        return {"status": "failed", "error": str(e)}


def run_due_scheduled_uploads() -> List[Dict[str, Any]]:
    """Checks for due items and executes them."""
    items = list_publish_queue()
    now = datetime.datetime.now()
    results = []

    for item in items:
        if item.get("status") != "pending":
            continue

        sched_str = item.get("scheduled_time")
        is_due = False
        if not sched_str:
            is_due = True
        else:
            try:
                sched_dt = datetime.datetime.fromisoformat(sched_str)
                if sched_dt <= now:
                    is_due = True
            except Exception:
                is_due = True

        if is_due:
            res = process_queue_item(item)
            results.append({"queue_id": item["id"], "result": res})

    return results
