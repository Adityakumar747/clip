import os
import subprocess
import logging
from faster_whisper import WhisperModel

logger = logging.getLogger(__name__)

# Cached model - reset to None forces fresh load at startup
_model = None

def get_whisper_model():
    global _model
    if _model is None:
        logger.info("Loading Faster-Whisper model: tiny (CPU int8)...")
        _model = WhisperModel("tiny", device="cpu", compute_type="int8")
        logger.info("Whisper model loaded.")
    return _model

def extract_audio_wav(video_path: str) -> str:
    """
    Pre-extracts audio from video to a WAV file.
    Whisper processes WAV ~4x faster than decoding MP4 inline.
    """
    wav_path = os.path.splitext(video_path)[0] + "_audio.wav"
    if os.path.exists(wav_path):
        return wav_path

    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vn",                # no video
        "-ar", "16000",       # 16kHz mono — exactly what Whisper needs
        "-ac", "1",
        "-f", "wav",
        wav_path
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0:
        logger.warning(f"Audio extraction failed, using video directly: {result.stderr.decode()[:200]}")
        return video_path  # fallback
    logger.info(f"Audio extracted to: {wav_path}")
    return wav_path

def transcribe_audio(video_path: str, language: str = "auto", cancel_check: callable = None) -> dict:
    """
    Transcribes audio using faster-whisper (tiny model, int8 CPU).
    Pre-extracts audio to WAV for maximum speed.
    Supports live cancellation checks.
    Returns dict with language, duration, text, segments (with word timestamps).
    """
    if cancel_check and cancel_check():
        raise RuntimeError("Transcription aborted: Job was cancelled by user.")

    model = get_whisper_model()
    lang_param = None if language in ["auto", None, ""] else language

    # Pre-extract audio for speed
    audio_path = extract_audio_wav(video_path)

    if cancel_check and cancel_check():
        raise RuntimeError("Transcription aborted: Job was cancelled by user.")

    logger.info(f"Starting transcription for {audio_path}")

    segments_raw, info = model.transcribe(
        audio_path,
        word_timestamps=True,
        language=lang_param,
        beam_size=1,
        best_of=1,
        vad_filter=True,   # skip silent sections automatically
        vad_parameters={"min_silence_duration_ms": 500}
    )

    segments = []
    full_text_list = []

    for seg in segments_raw:
        if cancel_check and cancel_check():
            raise RuntimeError("Transcription aborted: Job was cancelled by user.")
        seg_dict = {
            "start": round(seg.start, 2),
            "end": round(seg.end, 2),
            "text": seg.text.strip(),
            "words": []
        }
        if seg.words:
            for w in seg.words:
                seg_dict["words"].append({
                    "word": w.word.strip(),
                    "start": round(w.start, 2),
                    "end": round(w.end, 2),
                    "probability": round(w.probability, 2)
                })
        segments.append(seg_dict)
        full_text_list.append(seg.text.strip())

    return {
        "language": info.language,
        "duration": info.duration,
        "text": " ".join(full_text_list),
        "segments": segments
    }
