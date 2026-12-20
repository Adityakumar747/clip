"""Opt-in local speech evaluation. No reference text is passed to the decoder."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unicodedata
from urllib.request import urlopen

from app.pipeline import transcriber
from app.privacy import local_scope


REVISION = "3fbd2e385b37b6e3a129640533f882b1e3316c93"
BASE = f"https://huggingface.co/datasets/DataCatalystAI/DataCatalyst_Multilingual_TTS_Sample/resolve/{REVISION}"
LANGUAGES = {"en": "English", "hi": "Hindi", "hinglish": "Hinglish"}


def tokens(text):
    text = unicodedata.normalize("NFC", text).casefold()
    text = re.sub(r"(?<=\d),(?=\d)", "", text.replace("’", "").replace("'", ""))
    text = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", text)
    return "".join(
        str(unicodedata.decimal(c)) if c.isdecimal() else
        c if c.isalnum() or unicodedata.category(c).startswith("M") or c in ".%₹$€£+-" else " "
        for c in text
    ).split()


def distance(expected, actual):
    costs = list(range(len(actual) + 1))
    for i, a in enumerate(expected, 1):
        diagonal, costs[0] = costs[0], i
        for j, b in enumerate(actual, 1):
            prev = costs[j]
            costs[j] = diagonal if a == b else 1 + min(diagonal, costs[j-1], prev)
            diagonal = prev
    return costs[-1]


def fetch(folder, name):
    target = folder / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with urlopen(f"{BASE}/{name}", timeout=45) as response:
        target.write_bytes(response.read(5_000_000))


def paths(mode, number):
    prefix = LANGUAGES[mode]
    key = f"tts_{mode}_{number:03}"
    return key, f"{prefix}/audio/{key}.wav", f"{prefix}/utterances.json"


def evaluate(folder, model, mode, numbers):
    metrics = Counter()
    for number in numbers:
        key, wav, labels = paths(mode, number)
        segments, _ = transcriber.local_segments(model, str(folder / wav), mode)
        raw = " ".join(segment.text.strip() for segment in segments)
        # Read the publisher's transcript only after recognition is complete.
        metadata = json.loads((folder / labels).read_text(encoding="utf-8-sig"))
        label, = [record["text"] for record in metadata if record["id"] == key]
        reference = re.sub(r"\[[^\]]+\]", " ", label)
        expected, actual = tokens(reference), tokens(raw)
        if not expected:
            raise ValueError(f"Missing reference for {key}")
        errors = distance(expected, actual)
        metrics.update(clips=1, words=len(expected), errors=errors)
        if mode == "hinglish":
            normalized = tokens(transcriber._romanize(reference))
            metrics.update(roman_words=len(normalized),
                           roman_errors=distance(normalized, tokens(transcriber._romanize(raw))))
        print(f"{key}  {errors}/{len(expected)}", flush=True)
    print(mode, dict(metrics), f"raw WER {100 * metrics['errors'] / metrics['words']:.1f}%", flush=True)
    if metrics["roman_words"]:
        print(f"Romanized WER {100 * metrics['roman_errors'] / metrics['roman_words']:.1f}%")
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--local", type=Path, help="Existing DataCatalyst evaluation dataset root")
    sources.add_argument("--datacatalyst", action="store_true",
                         help="Download private temporary copies for internal evaluation only under DEL-1.0")
    parser.add_argument("--mode", choices=LANGUAGES)
    parser.add_argument("--split", choices=["dev", "heldout", "all"], default="all")
    args = parser.parse_args()
    numbers = {"dev": range(1,4), "heldout": range(4,7), "all": range(1,7)}[args.split]
    modes = [args.mode] if args.mode else list(LANGUAGES)
    with TemporaryDirectory() as tmp, local_scope(True):
        folder = args.local or Path(tmp)
        model = transcriber.get_whisper_model()
        print("Offline Whisper", os.getenv("LOCAL_WHISPER_MODEL", "small"), args.split, flush=True)
        if args.datacatalyst:
            print("DataCatalyst DEL-1.0. Internal evaluation only. No commercial use, training or redistribution.")
            files = {f for mode in modes for n in numbers for f in paths(mode,n)[1:]}
            with ThreadPoolExecutor(max_workers=3) as pool:
                list(pool.map(lambda name: fetch(folder, name), files))
        for mode in modes:
            evaluate(folder, model, mode, numbers)


if __name__ == "__main__":
    main()
