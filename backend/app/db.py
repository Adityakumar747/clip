import os
import sqlite3
import json
import uuid
import datetime
from typing import List, Dict, Any, Optional

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "storage", "studio.db")


def get_db_connection():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Channels / Accounts (YouTube & Instagram)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS channels (
        id TEXT PRIMARY KEY,
        platform TEXT NOT NULL,          -- 'youtube' or 'instagram'
        name TEXT NOT NULL,
        niche TEXT DEFAULT 'general',    -- 'gaming', 'story', 'motivation', 'money', 'cartoon', 'general'
        target_audience TEXT DEFAULT 'US', -- 'US', 'IN', 'Global'
        credentials_json TEXT DEFAULT '{}',
        is_active INTEGER DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Shorts Projects
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS shorts_projects (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        niche TEXT DEFAULT 'story',
        source_url TEXT,
        source_path TEXT,
        visual_summary TEXT,
        english_script TEXT,
        hindi_script TEXT,
        status TEXT DEFAULT 'created',   -- 'created', 'script_ready', 'rendering', 'completed', 'failed'
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Rendered Videos (Stores the actual ready-to-post MP4s)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS rendered_videos (
        id TEXT PRIMARY KEY,
        project_id TEXT,
        language TEXT NOT NULL,          -- 'en' or 'hi'
        title TEXT NOT NULL,
        hook_text TEXT,
        video_path TEXT NOT NULL,
        duration REAL DEFAULT 0.0,
        niche TEXT DEFAULT 'story',
        tags_json TEXT DEFAULT '[]',
        custom_settings_json TEXT DEFAULT '{}',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (project_id) REFERENCES shorts_projects (id)
    )
    """)

    # Publish Queue & Bulk Scheduler
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS publish_queue (
        id TEXT PRIMARY KEY,
        video_id TEXT NOT NULL,
        channel_id TEXT,
        platform TEXT NOT NULL,
        privacy TEXT DEFAULT 'unlisted', -- 'unlisted', 'public', 'private'
        scheduled_time TEXT,             -- ISO string or null for immediate
        status TEXT DEFAULT 'pending',   -- 'pending', 'uploading', 'published', 'failed'
        external_url TEXT,
        log_message TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (video_id) REFERENCES rendered_videos (id)
    )
    """)

    # Performance & Self-Improving Analytics
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS hook_analytics (
        id TEXT PRIMARY KEY,
        hook_text TEXT NOT NULL,
        niche TEXT NOT NULL,
        language TEXT NOT NULL,
        views INTEGER DEFAULT 0,
        likes INTEGER DEFAULT 0,
        score INTEGER DEFAULT 8,
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    conn.commit()
    conn.close()


# Ensure DB initialized on module import
try:
    init_db()
except Exception as e:
    print(f"Warning: SQLite init failed: {e}")


# Helper functions
def save_channel(platform: str, name: str, niche: str = "general", target_audience: str = "US", credentials: Dict[str, Any] = None) -> str:
    channel_id = f"ch_{uuid.uuid4().hex[:8]}"
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO channels (id, platform, name, niche, target_audience, credentials_json) VALUES (?, ?, ?, ?, ?, ?)",
        (channel_id, platform, name, niche, target_audience, json.dumps(credentials or {}))
    )
    conn.commit()
    conn.close()
    return channel_id


def list_channels() -> List[Dict[str, Any]]:
    conn = get_db_connection()
    rows = conn.execute("SELECT * FROM channels ORDER BY created_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_channel(channel_id: str, name: Optional[str] = None, niche: Optional[str] = None, target_audience: Optional[str] = None, credentials: Optional[Dict[str, Any]] = None):
    conn = get_db_connection()
    updates = []
    params = []
    if name is not None:
        updates.append("name = ?")
        params.append(name)
    if niche is not None:
        updates.append("niche = ?")
        params.append(niche)
    if target_audience is not None:
        updates.append("target_audience = ?")
        params.append(target_audience)
    if credentials is not None:
        updates.append("credentials_json = ?")
        params.append(json.dumps(credentials) if isinstance(credentials, dict) else str(credentials))

    if updates:
        params.append(channel_id)
        conn.execute(f"UPDATE channels SET {', '.join(updates)} WHERE id = ?", params)
        conn.commit()
    conn.close()


def save_shorts_project(title: str, niche: str, source_url: Optional[str], source_path: Optional[str], visual_summary: str, english_script: str, hindi_script: str) -> str:
    proj_id = f"proj_{uuid.uuid4().hex[:8]}"
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO shorts_projects (id, title, niche, source_url, source_path, visual_summary, english_script, hindi_script, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (proj_id, title, niche, source_url, source_path, visual_summary, english_script, hindi_script, "script_ready")
    )
    conn.commit()
    conn.close()
    return proj_id


def update_shorts_project_scripts(proj_id: str, english_script: str, hindi_script: str):
    conn = get_db_connection()
    conn.execute(
        "UPDATE shorts_projects SET english_script = ?, hindi_script = ?, status = 'script_ready' WHERE id = ?",
        (english_script, hindi_script, proj_id)
    )
    conn.commit()
    conn.close()


def save_rendered_video(project_id: str, language: str, title: str, hook_text: str, video_path: str, duration: float, niche: str, tags: List[str], settings: Dict[str, Any]) -> str:
    vid_id = f"vid_{uuid.uuid4().hex[:8]}"
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO rendered_videos (id, project_id, language, title, hook_text, video_path, duration, niche, tags_json, custom_settings_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (vid_id, project_id, language, title, hook_text, video_path, duration, niche, json.dumps(tags), json.dumps(settings))
    )
    conn.commit()
    conn.close()
    return vid_id


def list_rendered_videos(limit: int = 50) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    rows = conn.execute("SELECT * FROM rendered_videos ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_rendered_video(video_id: str) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM rendered_videos WHERE id = ?", (video_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_rendered_video(
    video_id: str,
    title: Optional[str] = None,
    hook_text: Optional[str] = None,
    duration: Optional[float] = None,
    settings: Optional[Dict[str, Any]] = None,
):
    conn = get_db_connection()
    updates = []
    params = []
    if title is not None:
        updates.append("title = ?")
        params.append(title)
    if hook_text is not None:
        updates.append("hook_text = ?")
        params.append(hook_text)
    if duration is not None:
        updates.append("duration = ?")
        params.append(duration)
    if settings is not None:
        updates.append("custom_settings_json = ?")
        params.append(json.dumps(settings))
    if updates:
        params.append(video_id)
        conn.execute(f"UPDATE rendered_videos SET {', '.join(updates)} WHERE id = ?", params)
        conn.commit()
    conn.close()


def add_to_publish_queue(video_id: str, platform: str, channel_id: Optional[str] = None, privacy: str = "unlisted", scheduled_time: Optional[str] = None) -> str:
    queue_id = f"q_{uuid.uuid4().hex[:8]}"
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO publish_queue (id, video_id, channel_id, platform, privacy, scheduled_time, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (queue_id, video_id, channel_id, platform, privacy, scheduled_time, "pending")
    )
    conn.commit()
    conn.close()
    return queue_id


def list_publish_queue() -> List[Dict[str, Any]]:
    conn = get_db_connection()
    query = """
    SELECT q.*, v.title as video_title, v.language, v.video_path, v.niche
    FROM publish_queue q
    LEFT JOIN rendered_videos v ON q.video_id = v.id
    ORDER BY q.created_at DESC
    """
    rows = conn.execute(query).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_publish_queue_status(queue_id: str, status: str, external_url: Optional[str] = None, log_message: Optional[str] = None):
    conn = get_db_connection()
    conn.execute(
        "UPDATE publish_queue SET status = ?, external_url = ?, log_message = ? WHERE id = ?",
        (status, external_url, log_message, queue_id)
    )
    conn.commit()
    conn.close()
