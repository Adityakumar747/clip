"""On-device English and Hindi narration with optional Piper voices."""
from functools import lru_cache
from pathlib import Path
from threading import Lock
import wave

VOICES = Path(__file__).resolve().parents[1] / "models" / "voices"
NAMES = {"en":"en_US-lessac-medium", "hi":"hi_IN-priyamvada-medium"}
SECONDARY = {"en":"en_US-joe-medium", "hi":"hi_IN-pratham-medium"}
_lock = Lock()


def _path(language, speaker):
    names = NAMES if speaker == "A" else SECONDARY
    return VOICES / (names[language] + ".onnx")


def installed(language, speaker):
    path = _path(language, speaker)
    return path.is_file() and path.with_suffix(".onnx.json").is_file()


def voice_info():
    return {
        language: {
            speaker: {"name": names[language].split("-")[1].capitalize(),
                      "installed": installed(language, speaker)}
            for speaker, names in (("A", NAMES), ("B", SECONDARY))
        }
        for language in NAMES
    }


@lru_cache(maxsize=4)
def _load(language, speaker="A"):
    from piper import PiperVoice
    path = _path(language, speaker)
    if not installed(language, speaker):
        raise RuntimeError("Local voice missing. Download the Piper model in the setup guide.")
    return PiperVoice.load(path)


def narrate(text, language, path, speaker="A"):
    narrate_cues([text], language, path, speaker)


def narrate_cues(cues, language, path, speaker):
    """Keep each caption boundary at the actual end of its synthesized audio."""
    ends = []
    with _lock:
        voice = _load(language, speaker)
        with wave.open(str(path), "wb") as wav:
            wav.setparams((1, 2, voice.config.sample_rate, 0, "NONE", "not compressed"))
            for text in cues:
                start = wav.getnframes()
                voice.synthesize_wav(text.strip(), wav, set_wav_format=False)
                if wav.getnframes() == start:
                    raise ValueError("Cannot synthesize an empty phrase.")
                ends.append(wav.getnframes() / wav.getframerate())
    return ends


def _install_secondary():
    """Explicit setup only. Never download a voice while editing or rendering."""
    from hashlib import sha256
    from tempfile import TemporaryDirectory
    from urllib.request import urlopen

    # Newer Joe builds require Piper 1.5. Match the app's pinned 1.4.2.
    revision = "e7229f7d33a10e145e109b886d661984201ac3c4"
    digests = {
        "en": ("d2caa63aca0fccb155105e959e393e5c0c0f03a1f388ef5ba217b83ef860c760",
               "3d6d5410b3795cb1950595247ef8f06190719e6fdbfa3a2356d8ec368e1aad33",
               "58afce0321b8d9c46d7cdf9c16500cc55a793b4220212dba6b70fb788b3baf06"),
        "hi": ("89cf491ea99e69b27c94599cecea3f0fc6aeacb30f4ccdb12897f659868df29e",
               "b68edd2cd7950dd436314013b7cd12e9699e5a3f6fe5af5af94294cf6aa7b9fd",
               "169964b0871667f6793416d4b35e97357a68ba1ad01df8580c28048989ee7693"),
    }
    VOICES.mkdir(parents=True, exist_ok=True)
    print("Review each model card for usage terms. Pratham's dataset is CC BY-NC-SA 4.0.")
    for language, name in SECONDARY.items():
        locale, voice, quality = name.split("-")
        base = f"https://huggingface.co/rhasspy/piper-voices/resolve/{revision}/{language}/{locale}/{voice}/{quality}"
        with TemporaryDirectory(dir=VOICES) as folder:
            for suffix, digest in zip((".MODEL_CARD", ".onnx.json", ".onnx"), digests[language]):
                dest = VOICES / (name + suffix)
                if dest.exists():
                    if sha256(dest.read_bytes()).hexdigest() != digest:
                        raise RuntimeError(f"Existing file differs. Check {dest} before installing.")
                    continue
                remote = "MODEL_CARD" if suffix == ".MODEL_CARD" else dest.name
                tmp = Path(folder) / dest.name
                with urlopen(f"{base}/{remote}", timeout=120) as response:
                    data = response.read(65_000_000)
                if sha256(data).hexdigest() != digest:
                    raise RuntimeError(f"Unexpected download for {dest.name}.")
                tmp.write_bytes(data)
                tmp.replace(dest)
        print(f"Verified {name}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--install-secondary", action="store_true", required=True,
                        help="Install Joe and Pratham. Check model and dataset terms before use.")
    parser.parse_args()
    _install_secondary()
