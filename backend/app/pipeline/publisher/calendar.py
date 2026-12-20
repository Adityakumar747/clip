"""Shared channel rules and previewable, timezone-aware publishing slots."""
import json
from datetime import datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.pipeline.publisher import scheduler as scheduler

router=APIRouter(prefix="/api/publisher")
UTC=timezone.utc


class Policy(BaseModel):
    weekdays: list[int] = Field(default_factory=lambda:list(range(7)),min_length=1,max_length=7)
    hours: list[int] = Field(default_factory=lambda:[12,20],min_length=1,max_length=24)
    daily_cap:int = Field(default=2,ge=1,le=24)
    min_gap:int = Field(default=90,ge=1,le=1440)
    timezone:str = Field(default="Asia/Kolkata",max_length=80)
    visibility: Literal["private", "unlisted", "public"] = "unlisted"


def validated(policy):
    if any(not 0<=day<=6 for day in policy.weekdays) or any(not 0<=h<=23 for h in policy.hours):
        raise ValueError("Choose valid weekdays and hours.")
    if len(set(policy.weekdays)) != len(policy.weekdays) or len(set(policy.hours)) != len(policy.hours):
        raise ValueError("Choose each weekday or hour once.")
    try:
        return ZoneInfo(policy.timezone)
    except (ZoneInfoNotFoundError,ValueError):
        raise ValueError("Unknown timezone.") from None


def saved(conn,channel):
    row=conn.execute("SELECT policy FROM posting_rules WHERE channel_id=?",(channel,)).fetchone()
    return row[0] if row else None


def occupied(conn, channel, omit=(), posting=False):
    rows=conn.execute("""SELECT id,status,COALESCE(published_at,claimed_at,scheduled_time) at FROM publish_queue
        WHERE channel_id=? AND approval IS NOT NULL AND status IN ('pending','uploading','published','uncertain')""",(channel,))
    # At dispatch check the actual past sends. A later reservation must not block an
    # earlier one just because the worker woke a few seconds after the hour.
    return [scheduler._utc(r["at"]) for r in rows if r["id"] not in omit and r["at"]
            and not (posting and r["status"]=="pending")]


def allowed(instant, policy, zone, busy):
    d=instant.astimezone(zone)
    if d.weekday() not in policy.weekdays or d.hour not in policy.hours:
        return False
    if sum(t.astimezone(zone).date()==d.date() for t in busy)>=policy.daily_cap:
        return False
    return all(abs((t-instant).total_seconds())>=60*policy.min_gap for t in busy)


def propose(policy,count,start,busy):
    zone=validated(policy)
    start=max(start,scheduler._now()+timedelta(minutes=1))
    first=start.astimezone(zone).date()
    times=[]
    for i in range(1500):
        day=first+timedelta(days=i)
        if day.weekday() not in policy.weekdays:
            continue
        for hour in sorted(set(policy.hours)):
            d=datetime(day.year,day.month,day.day,hour,tzinfo=zone)
            stamp=d.astimezone(UTC)
            if stamp<start or stamp.astimezone(zone)!=d or not allowed(stamp,policy,zone,busy):
                continue
            busy.append(stamp)
            times.append(stamp.isoformat())
            if len(times)==count:
                return times
    raise ValueError("No available slots. Expand your posting window.")


def allocate(conn,channel,requested,dates,zone):
    raw=saved(conn,channel)
    if not raw:
        if requested is not None:
            raise ValueError("Save channel rules before confirming these slots.")
        return None
    if not requested or len(requested)!=len(dates):
        raise ValueError("Channel rules are enabled. Preview this schedule before approving.")
    policy=Policy.model_validate_json(raw)
    if policy.timezone!=zone:
        raise ValueError("Time zone changed. Preview the schedule again.")
    busy=occupied(conn,channel)
    previous = scheduler._now()
    local_zone = validated(policy)
    for date in requested:
        stamp=scheduler._utc(date)
        local = stamp.astimezone(local_zone)
        if (stamp<=previous or local.minute or local.second or local.microsecond
                or not allowed(stamp,policy,local_zone,busy)):
            raise ValueError("A slot is no longer available. Preview the schedule again.")
        busy.append(stamp)
        previous = stamp
    return raw


