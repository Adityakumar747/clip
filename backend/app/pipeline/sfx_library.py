import os
import wave
import math
import struct
import numpy as np

SFX_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "sfx")


def ensure_sfx_assets():
    """Generates clean, royalty-free synthesized viral intro SFX assets if not present."""
    os.makedirs(SFX_DIR, exist_ok=True)
    sample_rate = 44100

    sfx_files = {
        "whoosh": os.path.join(SFX_DIR, "whoosh.wav"),
        "pop": os.path.join(SFX_DIR, "pop.wav"),
        "hit": os.path.join(SFX_DIR, "hit.wav"),
        "boom": os.path.join(SFX_DIR, "boom.wav"),
        "cinematic_boom": os.path.join(SFX_DIR, "boom.wav"),
        "swoosh": os.path.join(SFX_DIR, "swoosh.wav"),
        "punch": os.path.join(SFX_DIR, "punch.wav"),
        "bell": os.path.join(SFX_DIR, "bell.wav"),
        "glitch": os.path.join(SFX_DIR, "glitch.wav"),
        "riser": os.path.join(SFX_DIR, "riser.wav"),
        "suspense": os.path.join(SFX_DIR, "suspense.wav"),
    }

    # 1. Whoosh SFX (0.45s dynamic frequency swept noise)
    if not os.path.exists(sfx_files["whoosh"]):
        dur = 0.45
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        noise = np.random.uniform(-1.0, 1.0, len(t))
        center = dur * 0.45
        envelope = np.exp(-((t - center) ** 2) / (2 * (0.09 ** 2)))
        mod_sine = np.sin(2 * np.pi * 180 * t)
        audio = (noise * 0.4 + mod_sine * 0.6) * envelope
        _save_wav(sfx_files["whoosh"], _norm(audio, 0.88), sample_rate)

    # 2. Pop SFX (0.12s crisp bubble / UI pop transient)
    if not os.path.exists(sfx_files["pop"]):
        dur = 0.12
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        freq = 1800 * np.exp(-t * 35) + 250
        phase = 2 * np.pi * np.cumsum(freq) / sample_rate
        audio = np.sin(phase) * np.exp(-t * 40)
        _save_wav(sfx_files["pop"], _norm(audio, 0.9), sample_rate)

    # 3. Hit / Impact SFX (0.35s cinematic punch)
    if not os.path.exists(sfx_files["hit"]):
        dur = 0.35
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        freq = 240 * np.exp(-t * 22) + 45
        phase = 2 * np.pi * np.cumsum(freq) / sample_rate
        sub = np.sin(phase) * np.exp(-t * 12)
        transient = np.random.uniform(-0.5, 0.5, len(t)) * np.exp(-t * 70)
        audio = sub * 0.75 + transient * 0.4
        _save_wav(sfx_files["hit"], _norm(audio, 0.95), sample_rate)

    # 4. Cinematic Boom (0.65s deep sub-bass drop / movie trailer impact)
    if not os.path.exists(sfx_files["boom"]):
        dur = 0.65
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        # Pitch sweeps from 160Hz down to 35Hz sub-bass
        freq = 160 * np.exp(-t * 8) + 35
        phase = 2 * np.pi * np.cumsum(freq) / sample_rate
        sub_body = np.sin(phase) * np.exp(-t * 4.5)
        # Initial transient crack
        crack = np.random.uniform(-0.6, 0.6, len(t)) * np.exp(-t * 90)
        audio = sub_body * 0.85 + crack * 0.25
        _save_wav(sfx_files["boom"], _norm(audio, 0.96), sample_rate)

    # 5. Swoosh (0.32s crisp high-velocity whoosh)
    if not os.path.exists(sfx_files["swoosh"]):
        dur = 0.32
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        noise = np.random.uniform(-0.8, 0.8, len(t))
        sweep = np.sin(2 * np.pi * (300 + 1200 * (t / dur) ** 1.5) * t)
        env = np.exp(-((t - 0.15) ** 2) / 0.008)
        audio = (noise * 0.5 + sweep * 0.5) * env
        _save_wav(sfx_files["swoosh"], _norm(audio, 0.88), sample_rate)

    # 6. Punch (0.25s sharp slap / body hit)
    if not os.path.exists(sfx_files["punch"]):
        dur = 0.25
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        f_trans = 450 * np.exp(-t * 40) + 60
        ph = 2 * np.pi * np.cumsum(f_trans) / sample_rate
        body = np.sin(ph) * np.exp(-t * 18)
        noise_burst = np.random.uniform(-0.8, 0.8, len(t)) * np.exp(-t * 110)
        audio = body * 0.7 + noise_burst * 0.5
        _save_wav(sfx_files["punch"], _norm(audio, 0.92), sample_rate)

    # 7. Bell / Ding Chime (0.5s crystal notification chime)
    if not os.path.exists(sfx_files["bell"]):
        dur = 0.5
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        f0 = 1200
        chime = (
            np.sin(2 * np.pi * f0 * t) * 0.6
            + np.sin(2 * np.pi * f0 * 2.76 * t) * 0.25
            + np.sin(2 * np.pi * f0 * 5.4 * t) * 0.15
        ) * np.exp(-t * 7)
        _save_wav(sfx_files["bell"], _norm(chime, 0.85), sample_rate)

    # 8. Glitch (0.22s digital cyber stutter)
    if not os.path.exists(sfx_files["glitch"]):
        dur = 0.22
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        stutter = np.sin(2 * np.pi * 900 * t) * (np.sin(2 * np.pi * 50 * t) > 0)
        noise = np.random.uniform(-0.6, 0.6, len(t)) * np.exp(-t * 15)
        audio = (stutter * 0.6 + noise * 0.4) * np.exp(-t * 8)
        _save_wav(sfx_files["glitch"], _norm(audio, 0.82), sample_rate)

    # 9. Riser (0.8s tension riser sweep)
    if not os.path.exists(sfx_files["riser"]):
        dur = 0.8
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        # Exponential rise from 110Hz to 850Hz
        freq = 110 * np.exp(t * 2.5)
        phase = 2 * np.pi * np.cumsum(freq) / sample_rate
        env = (t / dur) ** 2  # Builds up volume
        noise = np.random.uniform(-0.3, 0.3, len(t)) * (t / dur)
        audio = (np.sin(phase) * 0.75 + noise * 0.3) * env
        _save_wav(sfx_files["riser"], _norm(audio, 0.9), sample_rate)

    # 10. Suspense (0.75s eerie low drone swell)
    if not os.path.exists(sfx_files["suspense"]):
        dur = 0.75
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        drone = (
            np.sin(2 * np.pi * 65 * t) * 0.5
            + np.sin(2 * np.pi * 68.5 * t) * 0.3  # Eerie beat frequency
            + np.sin(2 * np.pi * 130 * t) * 0.2
        ) * np.sin(np.pi * t / dur)  # Smooth swell and decay
        _save_wav(sfx_files["suspense"], _norm(drone, 0.88), sample_rate)

    return sfx_files


def _norm(data: np.ndarray, peak: float = 0.9) -> np.ndarray:
    mx = np.max(np.abs(data)) + 1e-6
    return (data / mx) * peak


def _save_wav(path: str, data: np.ndarray, sample_rate: int):
    int_data = np.int16(data * 32767)
    with wave.open(path, 'w') as f:
        f.setnchannels(1)  # Mono
        f.setsampwidth(2)  # 16-bit
        f.setframerate(sample_rate)
        f.writeframes(int_data.tobytes())


def get_sfx_path(sfx_name: str) -> str:
    sfx_map = ensure_sfx_assets()
    clean_name = sfx_name.lower().strip()
    return sfx_map.get(clean_name, sfx_map["whoosh"])
