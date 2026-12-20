"""Rendered media checks and conservative, opt-in correction on the output clock."""
import json
import math
import os
from tempfile import TemporaryDirectory
from pathlib import Path
import re
import subprocess


def _number(raw):
    try:
        x = float(raw)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def review(path, plan):
    metrics, issues = {}, []

    def flag(code, message, at=0., count=1):
        issues.append(dict(code="render_"+code, at=round(max(0., at), 3),
                           message=message, count=count))

    try:
        source = str(Path(path).resolve(strict=True))
        probe = subprocess.run([
            "ffprobe", "-v", "error", "-show_entries",
            "stream=codec_type,width,height,duration,start_time:format=duration",
            "-of", "json", source], capture_output=True, timeout=12, check=True)
        data = json.loads(probe.stdout)
        streams = {s["codec_type"]:s for s in data["streams"]}
        video = streams["video"]
        audio = streams.get("audio")
        duration = _number(video.get("duration")) or _number(data["format"]["duration"])
        if not duration or duration < 0:
            raise ValueError("Missing duration")
        metrics.update(duration=round(duration,3), width=video["width"], height=video["height"])
        target = _number(plan.get("expected_duration") or (plan.get("design") or {}).get("duration"))
        if target and abs(duration-target) > .15:
            flag("length", "Video length differs from the edit. Check the ending.", min(target,duration)-.3)
        args = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-xerror",
                "-threads", "3", "-i", source, "-map", "0:v:0",
                "-vf", "fps=10,scale=240:-2,blackdetect=d=0.35:pic_th=0.98:pix_th=0.07,freezedetect=n=-55dB:d=2.5"]
        if audio:
            ad = _number(audio.get("duration"))
            delay = (_number(audio.get("start_time")) or 0)-(_number(video.get("start_time")) or 0)
            metrics.update(audio_duration=ad, audio_offset=round(delay,4))
            if abs(delay)>.15 or (ad and abs(ad+delay-duration)>.15):
                flag("sync", "Audio and video timing differ. Check sync and the ending.")
            args += ["-map", "0:a:0", "-af", "silencedetect=n=-50dB:d=3,ebur128=peak=true:framelog=verbose"]
        else:
            flag("audio", "No audio stream. Confirm this edit should be silent.")
        result = subprocess.run(args+["-f","null","-"], capture_output=True, check=True,
                                timeout=min(180, max(30, duration*1.25)))
        log = result.stderr.decode("utf8", errors="replace")
        for name, message in (
            ("black", "Near-black video for at least 0.35s. Check the transition."),
            ("freeze", "Nearly identical frames for 2.5s or longer. Check for a freeze."),
            ("silence", "At least three seconds of silence. Check the audio track.")):
            stamps = re.findall(name+r"_start:\s*([0-9.]+)",log)
            if stamps:
                flag(name,message,float(stamps[0]),len(stamps))
        if audio:
            summary = log.rsplit("Summary:",1)[-1]
            loud = re.search(r"I:\s*(\S+) LUFS",summary)
            peak = re.search(r"Peak:\s*(\S+) dBFS",summary)
            if not loud or not peak:
                raise ValueError("Incomplete audio analysis")
            lufs, db = _number(loud[1]), _number(peak[1])
            metrics.update(lufs=lufs,true_peak_db=db)
            if lufs is None or lufs < -25:
                flag("quiet","Very low integrated loudness. Check speech level.")
            elif lufs > -9:
                flag("loud","High integrated loudness. Check dialogue and music balance.")
            if db is not None and db >= 0:
                flag("peak","True peak reaches 0 dBTP or higher. Check for clipping.")
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
        flag("unavailable","Could not complete media checks. Verify playback before publishing.")
        return dict(status="unavailable",metrics=metrics,issues=issues)
    return dict(status="review" if issues else "pass",metrics=metrics,issues=issues)

_LEVELS = {"render_quiet", "render_loud", "render_peak"}


def _silent_tail(path, duration):
    # Inspect all channels, including a short guard before the proposed trim.
    result = subprocess.run([
        "ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-xerror",
        "-ss", str(max(0,duration-.08)), "-i", str(path), "-map", "0:a:0",
        "-af", "volumedetect", "-f", "null", "-"
    ], capture_output=True, check=True, timeout=12)
    log = result.stderr.decode("utf8", errors="replace")
    peak = re.search(r"max_volume:\s*(-?[\d.]+) dB", log)
    return bool(peak and float(peak[1]) <= -80)


def _corrections(path, report):
    codes = {issue["code"] for issue in report["issues"]}
    m = report["metrics"]
    filters, notes = [], []
    if abs(m.get("audio_offset", 0)) > .01:
        return filters, notes
    if "render_sync" in codes:
        # Never synthesize missing dialogue, shorten speech, or move a picture cut.
        if ("render_length" in codes or not m.get("audio_duration")
                or not .15 < m["audio_duration"]-m["duration"] <= 2
                or not _silent_tail(path, m["duration"])):
            return filters, notes
        filters.append(f"atrim=end={m['duration']}")
        notes.append("Removed silent audio after the final video frame.")
    if codes & _LEVELS:
        loudness = m.get("lufs")
        peak = m.get("true_peak_db")
        # Constant gain preserves dynamics. Avoid amplifying long pauses or room noise.
        if loudness is not None and peak is not None and loudness > -45:
            gain = min(-16-loudness, -2-peak, 15)
            if "render_quiet" not in codes or (gain > 0 and "render_silence" not in codes):
                filters.append(f"volume={gain:.2f}dB")
                notes.append(f"Adjusted audio gain by {gain:+.1f} dB.")
    return filters, notes


def _improved(before, after):
    if after["status"] not in ("pass","review"):
        return False
    old = {i["code"]: i.get("count",1) for i in before["issues"]}
    new = {i["code"]: i.get("count",1) for i in after["issues"]}
    if not set(new) < set(old) or any(new[k] > old[k] for k in new):
        return False
    if not (set(old)-set(new)) & (_LEVELS | {"render_sync"}):
        return False
    a,b = before["metrics"], after["metrics"]
    if any(a[k] != b[k] for k in ("width","height","duration")):
        return False
    if set(old) & _LEVELS and (set(new) & _LEVELS or b.get("true_peak_db") is None
                               or b["true_peak_db"] > -.5):
        return False
    return True


def review_and_repair(path, plan):
    """Try one audio-only pass. Preserve the original unless fresh checks improve."""
    original = dict(review(path, plan), repairs=[])
    if original["status"] != "review":
        return original
    source = Path(path)
    if source.is_symlink() or source.suffix.lower() != ".mp4":
        return original
    try:
        filters, notes = _corrections(source, original)
        if not filters:
            return original
        with TemporaryDirectory(dir=source.parent, prefix="audio-review-") as work:
            candidate = Path(work)/"checked.mp4"
            subprocess.run([
                "ffmpeg", "-v", "error", "-nostdin", "-xerror", "-i", str(source),
                "-map", "0", "-c", "copy", "-c:a:0", "aac", "-b:a:0", "192k",
                "-filter:a:0", ",".join(filters), "-movflags", "+faststart", str(candidate)
            ], capture_output=True, check=True, timeout=90)
            result = review(candidate, plan)
            if not _improved(original, result):
                return original
            result.update(repairs=notes, before_metrics=original["metrics"])
            os.replace(candidate, source)
            return result
    except (OSError, ValueError, subprocess.SubprocessError):
        return original