@router.get("/rules/{channel}")
def read_rules(channel:str):
    with scheduler.transaction() as conn:
        raw=saved(conn,channel)
        return json.loads(raw) if raw else None


@router.put("/rules/{channel}")
def set_rules(channel:str,body:Policy|None=None):
    with scheduler.transaction() as conn:
        account=conn.execute("SELECT platform FROM channels WHERE id=?",(channel,)).fetchone()
        if not account:
            raise HTTPException(404,"Unknown channel.")
        if body:
            if account["platform"]=="instagram":
                body.visibility="public"
            try:
                validated(body)
            except ValueError as exc:
                raise HTTPException(422,str(exc)) from exc
        new=body.model_dump_json() if body else None
        if new!=saved(conn,channel):
            conn.execute("DELETE FROM posting_rules WHERE channel_id=?",(channel,))
            if new:
                conn.execute("INSERT INTO posting_rules VALUES(?,?)",(channel,new))
            conn.execute("""UPDATE publish_queue SET approval=NULL,media_hash=NULL,policy=NULL,log_message='Rules changed'
                WHERE channel_id=? AND status='pending'""",(channel,))
    return body


class Plan(BaseModel):
    count:int=Field(ge=1,le=100)
    start:str|None=None
    missed:list[str]=Field(default_factory=list,max_length=100)
    confirm:list[str]|None=None


@router.post("/rules/{channel}/preview")
def preview(channel:str,body:Plan):
    try:
        with scheduler.transaction() as conn:
            raw=saved(conn,channel)
            if not raw and not body.missed:
                raise ValueError("Save the weekly rules first.")
            zone = None
            if body.missed:
                if len(set(body.missed))!=body.count or len(body.missed)!=body.count:
                    raise ValueError("Select each missed post once.")
                for qid in body.missed:
                    row=conn.execute("""SELECT * FROM publish_queue WHERE id=? AND channel_id=? AND
                        status='pending' AND approval IS NOT NULL""",(qid,channel)).fetchone()
                    if not row or scheduler._now()-scheduler._utc(row["scheduled_time"])<=scheduler.GRACE:
                        raise ValueError("The missed queue changed. Please refresh.")
                    zone=zone or row["timezone"]
            # A one-time recovery remains available on channels without recurring rules.
            rules=Policy.model_validate_json(raw) if raw else Policy(timezone=zone or "UTC")
            dates=propose(rules,body.count,scheduler._utc(body.start) if body.start else scheduler._now(),
                          occupied(conn,channel,body.missed))
            if body.confirm is not None:
                if not body.missed or dates!=body.confirm:
                    raise ValueError("Schedule changed. Preview again.")
                conn.executemany("""UPDATE publish_queue SET scheduled_time=?, timezone=?, policy=?,
                                    log_message=NULL WHERE id=?""",
                    ((date,rules.timezone,rules.model_dump_json(),qid) for date,qid in zip(dates,body.missed)))
            return {"dates":dates,"timezone":rules.timezone,"one_time":not raw}
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from exc


class SnapshotChoice(BaseModel):
    enabled: bool = Field(strict=True)


@router.put("/snapshots")
def enable_snapshots(choice:SnapshotChoice):
    from app.config import settings
    if settings.DISABLE_PUBLISHING and choice.enabled:
        raise HTTPException(409,"Background account access is disabled on this server.")
    with scheduler.transaction() as conn:
        conn.execute("UPDATE metric_preferences SET enabled=? WHERE id=1",(int(choice.enabled),))
    return {"enabled":choice.enabled}
