"""Local publish queue. Only explicitly approved renders can leave this machine."""
import hashlib
import json
import logging
import math
import shutil
import sqlite3
import tempfile
import uuid
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.config import settings
from app.account_storage import unseal
from app.db import get_db_connection, has_credentials, list_publish_queue
from app.pipeline.publisher.youtube import upload_youtube_short
from app.pipeline.publisher.instagram import publish_instagram_reel

logger = logging.getLogger(__name__)
UTC = timezone.utc
DAILY = {
    "daily_9am": [9], "daily_12pm": [12], "daily_3pm": [15], "daily_6pm": [18],
    "daily_8pm": [20], "daily_10pm": [22], "daily_2x": [12, 20], "daily_3x": [9, 15, 21],
}
HOURLY = {f"every_{i}h": i for i in (1, 2, 3, 4, 6, 12, 24)}
UNKNOWN = "Upload result unknown. Check the account before scheduling this video again."
GRACE = timedelta(minutes=15)


@contextmanager
def transaction():
    with closing(get_db_connection()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        yield conn


def _now():
    return datetime.now(UTC)


def _utc(value):
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo:
            return dt.astimezone(UTC)
    except (ValueError, TypeError, AttributeError, OverflowError):
        pass
    raise ValueError("Use a valid date and time with a UTC offset.")


def slots(count, time_slot, start_date_iso=None, custom_interval_hours=None, timezone_name="Asia/Kolkata"):
    if not 1 <= count <= 100:
        raise ValueError("Select between 1 and 100 videos.")
    try:
        zone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        raise ValueError("Choose a valid time zone.") from None
    now = _now()
    if time_slot == "immediate":
        return [now.isoformat()] * count
    start = _utc(start_date_iso) if start_date_iso else now
    if start < now:
        raise ValueError("Choose a future start time.")
    if time_slot in DAILY:
        date = start.astimezone(zone).date()
        result = []
        while len(result) < count:
            for hour in DAILY[time_slot]:
                t = datetime(date.year, date.month, date.day, hour, tzinfo=zone).astimezone(UTC)
                if t >= start:
                    result.append(t.isoformat())
            date += timedelta(days=1)
        return result[:count]
    interval = custom_interval_hours if time_slot == "custom" else HOURLY.get(time_slot)
    if interval is None or not math.isfinite(interval) or not 1/60 <= interval <= 8760:
        raise ValueError("Choose a schedule with an interval of 1 minute to 1 year.")
    try:
        return [(start + timedelta(hours=i*interval)).isoformat() for i in range(count)]
    except OverflowError:
        raise ValueError("Choose a shorter schedule.") from None


def _media(row):
    if not row["video_path"]:
        raise ValueError("This video is missing from the library.")
    path = Path(row["video_path"]).resolve()
    folder = (Path(settings.STORAGE_DIR) / "rendered_shorts").resolve()
    if (not path.is_relative_to(folder) or not path.is_file() or not path.stat().st_size
            or path.suffix.lower() not in {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}):
        raise ValueError("Import the video into the publisher library before scheduling.")
    return path


def _fingerprint(row, path, post_copy="", destination=None):
    digest = hashlib.sha256(json.dumps(
        [row["title"], row["name"], row["credentials_json"]],
        ensure_ascii=False).encode("utf8"))
    if post_copy:
        digest.update(json.dumps(post_copy).encode("utf8"))
    if destination:
        digest.update(json.dumps(destination).encode("utf8"))
    media = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
            media.update(block)
    return ("v2:" if destination else "") + digest.hexdigest(), media.hexdigest()


def _details(conn, video_id, channel_id, platform):
    row = conn.execute("""
        SELECT v.video_path, v.title, v.custom_settings_json, v.hook_text, v.niche, v.language,
               v.project_id, v.duration, c.credentials_json, c.name, c.is_active
        FROM rendered_videos v CROSS JOIN channels c
        WHERE v.id=? AND c.id=? AND c.platform=?
    """, (video_id, channel_id, platform)).fetchone()
    if not row or not row["is_active"] or not has_credentials(platform, row["credentials_json"]):
        raise ValueError("Choose a video and connect a matching account before scheduling.")
    if platform == "instagram" and _media(row).suffix.lower() not in {".mp4", ".mov"}:
        raise ValueError("Instagram requires MP4 or MOV.")
    return {**row, "credentials_json":unseal(row["credentials_json"])}


def ensure_review(row,media_hash,size):
    from app.studio import require_signoff
    metadata=json.loads(row["custom_settings_json"] or "{}")
    linked=metadata.get("source")=="clipping_job"
    require_signoff(metadata.get("job_id") if linked else None,
                    metadata.get("clip_index") if linked else None,media_hash,size)


def _edit_context(row):
    """Bind reporting to the reviewed edit, even if the library is later changed."""
    meta = json.loads(row["custom_settings_json"] or "{}")
    return json.dumps(dict(hook=row["hook_text"], niche=row["niche"], language=row["language"],
                           duration=row["duration"], project=row["project_id"],
                           template=meta.get("template") or meta.get("subtitle_style"),
                           ratio=meta.get("aspect_ratio"), clip_index=meta.get("clip_index")))


def schedule_bulk_videos(video_ids, platform="youtube", channel_id=None, privacy="unlisted",
                         time_slot="daily_10pm", start_date_iso=None, custom_interval_hours=None,
                         timezone_name="Asia/Kolkata", approved=False, planned_times=None, post_copy=None):
    """Legacy import flows create drafts. Approval binds the exact media and destination."""
    if len(set(video_ids)) != len(video_ids):
        raise ValueError("A video was selected twice.")
    if platform not in {"youtube", "instagram"} or privacy not in {"unlisted", "private", "public"}:
        raise ValueError("Invalid platform or visibility.")
    if approved and platform == "instagram" and privacy != "public":
        raise ValueError("Instagram Reels require public visibility.")
    dates = slots(len(video_ids), time_slot, start_date_iso, custom_interval_hours, timezone_name)
    if planned_times is not None:
        if not approved or len(planned_times)!=len(dates):
            raise ValueError("Preview and approve a slot for each video.")
        dates=[_utc(x).isoformat() for x in planned_times]
    entries = []
    with closing(get_db_connection()) as conn:
        for vid, date in zip(video_ids, dates):
            approval = title = name = media_hash = context = None
            copy_text=(post_copy or {}).get(vid,"").strip()
            if len(copy_text)>2000:
                raise ValueError("Post description exceeds 2,000 characters.")
            if approved:
                row = _details(conn, vid, channel_id, platform)
                path = _media(row)
                approval, media_hash = _fingerprint(row, path, copy_text, [platform, channel_id, privacy])
                context = _edit_context(row)
                ensure_review(row,media_hash,path.stat().st_size)
                title, name = row["title"], row["name"]
            elif not conn.execute("SELECT 1 FROM rendered_videos WHERE id=?", (vid,)).fetchone():
                raise ValueError("Video not found.")
            entries.append((f"q_{uuid.uuid4().hex}", vid, channel_id, platform, privacy, date,
                            timezone_name, approval, title, name, media_hash, copy_text, context))
    try:
        with transaction() as conn:
            from app.pipeline.publisher.calendar import allocate
            policy=allocate(conn,channel_id,planned_times,dates,timezone_name) if approved else None
            conn.executemany("""INSERT INTO publish_queue
                (id, video_id, channel_id, platform, privacy, scheduled_time, timezone,
                 approval, posted_title, posted_channel,media_hash,post_copy,post_context,policy)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                 [(*entry,policy) for entry in entries])
    except sqlite3.IntegrityError:
        raise ValueError("The same video is already in this batch or on this channel. Check pending, posted and uncertain uploads.") from None
    return [row[0] for row in entries]


def enabled(conn):
    if settings.DISABLE_PUBLISHING:
        return False
    return bool(conn.execute("SELECT enabled FROM publisher_settings WHERE id=1").fetchone()[0])


def set_enabled(value):
    with transaction() as conn:
        conn.execute("UPDATE publisher_settings SET enabled=? WHERE id=1", (int(value),))


def get_status():
    queue = list_publish_queue()
    pending = [q for q in queue if q["status"] == "pending" and q["approved"]]
    upcoming = []
    for row in pending:
        try:
            upcoming.append((_utc(row["scheduled_time"]), row))
        except ValueError:
            continue
    now = _now()
    missed = [row["id"] for when,row in upcoming if now - when > GRACE]
    when, nxt = min(((t,row) for t,row in upcoming if now - t <= GRACE),
                    key=lambda pair: pair[0], default=(None, {}))
    with closing(get_db_connection()) as conn:
        active = enabled(conn)
        tick=conn.execute("SELECT at FROM worker_ticks WHERE name='scheduler'").fetchone()
        worker=conn.execute("SELECT at FROM worker_ticks WHERE name='standalone'").fetchone()
    return dict(
        last_tick=tick[0] if tick else None, upload_disabled=settings.DISABLE_PUBLISHING,
        standalone_tick=worker[0] if worker else None,
        standalone_online=bool(worker and now - _utc(worker[0]) <= timedelta(minutes=2)),
        missed_count=len(missed), missed_ids=missed,
        worker_stale=not tick or now - _utc(tick[0]) > timedelta(minutes=2),
        active=active, mode="automatic" if active else "paused", pending_count=len(pending),
        draft_count=sum(q["status"] == "pending" and not q["approved"] for q in queue),
        published_count=sum(q["status"] == "published" for q in queue),
        failed_count=sum(q["status"] in {"failed", "uncertain"} for q in queue),
        uploading_count=sum(q["status"] == "uploading" for q in queue),
        next_scheduled_time=when.isoformat() if when else None,
        next_video_title=nxt.get("video_title"), next_platform=nxt.get("platform"),
        seconds_until_next=max(0, int((when - now).total_seconds())) if when else None,
    )


def process_queue_item(item, *, manual=False):
    """Claim from SQLite, stage a private snapshot, upload once. Never retry an ambiguous post."""
    if settings.DISABLE_PUBLISHING:
        return {"status":"skipped","error":"Publishing is disabled on this server."}
    qid = item["id"]
    with transaction() as conn:
        q = conn.execute("SELECT * FROM publish_queue WHERE id=?", (qid,)).fetchone()
        if not q or q["status"] != "pending" or not q["approval"]:
            return {"status": "skipped", "error": "This item is no longer pending or needs approval."}
        try:
            due = _utc(q["scheduled_time"])
        except ValueError:
            conn.execute("UPDATE publish_queue SET status='failed', log_message='Invalid date' WHERE id=?", (qid,))
            return {"status": "failed", "error": "Invalid schedule."}
        if not manual and (not enabled(conn) or due > _now()):
            return {"status": "skipped"}
        if not manual and _now()-due>GRACE:
            conn.execute("UPDATE publish_queue SET log_message=? WHERE id=?",("Missed slot. Reschedule or confirm Upload now.",qid))
            return {"status":"held"}
        if q["policy"] and not manual:
            from app.pipeline.publisher.calendar import Policy, allowed, occupied, validated
            policy=Policy.model_validate_json(q["policy"])
            if not allowed(_now(),policy,validated(policy),occupied(conn,q["channel_id"],[qid],posting=True)):
                return {"status":"held"}
        conn.execute("UPDATE publish_queue SET status='uploading', claimed_at=? WHERE id=?", (_now().isoformat(), qid))

    result = {}
    status, error = "failed", "The approved file is missing. Import the video again."
    try:
        with closing(get_db_connection()) as conn:
            row = _details(conn, q["video_id"], q["channel_id"], q["platform"])
        path = _media(row)
        with tempfile.TemporaryDirectory(prefix="clipstudio-post-") as temp:
            snapshot = Path(temp) / ("render" + path.suffix)
            shutil.copyfile(path, snapshot)
            destination = [q["platform"],q["channel_id"],q["privacy"]] if q["approval"].startswith("v2:") else None
            approval, media_hash = _fingerprint(row, snapshot, q["post_copy"] or "", destination)
            ensure_review(row, media_hash,snapshot.stat().st_size)
            if approval != q["approval"] or (q["media_hash"] and q["media_hash"] != media_hash):
                raise ValueError("The video, title or account changed. Review and schedule again.")
            status, error = "uncertain", UNKNOWN
            if q["platform"] == "youtube":
                result = upload_youtube_short(video_path=str(snapshot), title=row["title"],
                                              description=q["post_copy"] or "", tags=[], privacy=q["privacy"],
                                              credentials_json=row["credentials_json"])
            elif q["platform"] == "instagram":
                result = publish_instagram_reel(str(snapshot), q["post_copy"] or row["title"], row["credentials_json"])
            if result.get("success") and result.get("mode") == "live" and result.get("remote_id"):
                status, error = "published", result.get("note")
            elif result.get("safe_to_retry"):
                status, error = "failed", result.get("error", "Upload failed. Check the account.")
    except ValueError as exc:
        if status == "failed":
            error = str(exc)
    except Exception as exc:
        logger.warning("Publisher job %s stopped (%s)", qid, type(exc).__name__)
    with transaction() as conn:
        conn.execute("""UPDATE publish_queue SET status=?, external_url=?, log_message=?,
                     remote_id=?, published_at=? WHERE id=? AND status='uploading'""",
                     (status, result.get("url"), error, result.get("remote_id"),
                      _now().isoformat() if status == "published" else None, qid))
    return {"status": status, "error": error if status != "published" else None}


def run_due_scheduled_uploads(*, standalone=False):
    with transaction() as conn:
        if standalone:
            conn.execute("INSERT OR REPLACE INTO worker_ticks VALUES ('standalone',?)",(_now().isoformat(),))
        conn.execute("INSERT OR REPLACE INTO worker_ticks VALUES ('scheduler',?)",(_now().isoformat(),))
        # An interrupted network call may have succeeded. Never automatically repost it.
        conn.execute("""UPDATE publish_queue SET status='uncertain', log_message=?
            WHERE status='uploading' AND (claimed_at IS NULL OR claimed_at<?)""",
                     (UNKNOWN, (_now() - timedelta(hours=2)).isoformat()))
        if not enabled(conn):
            return []
        items = conn.execute("""SELECT id FROM publish_queue WHERE status='pending'
            AND approval IS NOT NULL AND scheduled_time<=? AND scheduled_time>=?
            ORDER BY scheduled_time LIMIT 100""",
                             (_now().isoformat(),(_now()-GRACE).isoformat())).fetchall()
    return [{"queue_id": q["id"], "result": process_queue_item(q)} for q in items]
