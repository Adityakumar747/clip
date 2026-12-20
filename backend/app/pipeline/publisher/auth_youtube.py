"""
YouTube OAuth Authentication Helper for Autonomous Clipping Studio.

This tool allows 1-click authorization of a YouTube Channel:
1. Reads OAuth 2.0 Client Secrets JSON downloaded from Google Cloud Console.
2. Runs the local server OAuth flow in the user's browser.
3. Obtains and saves long-lived credentials (including refresh token) directly into SQLite.
"""

import os
import sys
import json
import argparse
import logging
from typing import Dict, Any, Optional

from app.db import get_db_connection, save_channel

logger = logging.getLogger(__name__)

REPORT_SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


def authenticate_youtube_with_client_secrets(
    client_secrets_path: str,
    channel_name: Optional[str] = None,
    channel_id: Optional[str] = None,
    port: int = 8088,
    analytics: bool = False
) -> Dict[str, Any]:
    """
    Launches browser OAuth flow to connect YouTube channel.
    Saves or updates channel credentials in SQLite studio.db.
    """
    if not os.path.exists(client_secrets_path):
        raise FileNotFoundError(f"Client secrets file not found: {client_secrets_path}")

    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    flow = InstalledAppFlow.from_client_secrets_file(client_secrets_path, SCOPES + ([REPORT_SCOPE] if analytics else []))
    creds = flow.run_local_server(port=port, prompt="consent", access_type="offline",
                                  timeout_seconds=180, authorization_prompt_message=None)

    # Retrieve channel info using YouTube API
    youtube = build("youtube", "v3", credentials=creds)
    channel_resp = youtube.channels().list(part="snippet", mine=True).execute()

    if not channel_resp.get("items") or not creds.refresh_token:
        raise ValueError("Please select a YouTube channel and grant offline access.")
    item = channel_resp["items"][0]
    yt_channel_name = item["snippet"]["title"]
    yt_channel_id = item["id"]

    final_name = channel_name or yt_channel_name

    # Serialize authorized user credentials to JSON
    from app.account_storage import seal
    creds_json = seal(creds.to_json())

    conn = get_db_connection()
    if channel_id:
        conn.execute(
            "UPDATE channels SET credentials_json = ?, name = ? WHERE id = ? AND platform='youtube'",
            (creds_json, final_name, channel_id)
        )
        saved_id = channel_id
    else:
        import uuid
        saved_id = f"ch_{uuid.uuid4().hex[:8]}"
        conn.execute(
            "INSERT INTO channels (id, platform, name, niche, target_audience, credentials_json) VALUES (?, ?, ?, ?, ?, ?)",
            (saved_id, "youtube", final_name, "general", "US", creds_json)
        )
    conn.commit()
    conn.close()

    return {
        "success": True,
        "channel_id": saved_id,
        "channel_name": final_name,
        "youtube_channel_id": yt_channel_id,
        "message": f"Successfully authorized YouTube channel: {final_name}"
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Authenticate YouTube Channel for Autonomous Publishing")
    parser.add_argument("--secrets", "-s", required=True, help="Path to downloaded client_secret.json")
    parser.add_argument("--name", "-n", default=None, help="Custom name for the channel")
    parser.add_argument("--id", default=None, help="Existing channel_id in studio.db to update")
    parser.add_argument("--port", type=int, default=8088, help="Local redirect port")

    args = parser.parse_args()
    try:
        res = authenticate_youtube_with_client_secrets(
            client_secrets_path=args.secrets,
            channel_name=args.name,
            channel_id=args.id,
            port=args.port
        )
        print(f"\n[SUCCESS] {res['message']}")
        print(f"Channel ID in database: {res['channel_id']}\n")
    except Exception as e:
        print(f"\n[ERROR] Authentication failed ({type(e).__name__}).\n")
        sys.exit(1)
