import os
import sys
import json
import logging
from dotenv import load_dotenv

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding='utf-8')

load_dotenv()
logging.basicConfig(level=logging.INFO)

from app.pipeline.selector import select_clips_with_ai
from app.config import settings

mock_transcript = {
    "duration": 120.0,
    "segments": [
        {"start": 0.0, "end": 4.5, "text": "Welcome back everyone. Today we're diving into the future of artificial intelligence."},
        {"start": 4.5, "end": 12.0, "text": "Most people think AI will just replace simple jobs, but that is a massive misunderstanding."},
        {"start": 12.0, "end": 28.0, "text": "Here is the shocking truth: The biggest shift is not automation, it's agency. Software is learning to make decisions autonomously and collaborate with humans in real-time."},
        {"start": 28.0, "end": 40.0, "text": "If you don't adapt your workflow right now, you will be left behind within the next twelve months. It is that urgent."},
        {"start": 40.0, "end": 55.0, "text": "Let's take a quick sponsor break before we get to our next topic on cloud computing..."},
        {"start": 55.0, "end": 75.0, "text": "Back to the show. The single biggest mistake founders make when pitching investors is talking about features instead of distribution."},
        {"start": 75.0, "end": 95.0, "text": "Nobody cares about your 100 features. They care about how you get your first 10,000 paying users. If you nail distribution, everything else follows."},
        {"start": 95.0, "end": 115.0, "text": "That's why distribution always beats product in competitive markets. Remember that."}
    ]
}

def test_selector():
    print(f"Configured Keys: Groq={bool(settings.GROQ_API_KEY)}, Gemini={bool(settings.GEMINI_API_KEY)}")
    
    print("\n--- Testing Groq AI Provider ---")
    groq_clips = select_clips_with_ai(
        mock_transcript,
        provider="groq",
        requested_count=2,
        min_len=15,
        max_len=45
    )
    print(f"Groq Returned {len(groq_clips)} clips:")
    for i, c in enumerate(groq_clips, 1):
        print(f"[{i}] Catchy Title: {c['title']}")
        print(f"    Hook: {c['hook_text']} | Score: {c['score']}/10 | Range: {c['start']}s -> {c['end']}s")
        print(f"    Reason: {c['reason']}")

    print("\n--- Testing Gemini AI Provider (with Fallback) ---")
    gemini_clips = select_clips_with_ai(
        mock_transcript,
        provider="gemini",
        requested_count=2,
        min_len=15,
        max_len=45
    )
    print(f"Gemini / Fallback Returned {len(gemini_clips)} clips:")
    for i, c in enumerate(gemini_clips, 1):
        print(f"[{i}] Catchy Title: {c['title']}")
        print(f"    Hook: {c['hook_text']} | Score: {c['score']}/10 | Range: {c['start']}s -> {c['end']}s")
        print(f"    Reason: {c['reason']}")

if __name__ == "__main__":
    test_selector()
