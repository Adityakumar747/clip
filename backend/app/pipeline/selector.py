import json
import logging
from typing import Optional, List, Dict, Any
from app.config import settings

logger = logging.getLogger(__name__)

def build_selection_prompt(transcript_str: str, requested_count: int, min_len: int, max_len: int) -> str:
    return f"""
You are an elite viral video editor, YouTube Shorts strategist, and TikTok copywriting specialist.
Your mission is to analyze the following timestamped video transcript and extract the absolute BEST viral short clips (vertical 9:16 format).

CRITICAL NON-NEGOTIABLE RULES:
1. QUALITY OVER QUANTITY: The user requested UP TO {requested_count} clips. This is a strict CEILING limit. ONLY return moments that have strong standalone viral appeal (score >= 6/10). If there are only 2 or 3 great moments, return EXACTLY that many. NEVER include boring, filler, or weak segments.
2. STANDALONE CONTEXT: Each clip MUST make 100% sense on its own. No abrupt cutoffs in the middle of sentences or dangling references to omitted conversation.
3. STRONG HOOK & PAYOFF: The first 2-3 seconds must grab attention, and the clip must deliver a clear, satisfying punchline, takeaway, or conclusion.
4. ULTRA-CATCHY VIRAL TITLES: Craft a high-CTR, irresistible title for EVERY clip (under 60 chars). Use curiosity gaps, power words, strong emotional triggers, or bold statements (e.g. "The 1 Mistake Ruining Your Career 😱", "Why 99% Of People Fail At Coding ❌", "He Exposed The Entire Industry... 🔥").
5. PUNCHY HOOK OVERLAY TEXT: Provide a 3-6 word all-caps hook text for the first 2.5 seconds (e.g. "STOP DOING THIS NOW", "THE BRUTAL TRUTH").
6. DURATION CONSTRAINT: Duration strictly between {min_len} and {max_len} seconds.

Transcript:
{transcript_str[:12000]}

Return ONLY a valid JSON array of objects with the following schema:
[
  {{
    "start": 12.5,
    "end": 45.0,
    "score": 9,
    "hook_text": "DON'T MAKE THIS MISTAKE",
    "title": "The 1 Truth Nobody Wants To Hear 🔥",
    "reason": "High emotional opening with a shocking revelation and clear payoff."
  }}
]

Return valid JSON ONLY. Do not include markdown or explanations outside the JSON array.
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

    candidates = json.loads(content.strip())
    valid_clips = []
    
    for c in candidates:
        score = float(c.get("score", 0))
        start = round(float(c.get("start", 0)), 2)
        end = round(float(c.get("end", 0)), 2)
        duration = end - start
        
        if score >= min_score_threshold and min_len <= duration <= max_len + 5:
            # Craft catchy title fallback if AI gave a blank title
            title = str(c.get("title", "")).strip()
            hook_text = str(c.get("hook_text", "")).strip()
            if not title:
                title = f"🔥 {hook_text.title()}" if hook_text else f"Viral Moment ({int(start)}s - {int(end)}s)"
            if not hook_text:
                hook_text = "WATCH THIS 🔥"

            valid_clips.append({
                "start": start,
                "end": end,
                "score": int(score),
                "hook_text": hook_text,
                "title": title,
                "reason": str(c.get("reason", "High-engagement standalone segment"))
            })

    # Sort descending by score
    valid_clips.sort(key=lambda x: x["score"], reverse=True)
    return valid_clips[:requested_count]

def select_clips_with_gemini(
    transcript_data: dict,
    requested_count: int = 10,
    min_len: int = 15,
    max_len: int = 60,
    min_score_threshold: float = 6.0,
    model_name: str = "gemini-2.5-flash"
) -> list:
    """Uses Google Gemini API to analyze transcript and select high-hook viral clips."""
    if not settings.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY is not configured.")

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    segments = transcript_data.get("segments", [])
    formatted_transcript = [f"[{s['start']}s - {s['end']}s] {s['text']}" for s in segments]
    full_transcript_str = "\n".join(formatted_transcript)

    prompt = build_selection_prompt(full_transcript_str, requested_count, min_len, max_len)

    # List of models to try in order of preference
    models_to_try = [model_name, "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]
    # De-duplicate while preserving order
    unique_models = list(dict.fromkeys(models_to_try))

    last_error = None
    for m in unique_models:
        try:
            logger.info(f"Invoking Google Gemini model '{m}' for clip selection...")
            response = client.models.generate_content(
                model=m,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.3,
                    response_mime_type="application/json",
                )
            )
            raw_text = response.text or ""
            valid_clips = parse_and_validate_clips(raw_text, requested_count, min_len, max_len, min_score_threshold)
            logger.info(f"Gemini ({m}) successfully selected {len(valid_clips)} clips.")
            return valid_clips
        except Exception as e:
            logger.warning(f"Gemini model '{m}' failed: {e}")
            last_error = e

    raise last_error or RuntimeError("All Gemini models failed")

def select_clips_with_groq(
    transcript_data: dict,
    requested_count: int = 10,
    min_len: int = 15,
    max_len: int = 60,
    min_score_threshold: float = 6.0,
    model_name: str = "llama-3.3-70b-versatile"
) -> list:
    """Uses Groq API (e.g. Llama 3.3 70B) to analyze transcript and select high-hook viral clips."""
    if not settings.GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY is not configured.")

    from groq import Groq
    client = Groq(api_key=settings.GROQ_API_KEY)
    segments = transcript_data.get("segments", [])
    formatted_transcript = [f"[{s['start']}s - {s['end']}s] {s['text']}" for s in segments]
    full_transcript_str = "\n".join(formatted_transcript)

    prompt = build_selection_prompt(full_transcript_str, requested_count, min_len, max_len)

    # List of models to try in order of preference
    models_to_try = [
        model_name,
        "qwen/qwen3.8-27b",
        "qwen/qwen3.6-27b",
        "llama-3.3-70b-versatile",
        "llama-3.1-8b-instant",
        "groq/compound",
        "groq/compound-mini",
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
    ]
    unique_models = [m for m in dict.fromkeys(models_to_try) if m]

    last_error = None
    for m in unique_models:
        try:
            logger.info(f"Invoking Groq model '{m}' for clip selection...")
            response = client.chat.completions.create(
                model=m,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=2500,
            )
            raw_text = response.choices[0].message.content.strip()
            valid_clips = parse_and_validate_clips(raw_text, requested_count, min_len, max_len, min_score_threshold)
            logger.info(f"Groq ({m}) successfully selected {len(valid_clips)} clips.")
            return valid_clips
        except Exception as e:
            logger.warning(f"Groq model '{m}' failed: {e}")
            last_error = e

    raise last_error or RuntimeError("All Groq models failed")

def select_clips_with_ai(
    transcript_data: dict,
    provider: str = "groq",
    model_name: Optional[str] = None,
    requested_count: int = 10,
    min_len: int = 15,
    max_len: int = 60,
    min_score_threshold: float = 6.0
) -> list:
    """
    Unified AI clip selector with multi-provider support (Groq and Google Gemini)
    and robust automatic fallback.
    """
    provider_clean = (provider or "auto").lower().strip()

    # Route based on provider preference with automatic cross-fallback
    if provider_clean in ("gemini", "google"):
        if settings.GEMINI_API_KEY:
            try:
                return select_clips_with_gemini(
                    transcript_data, requested_count, min_len, max_len, min_score_threshold,
                    model_name=model_name or "gemini-2.5-flash"
                )
            except Exception as e:
                logger.error(f"Gemini selection failed: {e}. Falling back to Groq...")
        
        # Fallback to Groq
        if settings.GROQ_API_KEY:
            try:
                return select_clips_with_groq(
                    transcript_data, requested_count, min_len, max_len, min_score_threshold
                )
            except Exception as e:
                logger.error(f"Groq fallback selection also failed: {e}.")

    elif provider_clean == "groq":
        if settings.GROQ_API_KEY:
            try:
                return select_clips_with_groq(
                    transcript_data, requested_count, min_len, max_len, min_score_threshold,
                    model_name=model_name or "llama-3.3-70b-versatile"
                )
            except Exception as e:
                logger.error(f"Groq selection failed: {e}. Falling back to Gemini...")
        
        # Fallback to Gemini
        if settings.GEMINI_API_KEY:
            try:
                return select_clips_with_gemini(
                    transcript_data, requested_count, min_len, max_len, min_score_threshold
                )
            except Exception as e:
                logger.error(f"Gemini fallback selection also failed: {e}.")

    else: # "auto" or other
        if settings.GEMINI_API_KEY:
            try:
                return select_clips_with_gemini(
                    transcript_data, requested_count, min_len, max_len, min_score_threshold
                )
            except Exception as e:
                logger.warning(f"Auto mode: Gemini failed ({e}), trying Groq...")
        if settings.GROQ_API_KEY:
            try:
                return select_clips_with_groq(
                    transcript_data, requested_count, min_len, max_len, min_score_threshold
                )
            except Exception as e:
                logger.warning(f"Auto mode: Groq failed ({e}).")

    logger.warning("All AI providers failed or no API keys available. Using rule-based fallback.")
    return fallback_rule_based_selection(transcript_data, requested_count, min_len, max_len)

def fallback_rule_based_selection(transcript_data: dict, requested_count: int, min_len: int, max_len: int) -> list:
    """Fallback segment selection if AI APIs are unavailable or fail."""
    segments = transcript_data.get("segments", [])
    if not segments:
        return []

    target_duration = (min_len + max_len) / 2
    clips = []
    curr_start = 0.0
    
    for idx, seg in enumerate(segments):
        if seg["end"] - curr_start >= target_duration:
            duration = seg["end"] - curr_start
            text_snippet = seg["text"].strip()
            hook = text_snippet[:25].upper() if text_snippet else "VIRAL HIGHLIGHT"
            clips.append({
                "start": round(curr_start, 2),
                "end": round(seg["end"], 2),
                "score": 7,
                "hook_text": hook,
                "title": f"🔥 Key Moment #{len(clips) + 1}: {text_snippet[:40]}...",
                "reason": "Automated speech cadence segment."
            })
            curr_start = seg["end"]
            if len(clips) >= requested_count:
                break
                
    return clips
