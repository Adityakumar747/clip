"""Explicitly subscribed public feed metadata. No downloads or publishing from this worker."""
from contextlib import contextmanager,closing
from http.client import HTTPSConnection
import re
import sqlite3
import threading
import time
import xml.etree.ElementTree as ET
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.config import settings
from app.workspace import root

router=APIRouter(prefix="/api/publisher/watch")
_lock=threading.Lock()
CHANNEL=r"UC[a-zA-Z0-9_-]{22}"


class Follow(BaseModel):
    channel:str=Field(pattern="^"+CHANNEL+"$")


@contextmanager
def db():
    with closing(sqlite3.connect(root()/"subscriptions.sqlite",timeout=8)) as conn,conn:
        conn.row_factory=sqlite3.Row
        conn.execute("""CREATE TABLE IF NOT EXISTS channels(id TEXT PRIMARY KEY,
            name TEXT, checked INTEGER, error TEXT)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS inbox(channel TEXT,video TEXT,title TEXT,
            posted TEXT, hidden INTEGER DEFAULT 0, PRIMARY KEY(channel,video))""")
        yield conn


def fetch(channel):
    if not re.fullmatch(CHANNEL,channel):
        raise ValueError("Invalid channel.")
    conn=HTTPSConnection("www.youtube.com",timeout=8)
    try:
        conn.request("GET","/feeds/videos.xml?channel_id="+channel,headers={"Accept":"application/atom+xml"})
        response=conn.getresponse()
        if response.status!=200:
            raise ValueError("Feed unavailable.")
        data=response.read(1048577)
        if len(data)>1048576 or b"<!DOCTYPE" in data.upper() or b"\x00" in data:
            raise ValueError("Unexpected feed.")
        feed=ET.fromstring(data)
        if feed.tag!="{http://www.w3.org/2005/Atom}feed":
            raise ValueError("Unexpected feed.")
        rows=[]
        for entry in feed.findall("{*}entry")[:30]:
            key=entry.findtext("{*}videoId","")
            if re.fullmatch(r"[A-Za-z0-9_-]{11}",key) and entry.findtext("{*}channelId")==channel:
                rows.append((channel,key,entry.findtext("{*}title","Video")[:160],entry.findtext("{*}published","")[:40]))
        return feed.findtext("{*}title",channel)[:100],rows
    finally:
        conn.close()


def refresh(channel,create=False):
    try:
        name,items=fetch(channel)
    except Exception:
        if create:
            raise HTTPException(422,"Could not read the public feed. Check the channel ID and internet connection.") from None
        with db() as conn:
            conn.execute("UPDATE channels SET error=?,checked=? WHERE id=?",("Feed unavailable",int(time.time()),channel))
        return
    with db() as conn:
        if create:
            conn.execute("INSERT OR IGNORE INTO channels(id) VALUES(?)",(channel,))
        if conn.execute("UPDATE channels SET name=?,checked=?,error=NULL WHERE id=?",
                        (name,int(time.time()),channel)).rowcount:
            conn.executemany("""INSERT INTO inbox(channel,video,title,posted) VALUES(?,?,?,?)
                ON CONFLICT(channel,video) DO UPDATE SET title=excluded.title""",items)


def scan_due():
    if settings.DISABLE_PUBLISHING or not (root()/"subscriptions.sqlite").exists():
        return
    with _lock:
        with db() as conn:
            due=[r[0] for r in conn.execute("SELECT id FROM channels WHERE checked<=?",(int(time.time())-1800,))]
        for channel in due:
            refresh(channel)


@router.get("")
def inbox():
    with db() as conn:
        channels=[dict(r) for r in conn.execute("SELECT * FROM channels ORDER BY name")]
        entries=[dict(r) for r in conn.execute("""SELECT * FROM inbox WHERE hidden=0 ORDER BY posted DESC LIMIT 90""")]
    return dict(channels=channels,entries=entries,disabled=settings.DISABLE_PUBLISHING)


@router.post("")
def follow(body:Follow):
    if settings.DISABLE_PUBLISHING:
        raise HTTPException(409,"Monitoring is off in the offline studio.")
    with _lock:
        with db() as conn:
            if conn.execute("SELECT COUNT(*) FROM channels").fetchone()[0]>=12:
                raise HTTPException(422,"Remove a subscription before adding another.")
        refresh(body.channel,True)
    return inbox()


@router.delete("/{channel}")
def stop(channel:str):
    with db() as conn:
        conn.execute("DELETE FROM channels WHERE id=?",(channel,))
        conn.execute("DELETE FROM inbox WHERE channel=?",(channel,))
    return inbox()


@router.post("/{channel}/{video}/hide")
def hide(channel:str,video:str):
    with db() as conn:
        conn.execute("UPDATE inbox SET hidden=1 WHERE channel=? AND video=?",(channel,video))
    return inbox()
