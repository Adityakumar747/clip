import os
import re
import json
import math
import wave
import array
import shutil
import subprocess
import logging
from typing import Optional, List, Dict, Any, Callable
from app.config import settings
from app.privacy import is_local

logger = logging.getLogger(__name__)

# Cached local fallback model
_model = None
_NON_LATIN_INDIC_RE = re.compile(r"[\u0900-\u097F\u0600-\u06FF]")


def get_whisper_model():
    global _model
    if _model is None:
        from app.config import whisper_model_name
        model_size = whisper_model_name()
        logger.info(f"Loading local Faster-Whisper model: {model_size} (CPU int8)...")
        from faster_whisper import WhisperModel
        try:
            _model = WhisperModel(model_size, device="cpu", compute_type="int8", local_files_only=is_local())
        except (OSError, RuntimeError, ValueError) as exc:
            if is_local():
                raise RuntimeError("Offline transcription needs a local Whisper model. "
                                   "Set LOCAL_WHISPER_MODEL to an installed model folder.") from exc
            raise
        logger.info("Local Whisper model loaded.")
    return _model


def extract_audio_wav(video_path: str) -> str:
    """
    Pre-extracts 16kHz mono WAV audio from video for fast transcription & waveform analysis.
    """
    wav_path = os.path.splitext(video_path)[0] + "_audio.wav"
    if os.path.exists(wav_path) and os.path.getsize(wav_path) > 1000:
        return wav_path

    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vn",
        "-ar", "16000",
        "-ac", "1",
        "-f", "wav",
        wav_path,
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0:
        logger.warning(f"Audio extraction failed, using video directly: {result.stderr.decode(errors='ignore')[:200]}")
        return video_path
    logger.info(f"Audio extracted to: {wav_path}")
    return wav_path


