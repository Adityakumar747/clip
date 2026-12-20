"""Local opt-in cutaway tags. Never search user uploads that were not tagged."""
import json
import os
import re
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.config import settings


router = APIRouter(prefix="/api/broll-catalog", tags=["B-roll"])
_PATTERN = r"^[0-9a-f]{32}\.mp4$"


class ClipRef(BaseModel):
    filename: str = Field(pattern=_PATTERN)


class CatalogEntry(ClipRef):
    tags: str = Field(min_length=1, max_length=260)
    credit: str = Field(min_length=1, max_length=200)


def _clip(name):
    return (Path(settings.STORAGE_DIR) / "broll_cache" / name).absolute()


def _records():
    # Keep metadata outside the media-serving directory.
    return Path(settings.STORAGE_DIR) / "broll_tags"


@router.get("")
def library():
    items = []
    for file in sorted(_records().glob("*.json")):
        if file.is_symlink() or not re.fullmatch(_PATTERN, file.stem):
            continue
        clip = _clip(file.stem)
        if clip.is_symlink() or not clip.is_file():
            continue
        try:
            item = json.loads(file.read_text(encoding="utf-8"))
            saved = CatalogEntry.model_validate(item)
            if saved.filename != file.stem:
                continue
            duration = float(item["duration"])
            if 0 < duration <= 181:
                visual = item.get("visual")
                metrics = visual if isinstance(visual,dict) else {}
                items.append({**saved.model_dump(), "duration": duration, "visual": metrics,
                              "filepath": str(clip), "url": "/api/broll/"+file.stem})
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return items


def _check_clip(entry):
    from app.pipeline.render import probe_media_info
    clip = _clip(entry.filename)
    if not clip.is_file() or clip.is_symlink():
        raise HTTPException(404, "Import a cutaway first.")
    duration = float(probe_media_info(str(clip)).get("duration") or 0)
    if not 0 < duration <= 181:
        raise HTTPException(422, "Choose a readable cutaway of up to three minutes.")
    return clip, duration


def _visual(clip):
    from app.pipeline.visual_stock import inspect_clip
    import cv2
    try:
        return inspect_clip(clip)
    except (ValueError, OSError, cv2.error):
        return {}


@router.post("/analyze")
def analyze(entry: ClipRef):
    clip, _ = _check_clip(entry)
    data = _visual(clip)
    if not data:
        raise HTTPException(422, "Could not analyze the opening frames. Add tags manually.")
    return data


@router.post("")
def save(entry: CatalogEntry):
    clip,duration = _check_clip(entry)
    if not entry.credit.strip() or not any(c.isalnum() for c in entry.tags):
        raise HTTPException(422, "Add descriptive keywords and the source or usage rights.")
    record = {**entry.model_dump(), "duration": duration, "visual": _visual(clip)}
    folder = _records()
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder, mode="w", encoding="utf-8", delete=False) as f:
        json.dump(record, f, ensure_ascii=False)
    try:
        os.replace(f.name, folder / (entry.filename+".json"))
    finally:
        Path(f.name).unlink(missing_ok=True)
    return {**record, "filepath": str(clip), "url": "/api/broll/"+entry.filename}


@router.delete("")
def untag(filename: str = Query(pattern=_PATTERN)):
    # This removes permission for future matching. Existing timelines still work.
    (_records() / (filename+".json")).unlink(missing_ok=True)
    return {"removed": filename}
