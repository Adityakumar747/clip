import os
import time
import json
import logging
from typing import Optional, List, Dict, Any, Callable
from app.config import settings

logger = logging.getLogger(__name__)

def build_selection_prompt(transcript_str: str, requested_count: int, min_len: int, max_len: int, max_chars: int = 50000) -> str:
    transcript_snippet = transcript_str[:max_chars] if max_chars else transcript_str
    return f"""
You are an elite, multi-million follower YouTube Shorts & TikTok viral strategist, viral meme master, and high-CTR copywriter.
Your goal is to extract the HIGHEST-VIRALITY vertical short clips (9:16 format) from this timestamped transcript and write INSANELY CATCHY, high-CTR viral titles.

CRITICAL RULES FOR VIRAL TITLES & HOOKS:
1. NO BORING / DESCRIPTIVE TITLES: NEVER write generic summaries like "Speaker discusses X", "Interview Part 1", "Key Lesson #1", "Discussion on Business". These get 0 views.
2. MULTILINGUAL & CONVERSATIONAL CONTENT:
   - If the transcript is in Hindi, Hinglish, Spanish, or casual speech, analyze the underlying meaning and craft magnetic ENGLISH or catchy HINGLISH viral titles & hooks (whichever gets the highest CTR for short-form video viewers).
   - Never output broken fragments or raw speech noise in titles.
3. USE PROVEN VIRAL HOOK FORMULAS:
   - Curiosity Gap: "Why nobody talks about [X]..." / "The [X] secret they tried to hide 🤫"
   - Contrarian / Myth-Busting: "Stop doing [X] in 2025 ❌" / "Why 99% of people are wrong about [X] 💀"
   - Urgent Warning / High Stakes: "Watch this before you make this huge mistake ⚠️" / "If you do this, STOP immediately 🛑"
   - Personal Transformation / Power: "This 1 sentence changed my entire life 📈" / "The brutal truth about success nobody admits 🤯"
   - Shock & Pattern Interrupt: "He really said this on live camera 💀" / "This makes zero sense until you hear this 🔥"
4. TITLE LENGTH & FORMAT: Max 50-60 characters. Punchy, magnetic, modern. ALWAYS include 1 relevant high-energy emoji (🔥, 💀, 🤯, ❌, 🤫, ⚠️, 📈, 🚩).
5. ALTERNATIVE TITLES: Provide exactly 3 distinctly different viral title angles in "alt_titles":
   - Angle A: Pure Curiosity Gap (makes viewer need to know)
   - Angle B: Contrarian / Shock (challenges beliefs)
   - Angle C: Direct Value / Urgent Warning (bold promise)
6. PUNCHY HOOK OVERLAY: 2-5 words in ALL-CAPS for the on-screen opening hook (e.g., "NEVER DO THIS", "THE BRUTAL TRUTH", "STOP SCROLLING").
7. CLIP COUNT: Extract up to {requested_count} distinct clips. Focus on high standalone interest moments scoring >= 6/10.
8. STANDALONE CONTEXT: Every clip must make 100% sense on its own from start to finish.
9. DURATION: Between {min_len} and {max_len} seconds.
10. MASTER REEL: Flag the absolute best clip as `is_master_reel: true`.

Transcript:
{transcript_snippet}

Return ONLY a valid JSON array of objects following this schema:
[
  {{
    "start": 12.5,
    "end": 45.0,
    "score": 9,
    "hook_text": "DON'T MAKE THIS MISTAKE",
    "title": "The 1 Truth Nobody Wants To Hear 🔥",
    "alt_titles": [
      "Why 99% Of People Fail At This 💀",
      "The Secret They Never Told You 🤫",
      "Stop Doing This Before It's Too Late ❌"
    ],
    "description": "This is the single most important lesson nobody talks about. Watch till the end — it will change your perspective completely.",
    "hashtags": ["Shorts", "Viral", "Mindset", "MindBlown", "LifeHacks", "Motivation", "Trending", "ForYou"],
    "reason": "High emotional opening with a shocking revelation and clear, satisfying payoff.",
    "is_master_reel": true
  }}
]

Return valid JSON ONLY. Do not include markdown explanation text outside the JSON array.
"""

