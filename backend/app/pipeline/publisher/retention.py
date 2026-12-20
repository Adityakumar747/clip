"""Channel-owned YouTube retention, queried only on request."""
from contextlib import closing
from datetime import datetime,timedelta,timezone
import json
import math
import re
from fastapi import HTTPException
from app.account_storage import unseal
from app.config import settings
from app.db import get_db_connection
from app.pipeline.publisher.auth_youtube import REPORT_SCOPE


def report_client(raw):
    from google.oauth2.credentials import Credentials
    from google_auth_httplib2 import AuthorizedHttp
    from googleapiclient.discovery import build
    from httplib2 import Http
    return build("youtubeAnalytics","v2",http=AuthorizedHttp(
        Credentials.from_authorized_user_info(json.loads(raw)),http=Http(timeout=40)),cache_discovery=False)


def retention(queue_id):
    if settings.DISABLE_PUBLISHING:
        raise HTTPException(409,"Reports are off in this session.")
    with closing(get_db_connection()) as conn:
        row=conn.execute("""SELECT q.published_at,q.remote_id,c.credentials_json
            FROM publish_queue q JOIN channels c ON c.id=q.channel_id
            WHERE q.id=? AND q.status='published' AND q.platform='youtube'""",(queue_id,)).fetchone()
    if not row or not re.fullmatch(r"[a-zA-Z0-9_-]{11}",row["remote_id"] or ""):
        raise HTTPException(404,"Select a published YouTube video.")
    raw=unseal(row["credentials_json"])
    if not raw or REPORT_SCOPE not in (json.loads(raw).get("scopes") or []):
        raise HTTPException(409,"In Publish, choose Connect retention reports for this channel.")
    try:
        client=report_client(raw)
        since=(datetime.fromisoformat(row["published_at"]).date()-timedelta(days=1)).isoformat()
        through=datetime.now(timezone.utc).date().isoformat()
        report=client.reports().query(ids="channel==MINE",startDate=since,endDate=through,
                dimensions="elapsedVideoTimeRatio",metrics="audienceWatchRatio",
                filters="video=="+row["remote_id"]).execute()
        points=[]
        for point in report.get("rows") or []:
            if len(point)<2 or None in point[:2]:
                continue
            at,ratio=map(float,point[:2])
            if 0<=at<=1 and math.isfinite(ratio) and ratio>=0:
                points.append([at,ratio])
        return dict(points=sorted(points),through=through)
    except Exception as exc:
        raise HTTPException(502,"Report unavailable. Check Analytics API access and the connected channel.") from exc
