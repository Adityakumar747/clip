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


def speech_cues(segments, keeps, spacing):
    """Project retained word onsets into edited seconds before playback speed."""
    emphasis = {"but", "why", "how", "first", "finally", "only", "secret", "important",
                "lekin", "kyun", "kaise", "sirf", "pehla", "lakh", "crore",
                "लेकिन", "क्यों", "कैसे", "सिर्फ", "लाख", "करोड़", "जरूरी"}
    candidates = []
    words = sorted((w for seg in segments for w in seg.get("words") or []
                    if w.get("start") is not None), key=lambda w: float(w["start"]))
    offset, index = 0.0, 0
    for start, end in keeps:
        while index < len(words) and float(words[index]["start"]) < end:
            word = words[index]
            index += 1
            onset = float(word["start"])
            if onset < start or float(word.get("probability", 1) or 0) < 0.55:
                continue
            token = str(word.get("word") or "").strip()
            key = token.casefold().strip(".,!?।:")
            weight = 3 if any(c.isdigit() for c in token) else 2 if key in emphasis else 1 if token.endswith(("!", "?")) else 0
            if weight and end - onset >= 0.35:
                candidates.append((weight, round(offset + onset - start, 3), token, offset + end - start))
        offset += end - start
    chosen = []
    for cue in sorted(candidates, key=lambda item: (-item[0], item[1])):
        if all(abs(cue[1] - other[1]) >= spacing for other in chosen):
            chosen.append(cue)
        if len(chosen) == 12:
            break
    return sorted(chosen, key=lambda item: item[1])


def place_cutaways(events, titles, length, speed):
    """Keep automatic cutaways near speech without hiding a depth title's subject."""
    blocked = [((t["start"]-.1)*speed, (t["start"]+t["seconds"]+.15)*speed)
               for t in titles if t.get("behind")]
    result = []
    for event in sorted(events,key=lambda item:item["start"]):
        # A cutaway may sit just before or after an opening title. Use the
        # closest available gap and shorten it if the gap allows one second.
        free, left = [], .2
        for start,end in sorted(blocked):
            if start>left:
                free.append((left,min(start,length-.1)))
            left = max(left,end)
        free.append((left,length-.1))
        wanted = event["start"]
        span = event["end"]-wanted
        options = []
        for a,b in free:
            if min(span,b-a)<1:
                continue
            dur = min(span,b-a)
            start = min(max(a,wanted),b-dur)
            options.append((abs(start-wanted),start,dur))
        if options:
            distance, at, dur = min(options)
            if event.get("role") and distance > (3.1 if event["role"]=="hook" else 1.85)*speed:
                continue
            result.append({**event, "start":round(at,3),"end":round(at+dur,3)})
            blocked.append((at-.35,at+dur+.35))
    return result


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
    speech_driven: bool = False,
    story_cuts=None,
    minimum_duration=0.0,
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
    if (auto_clean_audio or story_cuts) and not existing_keep_segments:
        cuts: List[Tuple[float, float]] = list(story_cuts or [])
        for s_gap in (silences or []) if auto_clean_audio else []:
            if len(s_gap) >= 2:
                gs, ge = float(s_gap[0]), float(s_gap[1])
                if gs >= clip_start + 0.3 and ge <= clip_end - 0.3 and (ge - gs) >= 0.55:
                    # A quiet consonant or a soft word can be below the silence gate.
                    left, right = gs + .10, ge - .10
                    for seg in transcript_segments or []:
                        for word in seg.get("words") or []:
                            ws, we = float(word["start"]), float(word["end"])
                            if ws <= left <= we:
                                left = we + .08
                            if ws <= right <= we:
                                right = ws - .08
                            if left < ws and we < right:
                                right = ws - .08
                    if right-left >= .12:
                        cuts.append((left,right))

        for seg in (transcript_segments or []):
            for w in (seg.get("words") or []):
                tok = str(w.get("word") or "").strip().lower().strip(".,!?")
                if auto_clean_audio and tok in _FILLER_WORDS:
                    ws, we = float(w["start"]), float(w["end"])
                    if ws >= clip_start + 0.2 and we <= clip_end - 0.2 and (we - ws) <= 0.8:
                        cuts.append((ws, we))

        trimmed = _subtract_intervals(base_keeps, cuts)
        orig_dur = sum(e - s for s, e in base_keeps)
        new_dur = sum(e - s for s, e in trimmed)
        # Safety guard: never over-cut more than 45% of a clip automatically
        if new_dur >= max(minimum_duration,orig_dur * 0.55):
            base_keeps = trimmed

    keep_lists = [[round(s, 3), round(e, 3)] for s, e in base_keeps]
    total_dur = max(1.0, sum(e - s for s, e in base_keeps))

    # Layer 3: Auto Punch-In Zooms (relative to edited clip timeline)
    zooms: List[Dict[str, Any]] = []
    cues = speech_cues(transcript_segments or [], base_keeps, 3.0 if z_mode == "dynamic" else 5.0) if speech_driven else []
    if speech_driven and z_mode != "off":
        for i, (_, at, word, boundary) in enumerate(cues):
            zooms.append({
                "id": f"word_zoom_{i}", "start": at, "trigger": word,
                "end": round(min(boundary, at + 1.35), 3),
                "scale": 1.14 if z_mode == "dynamic" else 1.08, "style": "punch",
            })
    elif z_mode != "off":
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
    if not speech_driven and z_mode != "off" and len(base_keeps) > 1:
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
    if speech_driven and s_mode != "off":
        for i, (weight, at, word, _) in enumerate(cues[:8 if s_mode == "viral" else 4]):
            sfx.append({"id": f"word_sfx_{i}", "at": at, "trigger": word,
                        "type": "hit" if weight == 3 else "pop",
                        "volume": 0.26 if s_mode == "viral" else 0.15})
    elif s_mode != "off":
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
    from app.pipeline.story_beats import beats
    if b_mode != "off":
        timeline = beats(transcript_segments or [],base_keeps) if speech_driven else None
        max_b = 3 if b_mode == "frequent" else 2
        from app.pipeline.broll import local_queries
        queries = local_queries(transcript_segments,clip_start,clip_end,max_b,timeline)
        if len(queries)<max_b:
            try:
                queries += extract_broll_queries(transcript_segments,clip_start,clip_end,max_queries=max_b-len(queries))
            except (ValueError,TypeError):
                logger.warning("Invalid B-roll timings from provider. Using local matches only.")
        from app.pipeline.captions import map_source_time_to_edited
        for idx, q in enumerate(queries):
            mapped = q["edited"] if "edited" in q else map_source_time_to_edited(clip_start + float(q.get("at",3)), base_keeps)
            if mapped is None:
                continue
            fetched = q.get("local") or fetch_pexels_broll_clip(q["query"])
            if not fetched:
                continue
            b_start = round(min(max(1.0, mapped), max(1.5, total_dur - 2.5)), 2)
            b_end = round(min(total_dur - 0.3, b_start + min(2.4, fetched.get("duration", 2.4))), 2)
            if b_end - b_start >= 1.0 and not any(b_start<item["end"]+.5 and b_end>item["start"]-.5 for item in broll_events):
                broll_events.append({
                    "id": f"br_{idx}_{uuid.uuid4().hex[:4]}",
                    "start": b_start,
                    "end": b_end,
                    "layout": q.get("layout", "card"),
                    "query": q["query"],
                    "role": q.get("role","cutaway"),
                    "credit": fetched.get("credit") or "Pexels · "+q["query"],
                    "duration": fetched.get("duration"),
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
            "transitions": not speech_driven and z_mode != "off",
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