def parse_and_validate_clips(raw_json_str: str, requested_count: int, min_len: int, max_len: int, min_score_threshold: float = 6.0) -> List[Dict[str, Any]]:
    """Helper to parse LLM JSON and filter clips by score & duration constraints."""
    content = raw_json_str.strip()
    
    # Robustly extract JSON array substring
    json_start = content.find("[")
    json_end = content.rfind("]")
    if json_start != -1 and json_end != -1:
        content = content[json_start:json_end + 1]
    elif "```" in content:
        parts = content.split("```")
        for part in parts:
            part = part.strip().lstrip("json").strip()
            if part.startswith("["):
                content = part
                break

    try:
        candidates = json.loads(content.strip())
    except Exception as e:
        logger.warning(f"Initial JSON parse failed: {e}. Attempting repair...")
        # Handle trailing comma or truncated array
        cleaned = content.rstrip(", \t\r\n")
        if not cleaned.endswith("]"):
            cleaned += "]"
        try:
            candidates = json.loads(cleaned)
        except Exception:
            candidates = []

    if not isinstance(candidates, list):
        return []

    valid_clips = []
    
    for c in candidates:
        if not isinstance(c, dict):
            continue
        score = float(c.get("score", 0))
        start = round(float(c.get("start", 0)), 2)
        end = round(float(c.get("end", 0)), 2)
        duration = end - start
        
        if score >= min_score_threshold and min_len <= duration <= max_len + 10:
            # Craft catchy title fallback if AI gave a blank title
            title = str(c.get("title", "")).strip()
            hook_text = str(c.get("hook_text", "")).strip()
            if not title:
                title = f"🔥 {hook_text.title()}" if hook_text else f"Viral Moment ({int(start)}s - {int(end)}s)"
            if not hook_text:
                hook_text = "WATCH THIS 🔥"

            # Alt titles – fallback to empty list if LLM skipped
            alt_titles = c.get("alt_titles", [])
            if not isinstance(alt_titles, list):
                alt_titles = []
            alt_titles = [str(t).strip() for t in alt_titles if str(t).strip()][:3]

            # Description
            description = str(c.get("description", "")).strip()
            if not description:
                description = f"You won't believe what happens here. Watch to the end! 🔥"

            # Hashtags
            hashtags = c.get("hashtags", [])
            if not isinstance(hashtags, list):
                hashtags = []
            hashtags = [str(h).strip().lstrip("#") for h in hashtags if str(h).strip()][:8]
            if not hashtags:
                hashtags = ["Shorts", "Viral", "MustWatch", "Trending", "ForYou"]

            valid_clips.append({
                "start": start,
                "end": end,
                "score": int(score),
                "hook_text": hook_text,
                "title": title,
                "alt_titles": alt_titles,
                "description": description,
                "hashtags": hashtags,
                "reason": str(c.get("reason", "High-engagement standalone segment")),
                "is_master_reel": bool(c.get("is_master_reel", False)),
            })

    # Deduplicate heavily overlapping clips (overlap > 40%)
    deduped = []
    for clip in valid_clips:
        overlap = False
        for existing in deduped:
            latest_start = max(clip["start"], existing["start"])
            earliest_end = min(clip["end"], existing["end"])
            if latest_start < earliest_end:
                overlap_dur = earliest_end - latest_start
                min_clip_dur = min(clip["end"] - clip["start"], existing["end"] - existing["start"])
                if min_clip_dur > 0 and (overlap_dur / min_clip_dur) > 0.4:
                    overlap = True
                    break
        if not overlap:
            deduped.append(clip)

    # Sort descending by score
    deduped.sort(key=lambda x: x["score"], reverse=True)
    result = deduped[:requested_count]

    # Ensure exactly ONE master reel is flagged
    master_set = any(c["is_master_reel"] for c in result)
    if not master_set and result:
        result[0]["is_master_reel"] = True
    elif master_set:
        first_master = True
        for c in result:
            if c["is_master_reel"]:
                if first_master:
                    first_master = False
                else:
                    c["is_master_reel"] = False

    return result

