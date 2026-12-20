"""Instagram professional accounts via the Facebook Login resumable upload flow."""
import json
import os
import time

import httpx

VERSION = "v26.0"
GRAPH = f"https://graph.facebook.com/{VERSION}"


def _result(response):
    response.raise_for_status()
    data = response.json()
    if "error" in data:
        raise ValueError("Instagram API error.")
    return data


def get_media(media_id, credentials_json, fields="permalink,like_count,comments_count"):
    token = json.loads(credentials_json)["access_token"]
    return _result(httpx.get(f"{GRAPH}/{media_id}", params={"fields": fields},
                            headers={"Authorization": f"Bearer {token}"}, timeout=30))


def publish_instagram_reel(video_path, caption, credentials_json):
    publishing = False
    try:
        credentials = json.loads(credentials_json)
        account = credentials["ig_user_id"]
        token = credentials["access_token"]
        auth = {"Authorization": f"Bearer {token}"}
        container = _result(httpx.post(
            f"{GRAPH}/{account}/media", data={"media_type": "REELS", "upload_type": "resumable",
                                               "caption": caption}, headers=auth, timeout=30))["id"]
        if not str(container).isdigit():
            raise ValueError("Invalid container.")
        size = str(os.path.getsize(video_path))
        with open(video_path, "rb") as video:
            response = _result(httpx.post(
                f"https://rupload.facebook.com/ig-api-upload/{VERSION}/{container}",
                headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": size,
                         "Content-Length": size, "Content-Type": "application/octet-stream"},
                content=video, timeout=120))
        if response.get("success") is not True:
            raise ValueError("Upload incomplete.")
        for attempt in range(5):
            if attempt:
                time.sleep(60)
            state = get_media(container, credentials_json, "status_code").get("status_code")
            if state == "FINISHED":
                break
            if state != "IN_PROGRESS":
                raise ValueError("Processing failed.")
        else:
            raise ValueError("Processing timed out.")
        publishing = True
        published = _result(httpx.post(f"{GRAPH}/{account}/media_publish",
                                        data={"creation_id": container}, headers=auth, timeout=60))
        media_id = published.get("id")
        if not media_id or not str(media_id).isdigit():
            return {"success": False}
        try:
            link = get_media(media_id, credentials_json, "permalink").get("permalink")
        except Exception:
            link = None
        return {"success": True, "mode": "live", "remote_id": str(media_id), "url": link}
    except Exception as exc:
        code = getattr(getattr(exc, "response", None), "status_code", None)
        return {"success": False, "safe_to_retry": not publishing or code in (400, 401, 403),
                "error": "Instagram could not process this Reel. Check video format, permissions and token."}
