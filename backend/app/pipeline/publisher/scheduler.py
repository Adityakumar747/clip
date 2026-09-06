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
    time_slot: str = "daily_10pm",  # "immediate", "daily_10pm", "daily_8pm", "custom"
    start_date_iso: Optional[str] = None
) -> List[str]:
    """
    Enqueues 1 to 50 videos for automated scheduled publishing.
    Supports bulk unlisted drop or daily time slots (e.g. 1 video per day at 10:00 PM).
    """
    queue_ids = []
    conn = get_db_connection()

    base_time = datetime.datetime.now()
    if start_date_iso:
        try:
            base_time = datetime.datetime.fromisoformat(start_date_iso)
        except Exception:
            pass

    for idx, vid_id in enumerate(video_ids):
        # Calculate target schedule time
        if time_slot == "immediate":
            sched_time = None
        elif time_slot == "daily_10pm":
            target_day = base_time.date() + datetime.timedelta(days=idx)
            sched_dt = datetime.datetime.combine(target_day, datetime.time(22, 0, 0))
            sched_time = sched_dt.isoformat()
        elif time_slot == "daily_8pm":
            target_day = base_time.date() + datetime.timedelta(days=idx)
            sched_dt = datetime.datetime.combine(target_day, datetime.time(20, 0, 0))
            sched_time = sched_dt.isoformat()
        else:
            sched_time = (base_time + datetime.timedelta(hours=idx * 4)).isoformat()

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

        if res.get("success"):
            update_publish_queue_status(
                q_id,
                status="published",
                external_url=res.get("url"),
                log_message=f"Published successfully ({res.get('mode')})"
            )
            return {"status": "published", "result": res}
        else:
            update_publish_queue_status(
                q_id,
                status="failed",
                log_message=res.get("error", "Unknown upload error")
            )
            return {"status": "failed", "error": res.get("error")}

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