def _chunk_segments(segments: list, max_chars_per_chunk: int = 15000, max_duration_per_chunk: float = 900.0) -> List[Dict[str, Any]]:
    """
    Splits transcript segments into balanced, contextual chunks for multi-pass selection.
    Returns a list of dicts with:
      - 'segments': list of segment dicts
      - 'start': float (start time in seconds)
      - 'end': float (end time in seconds)
      - 'text': concatenated transcript string with timestamps
    """
    if not segments:
        return []
        
    chunks = []
    current_chunk = []
    current_len = 0
    chunk_start = segments[0]["start"]

    for s in segments:
        text_len = len(f"[{s['start']}s - {s['end']}s] {s['text']}\n")
        chunk_duration = s["end"] - chunk_start
        
        # Split when character budget or duration threshold (e.g. 15 mins) is exceeded
        if current_chunk and (current_len + text_len > max_chars_per_chunk or chunk_duration > max_duration_per_chunk):
            formatted_text = "\n".join([f"[{item['start']}s - {item['end']}s] {item['text']}" for item in current_chunk])
            chunks.append({
                "segments": current_chunk,
                "start": chunk_start,
                "end": current_chunk[-1]["end"],
                "text": formatted_text
            })
            current_chunk = [s]
            current_len = text_len
            chunk_start = s["start"]
        else:
            current_chunk.append(s)
            current_len += text_len

    if current_chunk:
        formatted_text = "\n".join([f"[{item['start']}s - {item['end']}s] {item['text']}" for item in current_chunk])
        chunks.append({
            "segments": current_chunk,
            "start": chunk_start,
            "end": current_chunk[-1]["end"],
            "text": formatted_text
        })
        
    return chunks


