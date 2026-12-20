"""Provider statistics and comparable, time-stamped observations by edit."""
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
import json

from app.account_storage import unseal
from app.config import settings
from app.db import get_db_connection
from app.pipeline.publisher import instagram, youtube


def _number(value):
    return int(value) if str(value).isdigit() else None


def _now():
    return datetime.now(timezone.utc)


def _window(start, sample):
    """A late refresh cannot reconstruct the earlier audience count."""
    try:
        age = (datetime.fromisoformat(sample) - datetime.fromisoformat(start)).total_seconds()/3600
    except (TypeError, ValueError):
        return None
    if 24 <= age < 26:
        return "day"
    if 168 <= age < 174:
        return "week"
    return None


def _sampling(conn):
    return not settings.DISABLE_PUBLISHING and bool(
        conn.execute("SELECT enabled FROM metric_preferences WHERE id=1").fetchone()[0])


def sample_due():
    """Only query the accounts explicitly enabled for scheduled statistics."""
    if settings.DISABLE_PUBLISHING:
        return
    with closing(get_db_connection()) as conn:
        if not _sampling(conn):
            return
        now = _now().isoformat()
        due = set()
        for row in conn.execute("""SELECT id,published_at FROM publish_queue
                WHERE status='published' AND remote_id IS NOT NULL"""):
            key = _window(row["published_at"], now)
            if not key:
                continue
            seen = conn.execute("SELECT sampled_at FROM metric_snapshots WHERE queue_id=?", (row["id"],))
            if not any(_window(row["published_at"], sample[0]) == key for sample in seen):
                due.add(row["id"])
    if due:
        return sync(due)


def sync(only_ids=None):
    with closing(get_db_connection()) as conn:
        rows = conn.execute("""SELECT q.id,q.remote_id,q.channel_id,q.platform,c.credentials_json
            FROM publish_queue q LEFT JOIN channels c ON c.id=q.channel_id
            WHERE q.status='published' AND q.remote_id IS NOT NULL""").fetchall()
        if only_ids is not None:
            if not _sampling(conn):
                return
            rows = [row for row in rows if row["id"] in only_ids]
    groups = defaultdict(list)
    for row in rows:
        groups[row["channel_id"]].append(row)
    values = []

    def record(item, views, likes, comments, state, url=None):
        metrics = {"views": _number(views), "likes": _number(likes), "comments": _number(comments),
                   "state": state, "fetched_at": _now().isoformat()}
        values.append((json.dumps(metrics), url, item["id"]))

    for group in groups.values():
        first = group[0]
        raw = unseal(first["credentials_json"])
        if not raw:
            continue
        if first["platform"] == "youtube":
            try:
                api = youtube.client(raw)
            except Exception:
                continue
            for i in range(0, len(group), 50):
                batch = group[i:i + 50]
                try:
                    result = api.videos().list(part="statistics,status",
                        id=",".join(item["remote_id"] for item in batch)).execute()
                    videos = {video["id"]: video for video in result["items"]}
                except Exception:
                    continue
                for item in batch:
                    video = videos.get(item["remote_id"])
                    if video:
                        stats = video.get("statistics", {})
                        status = video.get("status", {})
                        record(item, stats.get("viewCount"), stats.get("likeCount"),
                               stats.get("commentCount"), " · ".join(filter(None, (
                                   status.get("privacyStatus"), status.get("uploadStatus")))))
        elif first["platform"] == "instagram":
            for item in group:
                try:
                    data = instagram.get_media(item["remote_id"], raw)
                    record(item, None, data.get("like_count"), data.get("comments_count"),
                           "Reel", data.get("permalink"))
                except Exception:
                    continue
    with closing(get_db_connection()) as conn, conn:
        conn.executemany("""INSERT OR IGNORE INTO metric_snapshots(queue_id,sampled_at,data)
            VALUES (?,?,?)""", [(qid,json.loads(data)["fetched_at"],data) for data,_,qid in values])
        conn.executemany("""UPDATE publish_queue SET metrics=?, external_url=COALESCE(?,external_url)
            WHERE id=?""", values)
    return {"updated": len(values), "unavailable": len(rows) - len(values)}


def summary():
    with closing(get_db_connection()) as conn:
        library = conn.execute("SELECT count(*) FROM rendered_videos").fetchone()[0]
        sampling = _sampling(conn)
        posts = conn.execute("""SELECT id, posted_title AS title, platform, posted_channel AS channel,
            external_url, published_at, metrics, post_context FROM publish_queue WHERE status='published'
            AND remote_id IS NOT NULL ORDER BY published_at DESC""").fetchall()
        history = defaultdict(list)
        for snapshot in conn.execute("SELECT queue_id,data FROM metric_snapshots ORDER BY queue_id,sampled_at"):
            history[snapshot["queue_id"]].append(json.loads(snapshot["data"]))
        counts = {row[0]: row[1] for row in conn.execute(
            "SELECT status,count(*) FROM publish_queue WHERE approval IS NOT NULL GROUP BY status")}
        feedback = conn.execute("""SELECT id,hook_text,niche,language,score,notes,created_at
            FROM hook_analytics ORDER BY created_at DESC,rowid DESC LIMIT 20""").fetchall()
    prepared = []
    for row in posts:
        post = dict(row)
        metrics = json.loads(post["metrics"] or "null")
        samples = history[post["id"]]
        windows = {"day":None,"week":None}
        for snapshot in samples:
            key = _window(post["published_at"],snapshot["fetched_at"])
            if key and not windows[key]:
                windows[key] = snapshot
        context = json.loads(post.pop("post_context") or "{}")
        prepared.append({**post,"metrics":metrics,"context":context,"windows":windows,
                         "history":samples[-12:],"sample_count":len(samples)})
    return {"library": library, "counts": counts, "sampling":sampling,
            "sampling_disabled":settings.DISABLE_PUBLISHING, "posts":prepared,
            "feedback": [dict(row) for row in feedback]}