def _extract_compact_mp3_chunks(audio_or_video_path: str, chunk_seconds: int = 1200) -> List[Dict[str, Any]]:
    """
    Encodes input audio into compact 16kHz mono 48kbps MP3 (~360KB/min) so long videos
    fit cleanly inside Groq Whisper's 25MB upload limit, splitting if >20MB.
    Returns list of {"path": str, "offset": float, "is_temp": bool}.
    """
    base_dir = os.path.dirname(os.path.abspath(audio_or_video_path))
    stem = os.path.splitext(os.path.basename(audio_or_video_path))[0]
    mp3_path = os.path.join(base_dir, f"{stem}_groq_tmp.mp3")

    cmd = [
        "ffmpeg", "-y",
        "-i", audio_or_video_path,
        "-vn", "-ar", "16000", "-ac", "1", "-b:a", "48k",
        mp3_path,
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if res.returncode != 0 or not os.path.exists(mp3_path):
        raise RuntimeError("Failed to prepare compact MP3 for Groq Whisper.")

    size_mb = os.path.getsize(mp3_path) / (1024 * 1024)
    if size_mb <= 20.0:
        return [{"path": mp3_path, "offset": 0.0, "is_temp": True}]

    # Split into 20-minute MP3 chunks for 1+ hour videos
    chunk_dir = os.path.join(base_dir, f"{stem}_groq_chunks")
    os.makedirs(chunk_dir, exist_ok=True)
    pattern = os.path.join(chunk_dir, "part_%03d.mp3")
    split_cmd = [
        "ffmpeg", "-y",
        "-i", mp3_path,
        "-f", "segment",
        "-segment_time", str(chunk_seconds),
        "-c", "copy",
        pattern,
    ]
    subprocess.run(split_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    try:
        os.remove(mp3_path)
    except Exception:
        pass

    parts = sorted(f for f in os.listdir(chunk_dir) if f.endswith(".mp3"))
    out = []
    for idx, fname in enumerate(parts):
        out.append({
            "path": os.path.join(chunk_dir, fname),
            "offset": float(idx * chunk_seconds),
            "is_temp": True,
            "cleanup_dir": chunk_dir,
        })
    return out


def _obj_to_dict(obj: Any) -> dict:
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    return {k: getattr(obj, k) for k in dir(obj) if not k.startswith("_")}


def _align_words_to_text(new_text: str, orig_words: List[Dict[str, Any]], seg_start: float, seg_end: float) -> List[Dict[str, Any]]:
    """
    Re-distributes word-level timestamps cleanly across `new_text` while keeping
    lip-sync alignment with original Whisper word timings.
    """
    tokens = [t for t in new_text.strip().split() if t]
    if not tokens:
        return []

    if orig_words and len(orig_words) == len(tokens):
        return [
            {
                "word": tokens[i],
                "start": round(float(orig_words[i]["start"]), 2),
                "end": round(float(orig_words[i]["end"]), 2),
                "probability": float(orig_words[i].get("probability", 0.95)),
            }
            for i in range(len(tokens))
        ]

    span_start = float(orig_words[0]["start"]) if orig_words else float(seg_start)
    span_end = float(orig_words[-1]["end"]) if orig_words else float(seg_end)
    total_dur = max(0.25, span_end - span_start)

    # Weight duration proportionally by character length (+1 base weight)
    weights = [max(1, len(tok)) + 1 for tok in tokens]
    total_w = float(sum(weights))
    cur = span_start
    aligned: List[Dict[str, Any]] = []
    for tok, w in zip(tokens, weights):
        w_dur = total_dur * (w / total_w)
        aligned.append({
            "word": tok,
            "start": round(cur, 2),
            "end": round(cur + w_dur, 2),
            "probability": 0.95,
        })
        cur += w_dur
    return aligned


def _parse_json_array(raw: str) -> Optional[List[Dict[str, Any]]]:
    if not raw:
        return None
    j_s = raw.find("[")
    j_e = raw.rfind("]")
    if j_s == -1 or j_e == -1 or j_e <= j_s:
        return None
    try:
        parsed = json.loads(raw[j_s:j_e + 1])
        return parsed if isinstance(parsed, list) else None
    except Exception:
        return None


def _call_hinglish_llm_batch(prompt: str) -> Optional[List[Dict[str, Any]]]:
    """
    Calls Groq LLMs first, then falls back to Gemini if Groq fails or rate-limits.
    """
    if is_local():
        return None
    if settings.GROQ_API_KEY:
        from groq import Groq
        client = Groq(api_key=settings.GROQ_API_KEY)
        groq_models = [
            "llama-3.3-70b-versatile",
            "openai/gpt-oss-120b",
            "qwen/qwen3-32b",
            "llama-3.1-8b-instant",
        ]
        for m in groq_models:
            try:
                resp = client.chat.completions.create(
                    model=m,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.1,
                    max_tokens=3000,
                )
                raw = (resp.choices[0].message.content or "").strip()
                parsed = _parse_json_array(raw)
                if parsed is not None:
                    return parsed
            except Exception as e:
                logger.warning(f"Hinglish conversion failed on Groq model {m}: {e}")

    if settings.GEMINI_API_KEY:
        try:
            from google import genai
            g_client = genai.Client(api_key=settings.GEMINI_API_KEY)
            for gm in ("gemini-2.5-flash", "gemini-2.0-flash"):
                try:
                    resp = g_client.models.generate_content(model=gm, contents=prompt)
                    raw = (getattr(resp, "text", None) or "").strip()
                    parsed = _parse_json_array(raw)
                    if parsed is not None:
                        return parsed
                except Exception as ge:
                    logger.warning(f"Hinglish conversion failed on Gemini model {gm}: {ge}")
        except Exception as e:
            logger.warning(f"Gemini client init failed during Hinglish conversion: {e}")

    return None


def _build_hinglish_prompt(
    payload: List[Dict[str, Any]],
    prev_context: List[str],
    context_hint: str = "",
) -> str:
    hint_line = f"\nTopic/Names context (spell these accurately): {context_hint}\n" if context_hint.strip() else ""
    prev_line = (
        f"\nPrevious lines for context only (DO NOT include in output): {json.dumps(prev_context, ensure_ascii=False)}\n"
        if prev_context else ""
    )
    return f"""You are an expert Hinglish subtitle editor for viral Indian YouTube Shorts & Reels.
Convert EVERY spoken line below into 100% pure, natural, accurate **Romanized Hinglish** (Hindi written in clean English/Roman alphabet, keeping natural English words in proper English).
{hint_line}{prev_line}
STRICT RULES:
1. ZERO Devanagari (अ-ह) and ZERO Urdu/Arabic script allowed in output. Every single word must use only Roman/English letters (A-Z, a-z, 0-9, standard punctuation).
2. Convert ALL Hindi/Urdu words into standard, easy-to-read Indian Hinglish spelling (e.g. "आज मैं आपको बताऊंगा" -> "Aaj main aapko bataunga"; use natural spellings like "main", "hai", "hain", "kya", "kyunki", "lekin", "phir", "aapko", "matlab", "samajh").
3. Keep natural English words in proper English spelling (e.g. "business", "market", "video", "career", "mistake", "AI", "subscribe"). Do NOT translate English words into Hindi.
4. Fix obvious speech-to-text phonetic errors using the surrounding context, WITHOUT changing the speaker's meaning or adding extra sentences.
5. Keep every item concise, natural, and mapped to the exact same array index "i".
6. Output ONLY a valid JSON array: [{{"i": 0, "text": "..."}}].

Input:
{json.dumps(payload, ensure_ascii=False)}"""


_HINDI_WORDS = {
    "लाइट":"light", "रिकॉर्ड":"record", "रिकॉर्डिंग":"recording",
    "साइड":"side", "लेफ्ट":"left", "राइट":"right", "मूव":"move", "शूट":"shoot",
    "क्लिप":"clip", "स्टोरी":"story", "सेकंड":"second", "मिनट":"minute", "प्रोजेक्ट":"project",
    "हम":"hum", "एक":"ek", "नया":"naya", "बना":"bana", "रहे":"rahe", "रही":"rahi",
    "अपनी":"apni", "सबसे":"sabse", "पहले":"pehle", "उसके":"uske", "बाद":"baad", "लिखेंगे":"likhenge",
    "करेंगे":"karenge", "है":"hai", "काम":"kaam", "शुरू":"shuru", "अब":"ab",
    "मैं": "main", "मैंने": "maine", "हैं": "hain", "क्या": "kya", "कैसे": "kaise",
    "क्योंकि": "kyunki", "यह": "yeh", "वह": "woh", "और": "aur", "हूँ": "hoon",
    "नहीं": "nahin", "पहला": "pehla", "पहली": "pehli", "अपना": "apna", "मेरा": "mera",
    "आपको": "aapko", "बात": "baat", "हिंदी": "Hindi", "अच्छा": "achha", "आज": "aaj",
    "मेरी":"meri", "मेरे":"mere", "वीडियो":"video", "अच्छी":"achchi", "थी":"thi", "थीं":"thin",
    "क्लाइंट":"client", "क्लाइंट्स":"clients", "ग्राहक":"grahak", "होने":"hone", "होगा":"hoga",
    "कहा":"kaha", "भुगतान":"bhugtan", "क्यों":"kyun", "आप":"aap", "नही":"nahi",
    "ज़रूरी":"zaroori", "जरूरी":"zaroori", "की":"ki", "स्क्रीन":"screen", "कैमरा":"camera",
    "कैमरे":"camera", "कहानी":"kahani", "कोई":"koi", "करना":"karna", "एडिट":"edit",
    "रुपये":"rupaye", "हज़ार":"hazaar", "लाख":"lakh", "करोड़":"crore", "चाहिए":"chahiye",
    "खरीदना":"kharidna", "खरीदो":"kharido", "फोन":"phone", "फ़ोन":"phone", "पोस्ट":"post",
}
# Common spoken particles and borrowed English terms use conventional Roman spelling.
_HINDI_WORDS.update({
    "अगर":"agar","भी":"bhi","कि":"ki","का":"ka","के":"ke","तो":"toh","पर":"par","ने":"ne",
    "से":"se","जब":"jab","जो":"jo","या":"ya","फिर":"phir","में":"mein","हाँ":"haan",
    "कर":"kar","रहा":"raha","रहें":"rahein","हूं":"hoon","हो":"ho","था":"tha","थे":"the",
    "यही":"yahi","ये":"ye","वो":"woh","मेरी":"meri","आपकी":"aapki","आपके":"aapke","आपका":"aapka",
    "बाद":"baad","लिए":"liye","सकते":"sakte","होगी":"hogi","हुआ":"hua","चाहते":"chahte",
    "आने":"aane","जाना":"jaana","आना":"aana","लेने":"lene","करने":"karne","हमें":"humein",
    "तरह":"tarah","जैसे":"jaise","साल":"saal","मुझे":"mujhe","हमारी":"hamari","बहुत":"bahut",
    "समझ":"samajh","पता":"pata","लोग":"log","लेकिन":"lekin","सोच":"soch","देख":"dekh",
    "सिर्फ":"sirf","थोड़ा":"thoda","ज़िंदगी":"zindagi","जिंदगी":"zindagi","ज़िन्दगी":"zindagi",
    "बाहर":"bahar","घर":"ghar","खुद":"khud","एक्चुअली":"actually","यहाँ":"yahaan","यहां":"yahaan",
    "इंडिया":"India","इण्डिया":"India","कनाडा":"Canada","कैनेडा":"Canada","कैनडा":"Canada",
    "जॉब":"job","जॉब्स":"jobs","सोशल":"social","मीडिया":"media","लाइफ":"life",
    "करियर":"career","कैरियर":"career","फैमिली":"family","फैमली":"family","एजुकेशन":"education",
    "लोन":"loan","सेविंग्स":"savings","सेविंग":"saving","यूज़":"use","यूज":"use","यूज़र्स":"users",
    "रियलिटी":"reality","ग्राउंड":"ground","प्लान":"plan","प्लैन":"plan","गाइज":"guys","गाइज़":"guys",
    "स्टार्ट":"start","टाइम":"time","चेंज":"change","क्लियर":"clear","क्लैरिटी":"clarity","सेट":"set",
    "चेंजेस":"changes","चेंजिस":"changes","चेंजिज":"changes","चेंजेज":"changes","अपने":"apne",
    "गाईज":"guys","प्लाइन":"plan","तीन":"teen","दो":"do","सौ":"sau","सात":"saat","चार":"chaar",
    "गाइस":"guys","गाईस":"guys","विडियो":"video","मुनिट":"minute","वीडियो":"video",
    "आपको":"aapko","आपके":"aapke","जिंदगी":"zindagi","जाएंगी":"jayengi",
    "देखने":"dekhne","जाओ":"jao","आओ":"aao","सारे":"saare","रह":"reh","बोल":"bol","काफी":"kaafi",
    "जाएगी":"jayegi","जायेगी":"jayegi","जाएगा":"jayega","जायेगा":"jayega","जाए":"jaye",
    "होता":"hota","करते":"karte","चीजें":"cheezein","साथ":"saath","पढ़ाई":"padhai","किया":"kiya",
    "प्लानिंग":"planning","मिनिट":"minute","मूव":"move","चैनल":"channel","करनी":"karni",
    "वापस":"wapas","मिलेगा":"milega","आई":"aayi","होगा":"hoga","इसलिए":"isliye","दोनों":"dono",
    "कॉलेज":"college","कमेंट":"comment","बिजनेस":"business","मार्केटिंग":"marketing","बजट":"budget",
})
_CONSONANTS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
                       "k kh g gh ng ch chh j jh ny t th d dh n t th d dh n p ph b bh m y r l v sh sh s h".split()))