def _format_time_str(seconds: float) -> str:
    """Helper to format seconds into mm:ss or hh:mm:ss."""
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def _load_candidates_checkpoint(checkpoint_file: str) -> Dict[str, Any]:
    """Loads existing chunk candidates checkpoint if available."""
    if os.path.exists(checkpoint_file):
        try:
            with open(checkpoint_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and "chunk_candidates" in data:
                    return data
        except Exception as e:
            logger.warning(f"Failed to load candidates checkpoint: {e}")
    return {"completed_chunks": [], "chunk_candidates": {}, "total_chunks": 0}


def _save_candidates_checkpoint(checkpoint_file: str, checkpoint_data: dict):
    """Saves candidate chunks checkpoint to disk."""
    try:
        os.makedirs(os.path.dirname(checkpoint_file), exist_ok=True)
        with open(checkpoint_file, "w", encoding="utf-8") as f:
            json.dump(checkpoint_data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"Failed to save candidates checkpoint: {e}")


def _query_gemini_for_chunk(
    transcript_str: str,
    clips_to_find: int,
    min_len: int,
    max_len: int,
    min_score_threshold: float,
    model_name: str = "gemini-2.5-flash"
) -> List[Dict[str, Any]]:
    """Performs single chunk query to Gemini API."""
    if not settings.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY is not configured.")

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    prompt = build_selection_prompt(transcript_str, clips_to_find, min_len, max_len, max_chars=80000)
    
    models_to_try = [model_name, "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]
    unique_models = list(dict.fromkeys([m for m in models_to_try if m]))
    
    last_err = None
    for m in unique_models:
        try:
            logger.info(f"Invoking Gemini model '{m}' for chunk clip selection...")
            response = client.models.generate_content(
                model=m,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.3,
                    response_mime_type="application/json",
                )
            )
            raw_text = response.text or ""
            clips = parse_and_validate_clips(raw_text, clips_to_find, min_len, max_len, min_score_threshold)
            if clips:
                return clips
        except Exception as e:
            last_err = e
            logger.warning(f"Gemini model '{m}' failed: {e}")
            import time
            time.sleep(1.5)
            
    if last_err:
        raise last_err
    return []


def _query_groq_for_chunk(
    transcript_str: str,
    clips_to_find: int,
    min_len: int,
    max_len: int,
    min_score_threshold: float,
    model_name: str = "openai/gpt-oss-120b"
) -> List[Dict[str, Any]]:
    """Performs single chunk query to Groq API."""
    if not settings.GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY is not configured.")

    from groq import Groq
    client = Groq(api_key=settings.GROQ_API_KEY)
    prompt = build_selection_prompt(transcript_str, clips_to_find, min_len, max_len, max_chars=14000)

    models_to_try = [
        model_name,
        "openai/gpt-oss-120b",
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-20b",
        "qwen/qwen3.6-27b",
    ]
    unique_models = list(dict.fromkeys([m for m in models_to_try if m]))

    last_err = None
    for m in unique_models:
        try:
            logger.info(f"Invoking Groq model '{m}' for chunk clip selection...")
            response = client.chat.completions.create(
                model=m,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=4000,
            )
            raw_text = response.choices[0].message.content.strip()
            clips = parse_and_validate_clips(raw_text, clips_to_find, min_len, max_len, min_score_threshold)
            if clips:
                return clips
        except Exception as e:
            last_err = e
            logger.warning(f"Groq model '{m}' failed: {e}")
            import time
            time.sleep(1.5)

    if last_err:
        raise last_err
    return []


def select_clips_with_ai(
    transcript_data: dict,
    provider: str = "groq",
    model_name: Optional[str] = None,
    requested_count: int = 10,
    min_len: int = 15,
    max_len: int = 60,
    min_score_threshold: float = 6.0,
    checkpoint_dir: Optional[str] = None,
    on_chunk_progress: Optional[Any] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> list:
    """
    Unified AI clip selector with part-by-part chunking, multi-provider fallback,
    live cancellation checks, and automatic checkpoint persistence and resumption.
    """
    if cancel_check and cancel_check():
        raise RuntimeError("AI clip selection aborted: Job was cancelled by user.")

    segments = transcript_data.get("segments", [])
    if not segments:
        return []

    # Calculate optimal chunks based on transcript size & requested clip count
    # For long videos (> 15 mins or > 15 clips), split into balanced chunks
    chunks = _chunk_segments(segments, max_chars_per_chunk=18000, max_duration_per_chunk=720.0)
    total_chunks = len(chunks)
    clips_per_chunk = max(2, int(requested_count / max(1, total_chunks)) + 2)

    # Check for existing checkpoint
    checkpoint_file = os.path.join(checkpoint_dir, "candidates_checkpoint.json") if checkpoint_dir else None
    checkpoint_data = _load_candidates_checkpoint(checkpoint_file) if checkpoint_file else {"completed_chunks": [], "chunk_candidates": {}}
    completed_chunks = set(checkpoint_data.get("completed_chunks", []))
    chunk_candidates = checkpoint_data.get("chunk_candidates", {})

    provider_clean = (provider or "auto").lower().strip()

    for idx, chunk in enumerate(chunks):
        if cancel_check and cancel_check():
            raise RuntimeError("AI clip selection aborted: Job was cancelled by user.")

        chunk_key = str(idx)
        time_range_str = f"{_format_time_str(chunk['start'])} - {_format_time_str(chunk['end'])}"

        # If this chunk was already processed and saved in checkpoint, reuse it
        if idx in completed_chunks and chunk_key in chunk_candidates:
            logger.info(f"Chunk {idx + 1}/{total_chunks} ({time_range_str}) already in checkpoint. Skipping AI call.")
            if on_chunk_progress:
                on_chunk_progress(idx + 1, total_chunks, f"Restored Part {idx + 1}/{total_chunks} ({time_range_str}) from checkpoint")
            continue

        if on_chunk_progress:
            on_chunk_progress(idx + 1, total_chunks, f"Analyzing Part {idx + 1}/{total_chunks} ({time_range_str}) with AI...")

        chunk_clips = []
        # Attempt primary provider with fallback
        if provider_clean in ("gemini", "google"):
            # Try Gemini first
            try:
                chunk_clips = _query_gemini_for_chunk(
                    chunk["text"], clips_per_chunk, min_len, max_len, min_score_threshold, model_name or "gemini-2.5-flash"
                )
            except Exception as ge:
                logger.warning(f"Chunk {idx + 1} Gemini query failed ({ge}). Trying Groq fallback...")
                try:
                    chunk_clips = _query_groq_for_chunk(
                        chunk["text"], clips_per_chunk, min_len, max_len, min_score_threshold
                    )
                except Exception as groq_e:
                    logger.error(f"Chunk {idx + 1} Groq fallback also failed: {groq_e}")
        elif provider_clean == "groq":
            # Try Groq first
            try:
                chunk_clips = _query_groq_for_chunk(
                    chunk["text"], clips_per_chunk, min_len, max_len, min_score_threshold, model_name or "openai/gpt-oss-120b"
                )
            except Exception as groq_e:
                logger.warning(f"Chunk {idx + 1} Groq query failed ({groq_e}). Trying Gemini fallback...")
                try:
                    chunk_clips = _query_gemini_for_chunk(
                        chunk["text"], clips_per_chunk, min_len, max_len, min_score_threshold
                    )
                except Exception as ge:
                    logger.error(f"Chunk {idx + 1} Gemini fallback also failed: {ge}")
        else: # "auto"
            try:
                chunk_clips = _query_groq_for_chunk(
                    chunk["text"], clips_per_chunk, min_len, max_len, min_score_threshold
                )
            except Exception:
                try:
                    chunk_clips = _query_gemini_for_chunk(
                        chunk["text"], clips_per_chunk, min_len, max_len, min_score_threshold
                    )
                except Exception:
                    pass

        # If all AI models failed on this specific chunk, use rule-based fallback for this chunk's segments
        if not chunk_clips:
            logger.warning(f"Using rule-based extraction fallback for chunk {idx + 1} ({time_range_str}).")
            chunk_transcript = {"segments": chunk["segments"]}
            chunk_clips = fallback_rule_based_selection(chunk_transcript, clips_per_chunk, min_len, max_len)

        # Save this chunk to checkpoint immediately
        chunk_candidates[chunk_key] = chunk_clips
        completed_chunks.add(idx)
        checkpoint_data["completed_chunks"] = sorted(list(completed_chunks))
        checkpoint_data["chunk_candidates"] = chunk_candidates
        checkpoint_data["total_chunks"] = total_chunks
        checkpoint_data["updated_at"] = int(time.time() * 1000)

        if checkpoint_file:
            _save_candidates_checkpoint(checkpoint_file, checkpoint_data)

    # Gather all candidates from all chunks
    all_clips = []
    for c_idx in range(total_chunks):
        c_clips = chunk_candidates.get(str(c_idx), [])
        all_clips.extend(c_clips)

    if not all_clips:
        logger.warning("No clips extracted from chunks. Running global rule-based fallback.")
        return fallback_rule_based_selection(transcript_data, requested_count, min_len, max_len)

    # Global deduplication & score ranking
    all_clips.sort(key=lambda x: x["score"], reverse=True)
    deduped = []
    for clip in all_clips:
        overlap = any(
            max(clip["start"], ex["start"]) < min(clip["end"], ex["end"]) and
            (min(clip["end"], ex["end"]) - max(clip["start"], ex["start"])) / max(1, min(clip["end"]-clip["start"], ex["end"]-ex["start"])) > 0.4
            for ex in deduped
        )
        if not overlap:
            deduped.append(clip)

    final_clips = deduped[:requested_count]
    if final_clips and not any(c.get("is_master_reel") for c in final_clips):
        final_clips[0]["is_master_reel"] = True

    return final_clips


def fallback_rule_based_selection(transcript_data: dict, requested_count: int, min_len: int, max_len: int) -> list:
    """Fallback segment selection if AI APIs are unavailable or fail, supporting up to 80 clips."""
    segments = transcript_data.get("segments", [])
    if not segments:
        return []

    target_duration = (min_len + max_len) / 2
    clips = []
    curr_start = segments[0]["start"] if segments else 0.0

    viral_hooks = [
        ("DON'T MISS THIS 🤫", "The Untold Truth Nobody Shares 💀"),
        ("PAY ATTENTION ⚠️", "Stop Doing This Immediately 🛑"),
        ("WATCH TILL END 🔥", "Why 99% Of People Fail At This 📈"),
        ("THE SECRET REVEALED 🤯", "The 1 Thing That Changes Everything ✨"),
        ("NEVER IGNORE THIS 🚩", "What They Never Told You ❌"),
        ("LIFE CHANGING ADVICE 💡", "The Rule That Changes The Game 🎯"),
        ("DO NOT SKIP THIS 🛑", "What Happens When You Realize This ⚡"),
        ("THE REAL TRUTH 🤫", "The Strategy 99% of People Miss 🚀"),
    ]
    
    for idx, seg in enumerate(segments):
        if seg["end"] - curr_start >= target_duration:
            hook_pair = viral_hooks[len(clips) % len(viral_hooks)]
            
            clips.append({
                "start": round(curr_start, 2),
                "end": round(seg["end"], 2),
                "score": 8 if len(clips) == 0 else 7,
                "hook_text": hook_pair[0],
                "title": f"{hook_pair[1]} (Part {len(clips) + 1})",
                "alt_titles": [
                    f"Why Everyone Is Wrong About This #{len(clips) + 1} 💀",
                    f"The Secret Hack You Need To Know #{len(clips) + 1} 🔥",
                    f"Watch This Before It's Too Late #{len(clips) + 1} ⚠️"
                ],
                "description": "Watch this clip to understand the key lesson. Like and subscribe for more viral breakdowns!",
                "hashtags": ["Shorts", "Viral", "MustWatch", "Trending", "ForYou", "Mindset"],
                "reason": "Automated speech cadence segment with high energy pacing.",
                "is_master_reel": (len(clips) == 0)
            })
            curr_start = seg["end"]
            if len(clips) >= requested_count:
                break
                
    return clips

