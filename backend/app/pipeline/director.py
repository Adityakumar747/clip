import uuid
import logging
from typing import List, Dict, Any, Optional, Tuple
from app.pipeline.captions import normalize_keep_segments
from app.pipeline.broll import extract_broll_queries, fetch_pexels_broll_clip

logger = logging.getLogger(__name__)

_FILLER_WORDS = {"um", "umm", "uh", "uhh", "erm", "ah", "ahh", "hmm"}


def _subtract_intervals(
    base: List[Tuple[float, float]],
    cuts: List[Tuple[float, float]],
    min_seg_dur: float = 0.25,
) -> List[Tuple[float, float]]:
    """Subtracts cut intervals from base keep_segments cleanly."""
    if not cuts:
        return base
    result = list(base)
    for cs, ce in cuts:
        if ce - cs < 0.08:
            continue
        next_res: List[Tuple[float, float]] = []
        for bs, be in result:
            if ce <= bs or cs >= be:
                next_res.append((bs, be))
            else:
                if cs - bs >= min_seg_dur:
                    next_res.append((bs, round(cs, 3)))
                if be - ce >= min_seg_dur:
                    next_res.append((round(ce, 3), be))
        if next_res:
            result = next_res
    return result or base


def build_edit_plan(
    transcript_segments: List[Dict[str, Any]],
    clip_start: float,
    clip_end: float,
    silences: Optional[List[List[float]]] = None,
    energy_peaks: Optional[List[float]] = None,
    subtitle_style: str = "hormozi_pop",
    music_preset: str = "none",
    music_volume: float = 0.15,
    zoom_intensity: str = "subtle",
    sfx_intensity: str = "light",
    broll_intensity: str = "off",
    auto_clean_audio: bool = True,
    edit_vibe: str = "viral",
    existing_keep_segments: Optional[List[List[float]]] = None,
) -> Dict[str, Any]:
    """
    Generates a Moonshot-style 7-layer EditPlan JSON for a clip:
    1. Base Cuts + Clean Audio (filler & silence removal + loudnorm)
    2. Captions (style + word timing)
    3. Zooms & Camera Moves
    4. B-Roll & Cutaways
    5. Transitions
    6. Sound Effects (SFX)
    7. Music Bed
    """
    z_mode = (zoom_intensity or "subtle").lower().strip()
    s_mode = (sfx_intensity or "light").lower().strip()
    b_mode = (broll_intensity or "off").lower().strip()
    vibe = (edit_vibe or "viral").lower().strip()

    base_keeps = normalize_keep_segments(existing_keep_segments, clip_start, clip_end)

    # Layer 1: Auto-cut silences & filler words inside clip range
    if auto_clean_audio and not existing_keep_segments:
        cuts: List[Tuple[float, float]] = []
        for s_gap in (silences or []):
            if len(s_gap) >= 2:
                gs, ge = float(s_gap[0]), float(s_gap[1])
                if gs >= clip_start + 0.3 and ge <= clip_end - 0.3 and (ge - gs) >= 0.55:
                    cuts.append((gs + 0.08, ge - 0.08))

        for seg in (transcript_segments or []):
            for w in (seg.get("words") or []):
                tok = str(w.get("word") or "").strip().lower().strip(".,!?")
                if tok in _FILLER_WORDS:
                    ws, we = float(w["start"]), float(w["end"])
                    if ws >= clip_start + 0.2 and we <= clip_end - 0.2 and (we - ws) <= 0.8:
                        cuts.append((ws, we))

        trimmed = _subtract_intervals(base_keeps, cuts)
        orig_dur = sum(e - s for s, e in base_keeps)
        new_dur = sum(e - s for s, e in trimmed)
        # Safety guard: never over-cut more than 45% of a clip automatically
        if new_dur >= orig_dur * 0.55:
            base_keeps = trimmed

    keep_lists = [[round(s, 3), round(e, 3)] for s, e in base_keeps]
    total_dur = max(1.0, sum(e - s for s, e in base_keeps))

    # Layer 3: Auto Punch-In Zooms (relative to edited clip timeline)
    zooms: List[Dict[str, Any]] = []
    if z_mode != "off":
        interval = 4.5 if z_mode == "dynamic" else 7.5
        scale_val = 1.14 if z_mode == "dynamic" else 1.10
        cur_t = 2.0
        idx = 0
        while cur_t + 1.8 < total_dur:
            z_dur = min(2.4, total_dur - cur_t - 0.3)
            zooms.append({
                "id": f"z_{idx}_{uuid.uuid4().hex[:4]}",
                "start": round(cur_t, 2),
                "end": round(cur_t + z_dur, 2),
                "scale": scale_val if idx % 2 == 0 else round(scale_val - 0.02, 2),
                "style": "punch" if vibe in ("viral", "story") else "smooth",
            })
            cur_t += interval
            idx += 1

    # Layer 5: Transitions at multi-cut joins
    transitions: List[Dict[str, Any]] = []
    if z_mode != "off" and len(base_keeps) > 1:
        acc = 0.0
        for idx, (s, e) in enumerate(base_keeps[:-1]):
            acc += (e - s)
            transitions.append({
                "id": f"tr_{idx}_{uuid.uuid4().hex[:4]}",
                "at": round(acc, 2),
                "type": "flash" if vibe == "viral" else "cut",
            })

    # Layer 6: Auto Sound Effects synced to hook, zooms, and energy peaks
    sfx: List[Dict[str, Any]] = []
    if s_mode != "off":
        # Opening hook pop
        sfx.append({
            "id": f"sfx_open_{uuid.uuid4().hex[:4]}",
            "at": 0.15,
            "type": "pop",
            "volume": 0.32,
        })
        max_sfx = 8 if s_mode == "viral" else 4
        for idx, z in enumerate(zooms[: max_sfx - 1]):
            sfx_type = "whoosh" if idx % 2 == 0 else ("hit" if vibe == "viral" else "swoosh")
            sfx.append({
                "id": f"sfx_z_{idx}_{uuid.uuid4().hex[:4]}",
                "at": round(max(0.2, z["start"] - 0.08), 2),
                "type": sfx_type,
                "volume": 0.30 if sfx_type == "whoosh" else 0.28,
            })

    # Layer 4: AI B-Roll Cutaways (Pexels Free Video API)
    broll_events: List[Dict[str, Any]] = []
    if b_mode != "off":
        max_b = 3 if b_mode == "frequent" else 2
        queries = extract_broll_queries(transcript_segments, clip_start, clip_end, max_queries=max_b)
        for idx, q in enumerate(queries):
            fetched = fetch_pexels_broll_clip(q["query"])
            if not fetched:
                continue
            b_start = round(min(max(1.0, float(q.get("at", 3.0))), max(1.5, total_dur - 2.5)), 2)
            b_end = round(min(total_dur - 0.3, b_start + 2.4), 2)
            if b_end - b_start >= 1.0:
                broll_events.append({
                    "id": f"br_{idx}_{uuid.uuid4().hex[:4]}",
                    "start": b_start,
                    "end": b_end,
                    "layout": q.get("layout", "card"),
                    "query": q["query"],
                    "url": fetched["url"],
                    "filepath": fetched["filepath"],
                })

    return {
        "version": 1,
        "vibe": vibe,
        "layers": {
            "clean_audio": bool(auto_clean_audio),
            "captions": True,
            "zooms": z_mode != "off",
            "broll": b_mode != "off",
            "transitions": z_mode != "off",
            "sfx": s_mode != "off",
            "music": bool(music_preset and music_preset != "none"),
        },
        "controls": {
            "zoom_intensity": z_mode,
            "sfx_intensity": s_mode,
            "broll_intensity": b_mode,
            "auto_clean_audio": bool(auto_clean_audio),
        },
        "keep_segments": keep_lists,
        "zooms": zooms,
        "broll": broll_events,
        "transitions": transitions,
        "sfx": sfx,
        "captions": {
            "style": subtitle_style,
        },
        "music": {
            "preset": music_preset,
            "volume": music_volume,
        },
        "clean_audio": {
            "enabled": bool(auto_clean_audio),
            "loudnorm": True,
        },
    }

