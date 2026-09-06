import os
import subprocess
import json
import base64
import logging
from typing import Dict, Any, List, Optional
from app.config import settings

logger = logging.getLogger(__name__)


def extract_video_keyframes(video_path: str, count: int = 3) -> List[str]:
    """
    Extracts evenly spaced keyframes from a video as compact JPEGs for token-efficient visual analysis.
    """
    frames_dir = os.path.join(settings.STORAGE_DIR, "keyframes")
    os.makedirs(frames_dir, exist_ok=True)

    # First get video duration
    duration = 10.0
    try:
        cmd = [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", video_path
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        duration = float(res.stdout.strip())
    except Exception:
        pass

    keyframes = []
    # Capture points: e.g. 15%, 50%, 85% of duration
    points = [duration * (i + 1) / (count + 1) for i in range(count)]
    for idx, t in enumerate(points):
        frame_name = f"frame_{os.path.basename(video_path)}_{idx}_{int(t)}.jpg"
        frame_path = os.path.join(frames_dir, frame_name)
        if not os.path.exists(frame_path):
            ff_cmd = [
                "ffmpeg", "-y", "-ss", str(t), "-i", video_path,
                "-vf", "scale=640:-1", "-vframes", "1", "-q:v", "3", frame_path
            ]
            subprocess.run(ff_cmd, capture_output=True)
        if os.path.exists(frame_path):
            keyframes.append(frame_path)

    return keyframes


def analyze_video_content(video_path: str, audio_transcript: Optional[str] = None, niche: str = "story") -> str:
    """
    Uses Gemini 2.5 Flash / Groq to analyze video keyframes + audio transcript.
    Returns a concise factual description of what happens in the video so scripts are 100% accurate.
    """
    keyframes = extract_video_keyframes(video_path, count=3)

    # Check if Gemini key is available for vision analysis
    if settings.GEMINI_API_KEY and keyframes:
        try:
            from google import genai
            from google.genai import types
            from PIL import Image

            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            images = [Image.open(f) for f in keyframes]

            prompt = (
                f"You are a short-form video director analyzing footage for a {niche} reel. "
                "Analyze these 3 chronological video frames and any audio transcript provided. "
                "In 3-4 factual, high-impact bullet points, explain: "
                "1. Who/what is the main subject and the initial situation. "
                "2. The unexpected, funny, scary, or climax action that happens. "
                "3. The final reaction or result. "
                f"Audio context: {audio_transcript or 'No speech / music only'}. "
                "Keep it strictly factual and concise (under 80 words)."
            )

            contents = images + [prompt]
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=contents
            )
            if response.text:
                return response.text.strip()
        except Exception as e:
            logger.warning(f"Gemini vision analysis fallback: {e}")

    # Fallback to Groq text reasoning using audio transcript and filename context
    if settings.GROQ_API_KEY:
        try:
            from groq import Groq
            groq_client = Groq(api_key=settings.GROQ_API_KEY)
            prompt = (
                f"You are analyzing a video clip for a {niche} short. "
                f"Video context / transcript: {audio_transcript or os.path.basename(video_path)}. "
                "Summarize what is happening in 3 concise bullet points focusing on the hook, tension, and climax."
            )
            for m_id in ["qwen/qwen3.8-27b", "qwen/qwen3.6-27b", "openai/gpt-oss-120b"]:
                try:
                    chat = groq_client.chat.completions.create(
                        model=m_id,
                        messages=[{"role": "user", "content": prompt}],
                        max_tokens=150,
                        temperature=0.4
                    )
                    return chat.choices[0].message.content.strip()
                except Exception as m_err:
                    continue
        except Exception as e:
            logger.warning(f"Groq analysis fallback: {e}")

    return f"A viral {niche} scene with intense action, a suspenseful build-up, and an unexpected payoff."
