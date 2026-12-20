import os
from pathlib import Path
import re
import json
import logging
import requests
from typing import List, Dict, Any, Optional
from app.config import settings
from app.privacy import is_local

logger = logging.getLogger(__name__)

def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:48] or "broll"


_STOCK_GROUPS = (
    "phone phones smartphone cellphone mobile मोबाइल फोन फ़ोन", "bottle bottles बोतल",
    "car cars कार गाड़ी gaadi", "bicycle cycle साइकिल", "product products प्रोडक्ट उत्पाद",
    "riding ride चलाना", "book books किताब किताबें", "cup cups कप", "backpack backpacks bag बैग",
    "motion moving movement गति", "person people इंसान व्यक्ति",
    "motorcycle motorcycles motorbike bike bikes बाइक मोटरसाइकिल",
    "keyboard keyboards कीबोर्ड", "laptop laptops लैपटॉप", "code coding programmer कोडिंग",
    "typing टाइपिंग", "camera cameras कैमरा कैमरे", "photo photos photography photograph photographs photographer photographers tasveer तस्वीर फोटो",
    "city cities शहर शहरों shehar shahar",
    "road roads सड़क सड़क sadak", "sun sunshine sunlight धूप dhoop सूरज suraj",
    "sunset सूर्यास्त शाम shaam", "fitness workout workouts exercise gym जिम फिटनेस कसरत",
    "office ऑफिस workplace", "job jobs career नौकरी जॉब करियर naukri",
    "travel यात्रा सफर", "flight airport उड़ान विमान फ्लाइट एयरपोर्ट",
    "finance money पैसे पैसा", "savings saving बचत",
    "graduation graduate graduated ग्रेजुएशन", "diploma degree डिग्री डिप्लोमा",
    "budget budgeting budgets बजट", "mumbai मुंबई मुम्बई", "education padhai पढ़ाई शिक्षा",
)
_STOCK_ALIASES = {k: group.split()[0] for group in _STOCK_GROUPS for k in group.split()}


def _stock_terms(text):
    return {_STOCK_ALIASES.get(w, w) for w in re.findall(
        r"[a-z0-9]+|[\u0900-\u0963\u0966-\u097f]+", text.casefold()) if len(w)>1}


def local_queries(segments, start, end, limit, timeline=None):
    """Prioritize explicitly licensed user shots. Never infer a location from 'city'."""
    from app.pipeline.broll_catalog import library
    assets = library()
    folder = Path(__file__).resolve().parents[2] / "assets" / "broll"
    for src in sorted(folder.glob("*.mp4")):
        # Precise illustrated overlays need the word-timed Director pass.
        if timeline is not None and src.stem.endswith("_illustration"):
            continue
        if re.fullmatch(r"[\w-]+\.mp4", src.name) and not src.is_symlink():
            illustration = src.stem.endswith("_illustration")
            credit = "ClipStudio · Original motion illustration" if illustration else "Bundled cutaway · "+src.name
            assets.append({"tags":src.stem.removesuffix("_illustration").replace("_"," "), "filepath":str(src),
                           "url":"/api/broll/"+src.name, "credit":credit})
    if timeline is not None:
        from app.pipeline.story_beats import stock_choices
        return stock_choices(timeline,assets,limit)
    mentioned = {}
    for seg in segments:
        if seg.get("end", seg["start"]+1) <= start or seg["start"] >= end:
            continue
        for word in seg.get("words") or [{"word":seg["text"], "start":max(start,seg["start"])}]:
            if start <= word["start"] < end:
                for tag in _stock_terms(word["word"]):
                    mentioned.setdefault(tag, word["start"]-start)
    hits = []
    for asset in assets:
        matches = _stock_terms(asset["tags"]) & mentioned.keys()
        if matches:
            hits.append({"at":min(mentioned[tag] for tag in matches), "query":asset["tags"],
                         "layout":"fullscreen", "local":asset})
    spaced = []
    for hit in sorted(hits,key=lambda q:q["at"]):
        if not spaced or hit["at"]-spaced[-1]["at"]>=2.8:
            spaced.append(hit)
    return spaced[:limit]


