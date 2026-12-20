"""YouTube Data API uploads using the account explicitly selected for this job."""
import json
import mimetypes
import re


def client(credentials_json):
    import httplib2
    from google.oauth2.credentials import Credentials
    from google_auth_httplib2 import AuthorizedHttp
    from googleapiclient.discovery import build

    credentials = Credentials.from_authorized_user_info(json.loads(credentials_json))
    http = AuthorizedHttp(credentials, http=httplib2.Http(timeout=120))
    return build("youtube", "v3", http=http, cache_discovery=False)


def upload_youtube_short(video_path, title, description, tags, privacy, credentials_json):
    started = False
    try:
        from googleapiclient.http import MediaIoBaseUpload
        youtube = client(credentials_json)
        mime = mimetypes.guess_type(video_path)[0] or "video/mp4"
        body = {
            "snippet": {"title": title, "description": description, "tags": tags},
            "status": {"privacyStatus": privacy},
        }
        with open(video_path, "rb") as stream:
            media = MediaIoBaseUpload(stream, mimetype=mime, chunksize=8 * 1024 * 1024, resumable=True)
            request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
            started = True
            response = None
            while response is None:
                _, response = request.next_chunk(num_retries=0)
        video_id = response.get("id", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", video_id):
            return {"success": False}
        state = response.get("status", {})
        if state.get("uploadStatus") in {"failed", "rejected", "deleted"}:
            return {"success": False, "safe_to_retry": True, "error": "YouTube rejected the upload."}
        visibility = state.get("privacyStatus")
        note = f"YouTube reports visibility as {visibility}." if visibility and visibility != privacy else None
        return {"success": True, "mode": "live", "remote_id": video_id, "note": note,
                "url": f"https://www.youtube.com/watch?v={video_id}"}
    except Exception as exc:
        # A lost response after the final chunk could mean the upload succeeded.
        code = getattr(getattr(exc, "resp", None), "status", None)
        rejected = code in (400, 401, 403, 413, 415)
        return {"success": False, "safe_to_retry": not started or rejected or type(exc).__name__ == "RefreshError",
                "error": "YouTube refused the request. Check account access, quota and video details."}
