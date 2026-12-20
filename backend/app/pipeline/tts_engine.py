import os
import uuid
import asyncio
import logging
import edge_tts
from typing import Dict, Any, List
from app.config import settings
from app.pipeline.transcriber import transcribe_audio

logger = logging.getLogger(__name__)

# Curated voice library — tuned for virality and naturalness
VOICES = {
    # === AMERICAN ENGLISH VOICES (US Audience) ===
    "en_us_guy": {
        "id": "en-US-GuyNeural",
        "name": "Guy — US Viral Energy (Fast & Punchy)",
        "language": "en",
        "gender": "male",
        "pitch": "+2Hz",
        "rate": "+22%",  # Fast, energetic — matches Dylan Anderson / Zack D. Films style
        "description": "High-energy American male. Perfect for hype, gaming, and viral shorts.",
    },
    "en_us_christopher": {
        "id": "en-US-ChristopherNeural",
        "name": "Christopher — US Documentary & True Crime",
        "language": "en",
        "gender": "male",
        "pitch": "+0Hz",
        "rate": "+16%",  # Confident, clear pacing
        "description": "Deep authoritative voice. Best for mystery, story, and money content.",
    },
    "en_us_steffan": {
        "id": "en-US-SteffanNeural",
        "name": "Steffan — US Dramatic Storyteller",
        "language": "en",
        "gender": "male",
        "pitch": "+0Hz",
        "rate": "+14%",
        "description": "Smooth dramatic voice. Excellent for suspenseful story-driven content.",
    },
    "en_us_jenny": {
        "id": "en-US-JennyNeural",
        "name": "Jenny — US Natural Conversational Female",
        "language": "en",
        "gender": "female",
        "pitch": "+1Hz",
        "rate": "+18%",  # Lively and natural
        "description": "Warm conversational female voice. Great for lifestyle and general content.",
    },
    "en_us_aria": {
        "id": "en-US-AriaNeural",
        "name": "Aria — US Expressive & Dynamic Female",
        "language": "en",
        "gender": "female",
        "pitch": "+2Hz",
        "rate": "+16%",
        "description": "Expressive dynamic voice. Best for motivation and emotional storytelling.",
    },
    "en_us_davis": {
        "id": "en-US-DavisNeural",
        "name": "Davis — US Casual & Cool",
        "language": "en",
        "gender": "male",
        "pitch": "+0Hz",
        "rate": "+14%",
        "description": "Casual relaxed tone. Great for gaming and comedy content.",
    },
    "en_us_tony": {
        "id": "en-US-TonyNeural",
        "name": "Tony — US Confident Authority",
        "language": "en",
        "gender": "male",
        "pitch": "+0Hz",
        "rate": "+18%",
        "description": "Bold confident delivery. Perfect for money and business content.",
    },
    "en_gb_ryan": {
        "id": "en-GB-RyanNeural",
        "name": "Ryan — British Documentary Narrator",
        "language": "en",
        "gender": "male",
        "pitch": "+0Hz",
        "rate": "+12%",
        "description": "British documentary style. Sophisticated and credible.",
    },

    # === HINDI VOICES (Indian Audience) ===
    "hi_in_madhur": {
        "id": "hi-IN-MadhurNeural",
        "name": "Madhur — Hindi Viral Fact Narrator",
        "language": "hi",
        "gender": "male",
        "pitch": "+2Hz",
        "rate": "+22%",  # Fast and energetic — Facto Madhu style
        "description": "Fast energetic Hindi male. Best for facts, story, and viral content.",
    },
    "hi_in_swara": {
        "id": "hi-IN-SwaraNeural",
        "name": "Swara — Hindi Expressive Storyteller",
        "language": "hi",
        "gender": "female",
        "pitch": "+2Hz",
        "rate": "+18%",
        "description": "Expressive Hindi female voice. Excellent for emotional and dramatic content.",
    },
}

# Default voice per language
DEFAULT_VOICE_EN = "en_us_guy"
DEFAULT_VOICE_HI = "hi_in_madhur"


def get_available_voices() -> Dict[str, Any]:
    return VOICES


def get_voices_for_language(language: str = "en") -> Dict[str, Any]:
    """Returns voices filtered by language code."""
    return {k: v for k, v in VOICES.items() if v["language"] == language}


async def generate_speech_file(
    text: str,
    voice_key: str = DEFAULT_VOICE_EN,
    output_path: str = None,
    rate_override: str = None,
    pitch_override: str = None,
) -> str:
    """
    Generates an MP3 audio file using Edge-TTS neural voice synthesis.
    Supports per-request rate and pitch overrides for fine tuning.
    """
    voice_info = VOICES.get(voice_key) or VOICES.get(DEFAULT_VOICE_EN)
    voice_id = voice_info["id"]
    rate = rate_override or voice_info.get("rate", "+16%")
    pitch = pitch_override or voice_info.get("pitch", "+0Hz")

    if not output_path:
        tts_dir = os.path.join(settings.STORAGE_DIR, "tts")
        os.makedirs(tts_dir, exist_ok=True)
        output_path = os.path.join(tts_dir, f"speech_{uuid.uuid4().hex[:8]}.mp3")

    logger.info(f"TTS synthesis: voice={voice_id}, rate={rate}, pitch={pitch}, chars={len(text)}")

    communicate = edge_tts.Communicate(text=text, voice=voice_id, rate=rate, pitch=pitch)
    try:
        await communicate.save(output_path)
    except Exception:
        import tempfile
        import subprocess
        from app.voice import narrate
        logger.warning("Online voice unavailable, using the local Piper voice.")
        with tempfile.TemporaryDirectory() as folder:
            wav = os.path.join(folder, "local.wav")
            await asyncio.to_thread(narrate, text, "hi" if voice_id.startswith("hi-") else "en", wav)
            try:
                tempo = min(2, max(.5, 1 + float(rate.strip("%")) / 100))
            except ValueError:
                tempo = 1
            await asyncio.to_thread(subprocess.run, ["ffmpeg", "-y", "-v", "error", "-i", wav,
                "-af", f"atempo={tempo}", "-b:a", "160k", output_path], check=True)
    return output_path


def synthesize_and_timestamp(
    text: str,
    voice_key: str = DEFAULT_VOICE_EN,
    rate_override: str = None,
    pitch_override: str = None,
) -> Dict[str, Any]:
    """
    1. Generates neural speech audio via Edge-TTS with optimized settings.
    2. Runs faster-whisper to extract exact word-level timestamps.

    Returns:
        {
            "audio_path": str,
            "duration": float,
            "words": [{"word": str, "start": float, "end": float, "probability": float}],
            "text": str,
            "voice_key": str
        }
    """
    # 1. Synthesize audio synchronously
    audio_path = asyncio.run(
        generate_speech_file(text, voice_key, rate_override=rate_override, pitch_override=pitch_override)
    )

    # 2. Extract millisecond-level word timestamps
    transcription = transcribe_audio(audio_path)

    return {
        "audio_path": audio_path,
        "duration": transcription.get("duration", 0.0),
        "words": transcription.get("words", []),
        "text": text,
        "voice_key": voice_key,
    }