_SIGNS = dict(zip("अआइईउऊऋएऐओऔािीुूृेैोौंँः", "a aa i ee u oo ri e ai o au aa i ee u oo ri e ai o au n n h".split()))
_SIGNS.update(dict(zip("०१२३४५६७८९", "0123456789")))


def _romanize(text):
    """Offline fallback preserving Latin names and English phrases."""
    def word(match):
        token = match.group()
        if token in _HINDI_WORDS:
            return _HINDI_WORDS[token]
        result = []
        for i, char in enumerate(token):
            if char in _CONSONANTS:
                result.append(_CONSONANTS[char])
                if i+1 < len(token) and token[i+1] in _CONSONANTS:
                    result.append("a")
            elif char in _SIGNS:
                result.append(_SIGNS[char])
            elif char not in "़्":
                result.append(char)
        return "".join(result)
    return re.sub(r"[\u0900-\u097f]+", word, text.replace("।", "."))


def _romanize_segments(segments):
    return [dict(seg, text=_romanize(seg.get("text", "")),
                 words=[dict(w, word=_romanize(w["word"])) for w in (seg.get("words") or [])])
            for seg in segments]


def apply_glossary(transcript, glossary):
    """Apply an explicit show dictionary in one pass, without retiming unrelated words."""
    aliases = {}
    for raw, replacement in (glossary or {}).items():
        if not isinstance(raw, str) or not isinstance(replacement, str):
            continue
        key, value = raw.strip().casefold(), " ".join(replacement.split())
        if not key or not value or len(key)>80 or len(value)>80 or any(c in value for c in "{}\\"):
            continue
        if len(aliases)>=250:
            break
        aliases[key] = value
        if transcript.get("language")=="hinglish":
            aliases.setdefault(_romanize(key).casefold(), value)
    if not aliases:
        return transcript
    # Python's \b treats Indic vowel signs as delimiters. Include them explicitly.
    pattern = re.compile(r"(?<![\w\u0900-\u0963])(?:" +
                         "|".join(map(re.escape,sorted(aliases,key=len,reverse=True))) +
                         r")(?![\w\u0900-\u0963])", re.I)
    def replace(text):
        return pattern.sub(lambda m: aliases.get(m[0].casefold(), m[0]),text)
    edited = []
    for segment in transcript.get("segments", []):
        text = replace(segment.get("text", ""))
        words = segment.get("words") or []
        if words:
            changed = [dict(w,word=replace(w["word"])) for w in words]
            # A phrase correction or token split requires fresh timing for this segment.
            if (len(text.split())!=len(words) or
                    (text!=segment.get("text") and all(w["word"]==v["word"] for w,v in zip(changed,words)))):
                changed = _align_words_to_text(text, words, segment["start"], segment["end"])
            edited.append(dict(segment, text=text, words=changed))
        else:
            edited.append(dict(segment, text=text))
    out = dict(transcript, segments=edited, text=" ".join(s["text"] for s in edited))
    if "words" in transcript:
        out["words"] = [w for seg in edited for w in seg.get("words") or []]
    return out


