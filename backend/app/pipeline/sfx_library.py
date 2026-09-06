import os
import wave
import math
import struct
import numpy as np

SFX_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "sfx")


def ensure_sfx_assets():
    """Generates clean, royalty-free synthesized whoosh, pop, and riser SFX if not present."""
    os.makedirs(SFX_DIR, exist_ok=True)

    whoosh_path = os.path.join(SFX_DIR, "whoosh.wav")
    pop_path = os.path.join(SFX_DIR, "pop.wav")
    hit_path = os.path.join(SFX_DIR, "hit.wav")

    sample_rate = 44100

    # 1. Whoosh SFX (0.45s dynamic frequency swept noise)
    if not os.path.exists(whoosh_path):
        duration = 0.45
        t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
        # White noise
        noise = np.random.uniform(-1.0, 1.0, len(t))
        # Pitch curve: sweep up then down
        center = duration * 0.45
        envelope = np.exp(-((t - center) ** 2) / (2 * (0.09 ** 2)))
        # Filter modulation
        mod_sine = np.sin(2 * np.pi * 180 * t)
        audio = (noise * 0.4 + mod_sine * 0.6) * envelope
        # Normalize
        audio = audio / (np.max(np.abs(audio)) + 1e-6) * 0.85
        _save_wav(whoosh_path, audio, sample_rate)

    # 2. Pop SFX (0.12s crisp bubble / UI pop transient)
    if not os.path.exists(pop_path):
        duration = 0.12
        t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
        # Fast exponential pitch drop from 1800Hz to 250Hz
        freq = 1800 * np.exp(-t * 35) + 250
        phase = 2 * np.pi * np.cumsum(freq) / sample_rate
        envelope = np.exp(-t * 40)
        audio = np.sin(phase) * envelope
        audio = audio / (np.max(np.abs(audio)) + 1e-6) * 0.9
        _save_wav(pop_path, audio, sample_rate)

    # 3. Hit / Impact SFX (0.35s cinematic punch)
    if not os.path.exists(hit_path):
        duration = 0.35
        t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
        freq = 240 * np.exp(-t * 22) + 45
        phase = 2 * np.pi * np.cumsum(freq) / sample_rate
        sub = np.sin(phase) * np.exp(-t * 12)
        transient = np.random.uniform(-0.5, 0.5, len(t)) * np.exp(-t * 70)
        audio = (sub * 0.75 + transient * 0.4)
        audio = audio / (np.max(np.abs(audio)) + 1e-6) * 0.95
        _save_wav(hit_path, audio, sample_rate)

    return {
        "whoosh": whoosh_path,
        "pop": pop_path,
        "hit": hit_path,
    }


def _save_wav(path: str, data: np.ndarray, sample_rate: int):
    int_data = np.int16(data * 32767)
    with wave.open(path, 'w') as f:
        f.setnchannels(1)  # Mono
        f.setsampwidth(2)  # 16-bit
        f.setframerate(sample_rate)
        f.writeframes(int_data.tobytes())


def get_sfx_path(sfx_name: str) -> str:
    sfx_map = ensure_sfx_assets()
    return sfx_map.get(sfx_name.lower(), sfx_map["whoosh"])
