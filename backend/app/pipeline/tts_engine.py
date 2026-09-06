import os
import uuid
import asyncio
import edge_tts
from typing import Dict, Any, List
from app.config import settings
from app.pipeline.transcriber import transcribe_audio

VOICES = {
    # American Voices (US Audience Target)
    "en_us_christopher": {
        "id": "en-US-ChristopherNeural",
        "name": "Christopher (US Documentary & True Crime)",
        "language": "en",
        "gender": "male",
        "pitch": "+0Hz",
        "rate": "+4%",
    },
    "en_us_guy": {
        "id": "en-US-GuyNeural",
        "name": "Guy (US Viral High-Energy & Fast Paced)",
        "language": "en",
        "gender": "male",
        "pitch": "+0Hz",
        "rate": "+6%",
    },
    "en_us_jenny": {
        "id": "en-US-JennyNeural",
        "name": "Jenny (US Natural & Dramatic Storyteller)",
        "language": "en",
        "gender": "female",
        "pitch": "+0Hz",
        "rate": "+4%",
    },
    "en_us_eric": {
        "id": "en-US-EricNeural",
        "name": "Eric (US Deep Cinematic Trailer)",
        "language": "en",
        "gender": "male",
        "pitch": "-2Hz",
        "rate": "+2%",
    },

    # Hindi Voices (Indian Audience Target)
    "hi_in_madhur": {
        "id": "hi-IN-MadhurNeural",
        "name": "Madhur (Hindi Viral Fact / Story Narrator)",
        "language": "hi",
        "gender": "male",
        "pitch": "+0Hz",
        "rate": "+5%",
    },
    "hi_in_swara": {
        "id": "hi-IN-SwaraNeural",
        "name": "Swara (Hindi Expressive Dramatic Storyteller)",
        "language": "hi",
        "gender": "female",
        "pitch": "+0Hz",
        "rate": "+4%",
    }
}


def get_available_voices():
    return VOICES


async def generate_speech_file(text: str, voice_key: str = "en_us_christopher", output_path: str = None) -> str:
    """
    Generates an MP3 audio file using Edge-TTS neural voice synthesis.
    """
    voice_info = VOICES.get(voice_key, VOICES["en_us_christopher"])
    voice_id = voice_info["id"]
    rate = voice_info.get("rate", "+0%")
    pitch = voice_info.get("pitch", "+0Hz")

    if not output_path:
        tts_dir = os.path.join(settings.STORAGE_DIR, "tts")
        os.makedirs(tts_dir, exist_ok=True)
        output_path = os.path.join(tts_dir, f"speech_{uuid.uuid4().hex[:8]}.mp3")

    communicate = edge_tts.Communicate(text=text, voice=voice_id, rate=rate, pitch=pitch)
    await communicate.save(output_path)
    return output_path


def synthesize_and_timestamp(text: str, voice_key: str = "en_us_christopher") -> Dict[str, Any]:
    """
    1. Generates neural speech audio via Edge-TTS.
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
    audio_path = asyncio.run(generate_speech_file(text, voice_key))

    # 2. Extract millisecond-level word timestamps
    transcription = transcribe_audio(audio_path)

    return {
        "audio_path": audio_path,
        "duration": transcription.get("duration", 0.0),
        "words": transcription.get("words", []),
        "text": text,
        "voice_key": voice_key
    }