def extract_broll_queries(
    transcript_segments: List[Dict[str, Any]],
    clip_start: float,
    clip_end: float,
    max_queries: int = 3,
) -> List[Dict[str, Any]]:
    """
    Picks up to `max_queries` visual B-roll moments + Pexels search queries from transcript text.
    Uses Groq/Gemini if available, with a fast keyword fallback.
    """
    lines = []
    for seg in (transcript_segments or []):
        s = float(seg.get("start", 0.0))
        e = float(seg.get("end", 0.0))
        if e > clip_start and s < clip_end:
            txt = str(seg.get("text") or "").strip()
            if txt:
                lines.append({"t": round(max(0.0, s - clip_start), 2), "text": txt})

    if is_local() or not lines or not settings.PEXELS_API_KEY:
        return []

    prompt = f"""Pick {max_queries} short visual B-roll moments for this video clip.
For each moment, return:
- "at": relative second in the clip (float)
- "query": 2-3 simple English stock-video search words (e.g. "person typing laptop", "stock market chart", "city night traffic")
- "layout": one of "fullscreen", "card", "split"

Return ONLY a valid JSON array: [{{"at": 4.5, "query": "...", "layout": "card"}}].
Lines:
{json.dumps(lines[:20], ensure_ascii=False)}"""

    parsed = None
    if settings.GROQ_API_KEY:
        try:
            from groq import Groq
            client = Groq(api_key=settings.GROQ_API_KEY)
            resp = client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=400,
            )
            raw = (resp.choices[0].message.content or "").strip()
            js, je = raw.find("["), raw.rfind("]")
            if js != -1 and je != -1:
                parsed = json.loads(raw[js:je + 1])
        except Exception as e:
            logger.warning(f"Groq B-roll query extraction failed: {e}")

    if not parsed and settings.GEMINI_API_KEY:
        try:
            from google import genai
            g_client = genai.Client(api_key=settings.GEMINI_API_KEY)
            resp = g_client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
            raw = (getattr(resp, "text", None) or "").strip()
            js, je = raw.find("["), raw.rfind("]")
            if js != -1 and je != -1:
                parsed = json.loads(raw[js:je + 1])
        except Exception as e:
            logger.warning(f"Gemini B-roll query extraction failed: {e}")

    if isinstance(parsed, list) and parsed:
        out = []
        for item in parsed[:max_queries]:
            if isinstance(item, dict) and item.get("query"):
                out.append({
                    "at": float(item.get("at", 3.0)),
                    "query": str(item["query"]).strip(),
                    "layout": str(item.get("layout") or "card"),
                })
        if out:
            return out

    # Only use visual concepts mentioned by the speaker.
    terms = {"laptop":"typing laptop","phone":"using phone","coding":"computer code",
             "office":"office desk","coffee":"coffee cup","money":"counting money",
             "travel":"airport travel","camera":"camera lens","train":"train station",
             "workout":"gym exercise","study":"reading books","market":"market chart",
             "paise":"counting money","पैसे":"counting money","किताब":"reading books"}
    out = []
    for line in lines:
        for token, query in terms.items():
            if token in line["text"].lower() and not any(x["query"]==query for x in out):
                out.append({"at":line["t"],"query":query,"layout":"card"})
                break
    return out[:max_queries]


def fetch_pexels_broll_clip(query: str) -> Optional[Dict[str, str]]:
    """
    Fetches & caches a vertical HD stock clip from Pexels Free Video API.
    Returns {"filepath": ..., "url": "/api/broll/<filename>"} or None if unavailable.
    """
    if is_local():
        return None
    cache = os.path.join(settings.STORAGE_DIR, "broll_cache")
    os.makedirs(cache, exist_ok=True)
    slug = _slugify(query)
    cached_name = f"pexels_{slug}.mp4"
    cached_path = os.path.join(cache, cached_name)

    if os.path.exists(cached_path) and os.path.getsize(cached_path) > 10000:
        return {"filepath": cached_path, "url": f"/api/broll/{cached_name}"}

    api_key = (settings.PEXELS_API_KEY or "").strip()
    if not api_key:
        return None

    try:
        resp = requests.get(
            "https://api.pexels.com/videos/search",
            headers={"Authorization": api_key},
            params={"query": query, "orientation": "portrait", "per_page": 3},
            timeout=12,
        )
        if resp.status_code != 200:
            logger.warning(f"Pexels API returned {resp.status_code}: {resp.text[:150]}")
            return None

        videos = resp.json().get("videos") or []
        if not videos:
            return None

        # Pick best HD MP4 link (<= 1080px wide)
        best_link = None
        for vf in (videos[0].get("video_files") or []):
            if vf.get("file_type") == "video/mp4":
                w = int(vf.get("width") or 0)
                if 480 <= w <= 1280:
                    best_link = vf.get("link")
                    break
        if not best_link and videos[0].get("video_files"):
            best_link = videos[0]["video_files"][0].get("link")

        if not best_link:
            return None

        dl = requests.get(best_link, stream=True, timeout=25)
        if dl.status_code == 200:
            with open(cached_path, "wb") as f:
                for chunk in dl.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
            if os.path.exists(cached_path) and os.path.getsize(cached_path) > 10000:
                return {"filepath": cached_path, "url": f"/api/broll/{cached_name}"}
    except Exception as e:
        logger.warning(f"Failed to fetch Pexels B-roll for '{query}': {e}")

    return None