def _same_facts(before, after):
    # Reject model rewrites that change numbers, monetary units or negation.
    def facts(text):
        text = _romanize(text).casefold().replace(",", "")
        return (re.findall(r"\d+(?:\.\d+)?|[%$₹]", text),
                len(re.findall(r"\b(?:na|nahi+n?|nhi|mat|never|no|not|bina|cannot|without)\b|n['’]t\b",text)))
    return facts(before)==facts(after)


def local_language(language):
    return None if language in ("auto","hinglish","") else language


def local_segments(model,path,mode,hint="",cancel_check=None):
    """Retry low-confidence or wrong-script speech once with explicit Hindi decoding."""
    code=local_language(mode)
    options=dict(word_timestamps=True,condition_on_previous_text=False,
                 vad_filter=True,vad_parameters={"min_silence_duration_ms":500,"threshold":.25})
    if mode in ("hi","hinglish"):
        # Hot fallback temperatures often fabricate repeated syllables on code-switched
        # passages. Keep full context windows and allow legitimate short repeats.
        options.update(no_repeat_ngram_size=6,repetition_penalty=1.05,temperature=0)
    prompt=("Hindi और English, सामान्य बातचीत। "+(hint or "")).strip() if mode=="hinglish" else _speech_prompt(mode,hint)
    # Whisper v3 uses 128 mel bins. Shorter Hindi windows prevent a switch
    # of script near the English/Hindi boundary of mixed-language recordings.
    if mode=="hinglish" and getattr(getattr(model,"model",None),"n_mels",None)==128:
        # Faster-Whisper mutates feature_extractor.nb_max_frames when a
        # custom window is supplied. Isolate that state from concurrent jobs.
        from copy import copy
        model=copy(model)
        model.feature_extractor=copy(model.feature_extractor)
        code="hi"
        options.pop("no_repeat_ngram_size",None)
        options.pop("repetition_penalty",None)
        options["chunk_length"]=16
        prompt=("हिंदी और English, सामान्य बातचीत। "+(hint or "").strip()).strip()
    stream,info=model.transcribe(path,language=code,multilingual=code is None,
        beam_size=3 if mode in ("hi","hinglish") else 5,best_of=2,
        initial_prompt=prompt or None,**options)
    if mode not in ("hi","hinglish"):
        return stream,info

    def read(seq):
        lines=[]
        for line in seq:
            if cancel_check and cancel_check():
                raise RuntimeError("Transcription aborted: Job was cancelled by user.")
            lines.append(line)
        return lines

    def wrong(lines):
        text=" ".join(line.text for line in lines)
        foreign=len(re.findall(r"[\u0980-\u0dff\u0e00-\u0eff\u3040-\u30ff\u4e00-\u9fff]",text))
        loop=re.search(r"([^\d]{1,20}?)\1{5,}",text)
        if mode=="hinglish" and re.search(r"[\u0600-\u06ff]{2,}",text):
            return True
        return bool(loop) or foreign>max(2,len(text)//10)

    def quality(lines):
        words=[w for line in lines for w in (getattr(line,"words",None) or [])]
        if not words:
            return 1.
        return sum(getattr(w,"probability",1.) for w in words)/len(words)

    if mode=="hinglish" and getattr(info,"language",None) not in ("hi","en"):
        lines=[]
    else:
        lines=read(stream)
    viable=bool(lines) and not wrong(lines)
    if viable and quality(lines)>=.42:
        return lines,info
    retry,retry_info=model.transcribe(path,language="hi",multilingual=False,beam_size=2,
                                      initial_prompt=hint.strip() or None,**options)
    alternate=read(retry)
    if viable and (not alternate or wrong(alternate) or quality(alternate)<=quality(lines)):
        return lines,info
    lines,info=alternate,retry_info
    if wrong(lines):
        raise ValueError("Speech did not match Hindi or English. Check the audio, language or local model.")
    return lines,info


def _speech_prompt(language, hint):
    # No language bias on auto-detect. Preserve the spoken script by default.
    prompt = {
        "hinglish": "Natural Hindi and English. Write Roman Hinglish and retain English terms.",
        "hi": "हिंदी भाषा। देवनागरी लिपि में लिखें।",
        "en": "English speech, including names and punctuation.",
    }.get(language, "")
    return " ".join(part for part in [prompt, (hint or "").strip()] if part)


def convert_segments_to_hinglish(
    segments: List[Dict[str, Any]],
    context_hint: str = "",
    force: bool = False,
) -> List[Dict[str, Any]]:
    """
    Uses Groq/Gemini LLM to convert Devanagari/Urdu Hindi or broken ASR speech into crisp,
    100% Romanized Hinglish subtitles while keeping English terms intact and preserving
    exact per-segment timing alignment.
    """
    if not segments:
        return segments
    if is_local() or (not settings.GROQ_API_KEY and not settings.GEMINI_API_KEY):
        return _romanize_segments(segments)

    has_non_latin = any(_NON_LATIN_INDIC_RE.search(s.get("text", "")) for s in segments)
    if not force and not has_non_latin:
        return segments

    updated = [dict(s) for s in segments]
    batch_size = 20

    def _process_slice(slice_segs: List[Dict[str, Any]], prev_ctx: List[str]) -> bool:
        payload = [{"i": idx, "text": seg.get("text", "")} for idx, seg in enumerate(slice_segs)]
        prompt = _build_hinglish_prompt(payload, prev_ctx, context_hint=context_hint)
        parsed = _call_hinglish_llm_batch(prompt)
        if not isinstance(parsed, list):
            return False

        by_idx = {
            item.get("i"): str(item.get("text", "")).strip()
            for item in parsed
            if isinstance(item, dict) and item.get("i") is not None
        }
        all_clean = True
        for idx, seg in enumerate(slice_segs):
            new_text = by_idx.get(idx)
            if (new_text and not _NON_LATIN_INDIC_RE.search(new_text)
                    and _same_facts(seg.get("text",""), new_text)):
                seg["text"] = new_text
                seg["words"] = _align_words_to_text(
                    new_text,
                    seg.get("words") or [],
                    float(seg.get("start", 0.0)),
                    float(seg.get("end", 0.0)),
                )
            else:
                all_clean = False
        return all_clean

    for start_idx in range(0, len(updated), batch_size):
        batch = updated[start_idx:start_idx + batch_size]
        prev_ctx = [s.get("text", "") for s in updated[max(0, start_idx - 2):start_idx] if s.get("text")]
        ok = _process_slice(batch, prev_ctx)
        if not ok:
            # Retry in smaller sub-batches of 5 so no Devanagari/Urdu leaks through
            for sub_start in range(0, len(batch), 5):
                sub_batch = batch[sub_start:sub_start + 5]
                if any(_NON_LATIN_INDIC_RE.search(s.get("text", "")) for s in sub_batch) or force:
                    _process_slice(sub_batch, prev_ctx)

    return _romanize_segments(updated)


def _transcribe_with_groq(
    video_path: str,
    language: str = "auto",
    caption_prompt: str = "",
    cancel_check: Optional[Callable[[], bool]] = None,
) -> dict:
    """
    Transcribes audio via Groq `whisper-large-v3-turbo` with word-level timestamps.
    """
    from groq import Groq
    client = Groq(api_key=settings.GROQ_API_KEY)

    lang_norm = (language or "auto").lower().strip()
    groq_lang = None
    if lang_norm == "en":
        groq_lang = "en"
    elif lang_norm == "hi":
        groq_lang = "hi"
    # For "auto" or "hinglish", leave groq_lang=None so mixed Hindi+English code-switching works naturally!

    base_prompt = _speech_prompt(lang_norm, caption_prompt)
    chunks = _extract_compact_mp3_chunks(video_path)
    all_segments: List[Dict[str, Any]] = []
    full_text_list: List[str] = []
    detected_lang = lang_norm
    total_duration = 0.0

    try:
        for ch in chunks:
            if cancel_check and cancel_check():
                raise RuntimeError("Transcription aborted: Job was cancelled by user.")

            offset = float(ch["offset"])
            with open(ch["path"], "rb") as audio_file:
                kwargs: Dict[str, Any] = {
                    "file": (os.path.basename(ch["path"]), audio_file.read()),
                    "model": "whisper-large-v3-turbo",
                    "response_format": "verbose_json",
                    "timestamp_granularities": ["word", "segment"],
                    "prompt": base_prompt,
                    "temperature": 0.0,
                }
                if groq_lang:
                    kwargs["language"] = groq_lang

                resp = client.audio.transcriptions.create(**kwargs)

            data = _obj_to_dict(resp)
            detected_lang = data.get("language") or detected_lang
            chunk_dur = float(data.get("duration") or 0.0)
            total_duration = max(total_duration, offset + chunk_dur)

            raw_words = [_obj_to_dict(w) for w in (data.get("words") or [])]
            raw_segs = [_obj_to_dict(s) for s in (data.get("segments") or [])]

            # Normalize word timestamps with chunk offset
            norm_words = [
                {
                    "word": str(w.get("word") or "").strip(),
                    "start": round(float(w.get("start") or 0.0) + offset, 2),
                    "end": round(float(w.get("end") or 0.0) + offset, 2),
                    "probability": 0.95,
                }
                for w in raw_words
                if str(w.get("word") or "").strip()
            ]

            word_cursor = 0
            for seg in raw_segs:
                seg_s = round(float(seg.get("start") or 0.0) + offset, 2)
                seg_e = round(float(seg.get("end") or 0.0) + offset, 2)
                seg_text = str(seg.get("text") or "").strip()
                if not seg_text:
                    continue

                seg_words = []
                while word_cursor < len(norm_words):
                    w = norm_words[word_cursor]
                    mid = (w["start"] + w["end"]) / 2.0
                    if mid <= seg_e + 0.08:
                        if mid >= seg_s - 0.15 or not seg_words:
                            seg_words.append(w)
                        word_cursor += 1
                    else:
                        break

                if not seg_words:
                    seg_words = _align_words_to_text(seg_text, [], seg_s, seg_e)

                all_segments.append({
                    "start": seg_s,
                    "end": seg_e,
                    "text": seg_text,
                    "words": seg_words,
                })
                full_text_list.append(seg_text)

        if lang_norm == "hinglish":
            all_segments = convert_segments_to_hinglish(
                all_segments,
                context_hint=caption_prompt,
                force=(lang_norm == "hinglish"),
            )
            full_text_list = [s["text"] for s in all_segments]

        return {
            "language": "hinglish" if lang_norm == "hinglish" else str(detected_lang),
            "duration": total_duration,
            "text": " ".join(full_text_list),
            "segments": all_segments,
            "engine": "groq_whisper_large_v3_turbo",
        }
    finally:
        for ch in chunks:
            if ch.get("cleanup_dir") and os.path.exists(ch["cleanup_dir"]):
                shutil.rmtree(ch["cleanup_dir"], ignore_errors=True)
            elif ch.get("is_temp") and os.path.exists(ch["path"]):
                try:
                    os.remove(ch["path"])
                except Exception:
                    pass


def upload_hint(video_path, lang_norm, caption_prompt):
    # A descriptive upload name provides local vocabulary without sending filenames to a provider.
    if lang_norm=="en" and not caption_prompt and is_local():
        name = os.path.splitext(os.path.basename(video_path))[0]
        upload = re.fullmatch(r"[a-f0-9]{8}_([a-zA-Z _-]{8,80})", name)
        if upload:
            terms = re.findall(r"[a-zA-Z]{2,}",upload[1])
            if 3<=len(terms)<=9:
                caption_prompt = " ".join(terms)+"."
    return caption_prompt


def transcribe_audio(
    video_path: str,
    language: str = "auto",
    cancel_check: callable = None,
    caption_prompt: str = "",
) -> dict:
    """
    Transcribes audio with word-level timestamps.
    Uses Groq `whisper-large-v3-turbo` (+ Hinglish smart normalization) as primary engine
    for superior Hinglish/English accuracy, with automatic fallback to local Faster-Whisper.
    """
    if cancel_check and cancel_check():
        raise RuntimeError("Transcription aborted: Job was cancelled by user.")

    # Pre-extract 16kHz mono WAV (also reused by waveform & energy peak analysis)
    audio_path = extract_audio_wav(video_path)

    if cancel_check and cancel_check():
        raise RuntimeError("Transcription aborted: Job was cancelled by user.")

    if not is_local() and settings.GROQ_API_KEY:
        try:
            logger.info(f"Transcribing with Groq whisper-large-v3-turbo (language={language})...")
            return _transcribe_with_groq(
                audio_path,
                language=language,
                caption_prompt=caption_prompt,
                cancel_check=cancel_check,
            )
        except Exception as ge:
            logger.warning(f"Groq Whisper failed ({ge}); falling back to local Faster-Whisper.")

    model = get_whisper_model()
    lang_norm = (language or "auto").lower().strip()
    logger.info("Starting local Faster-Whisper transcription")
    segments_raw,info=local_segments(model,audio_path,lang_norm,caption_prompt,cancel_check)

    segments = []
    full_text_list = []

    def normalize_token(text):
        if lang_norm not in ("hi","hinglish"):
            return text
        text=re.sub(r"(?<=[\u0900-\u097f])[οо]", "ो",text)
        text=re.sub(r"(?<=[\u0900-\u097f])[е]", "े",text)
        return text.replace("जिंदीगी","जिंदगी").replace("जिन्दीगी","जिंदगी")

    for seg in segments_raw:
        if cancel_check and cancel_check():
            raise RuntimeError("Transcription aborted: Job was cancelled by user.")
        seg_dict = {
            "start": round(seg.start, 2),
            "end": round(seg.end, 2),
            "text": normalize_token(seg.text.strip()),
            "words": [],
        }
        if seg.words:
            for w in seg.words:
                previous = seg_dict["words"][-1] if seg_dict["words"] else None
                if previous and previous["word"][-1:].isdigit() and re.fullmatch(r"[,\.]\d+[.,!?]?",w.word.strip()):
                    previous["word"] += w.word.strip()
                    previous["end"] = round(w.end,2)
                    continue
                seg_dict["words"].append({
                    "word": normalize_token(w.word.strip()),
                    "start": round(w.start, 2),
                    "end": round(w.end, 2),
                    "probability": round(w.probability, 2),
                })
        # Whisper sometimes assigns no time to the last token, which would
        # otherwise disappear from both subtitles and the speech timeline.
        words=seg_dict["words"]
        if len(words)>=2 and words[-1]["end"]<=words[-1]["start"] and abs(words[-2]["end"]-words[-1]["start"])<.015:
            previous=words[-2]
            if previous["end"]-previous["start"]>=.12:
                edge=round(previous["end"]-min(.12,(previous["end"]-previous["start"])/2),3)
                previous["end"]=words[-1]["start"]=edge
        segments.append(seg_dict)
        full_text_list.append(seg_dict["text"])

    if lang_norm == "hinglish":
        segments = convert_segments_to_hinglish(segments, context_hint=caption_prompt, force=True)
        full_text_list = [s["text"] for s in segments]

    return {
        "language": "hinglish" if lang_norm == "hinglish" else info.language,
        "duration": info.duration,
        "text": " ".join(full_text_list),
        "segments": segments,
        "engine": "local_faster_whisper",
    }


def extract_audio_waveform_and_silences(
    media_path: str,
    range_start: float = 0.0,
    range_end: Optional[float] = None,
    samples_per_sec: int = 12,
    silence_threshold: float = 0.045,
    min_silence_dur: float = 0.70,
) -> Dict[str, Any]:
    """
    Extracts normalized audio amplitude peaks (`waveform`) and quiet pause intervals (`silences`)
    inside [range_start, range_end] for visual timeline editing and 1-click Auto Cut Silences.
    """
    if not media_path or not os.path.exists(media_path):
        return {"waveform": [], "silences": []}

    wav_path = extract_audio_wav(media_path)
    if not os.path.exists(wav_path) or not wav_path.lower().endswith(".wav"):
        return {"waveform": [], "silences": []}

    try:
        with wave.open(wav_path, "rb") as wf:
            sr = wf.getframerate() or 16000
            n_frames = wf.getnframes()
            total_dur = n_frames / float(sr)
            s_t = max(0.0, float(range_start))
            e_t = min(total_dur, float(range_end)) if range_end and range_end > 0 else total_dur
            if e_t <= s_t:
                return {"waveform": [], "silences": []}

            start_frame = int(s_t * sr)
            end_frame = int(e_t * sr)
            wf.setpos(min(n_frames, start_frame))
            raw_bytes = wf.readframes(max(0, end_frame - start_frame))

        pcm = array.array("h")
        pcm.frombytes(raw_bytes)
        if not pcm:
            return {"waveform": [], "silences": []}

        step = max(1, int(sr / max(1, samples_per_sec)))
        raw_rms: List[float] = []
        times: List[float] = []
        for idx in range(0, len(pcm), step):
            chunk = pcm[idx:idx + step]
            if not chunk:
                continue
            mean_sq = sum(x * x for x in chunk) / float(len(chunk))
            raw_rms.append(math.sqrt(mean_sq))
            times.append(round(s_t + (idx / float(sr)), 2))

        if not raw_rms:
            return {"waveform": [], "silences": []}

        # Normalize against 95th percentile so loud spikes don't flatten speech
        sorted_rms = sorted(raw_rms)
        ref_peak = max(1.0, sorted_rms[int(0.95 * (len(sorted_rms) - 1))])
        waveform = [
            {"t": t, "amp": round(min(1.0, r / ref_peak), 3)}
            for t, r in zip(times, raw_rms)
        ]

        # Detect contiguous silence gaps >= min_silence_dur
        silences: List[List[float]] = []
        sil_start: Optional[float] = None
        bin_dur = 1.0 / max(1, samples_per_sec)
        for pt in waveform:
            if pt["amp"] < silence_threshold:
                if sil_start is None:
                    sil_start = pt["t"]
            else:
                if sil_start is not None:
                    sil_end = pt["t"]
                    if sil_end - sil_start >= min_silence_dur:
                        # Leave tiny 0.12s natural breath margin on each side
                        pad_s = round(sil_start + 0.10, 2)
                        pad_e = round(sil_end - 0.10, 2)
                        if pad_e - pad_s >= 0.35:
                            silences.append([pad_s, pad_e])
                    sil_start = None
        if sil_start is not None:
            sil_end = times[-1] + bin_dur
            if sil_end - sil_start >= min_silence_dur:
                pad_s = round(sil_start + 0.10, 2)
                pad_e = round(sil_end - 0.10, 2)
                if pad_e - pad_s >= 0.35:
                    silences.append([pad_s, pad_e])

        return {"waveform": waveform, "silences": silences}
    except Exception as e:
        logger.warning(f"Waveform extraction failed: {e}")
        return {"waveform": [], "silences": []}


def extract_audio_energy_peaks(video_path: str, top_k: int = 12) -> List[float]:
    """
    Identifies high-energy audio timestamps (laughs, emphasis, excitement) in 5s windows
    to help the AI clip selector prioritize engaging moments.
    """
    data = extract_audio_waveform_and_silences(video_path, samples_per_sec=2)
    wf = data.get("waveform") or []
    if not wf:
        return []

    buckets: Dict[int, List[float]] = {}
    for pt in wf:
        b = int(pt["t"] // 5)
        buckets.setdefault(b, []).append(pt["amp"])

    scored = [
        (b * 5.0 + 2.5, sum(amps) / len(amps))
        for b, amps in buckets.items()
        if amps
    ]
    scored.sort(key=lambda x: x[1], reverse=True)
    return sorted([round(t, 1) for t, _ in scored[:top_k]])
