"""Server-only vision APIs. A failed request never switches providers."""
import base64
import re

import requests

from app.config import settings
from app.privacy import is_local


_ENDPOINTS = {
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "openai": "https://api.openai.com/v1/responses",
    "anthropic": "https://api.anthropic.com/v1/messages",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
}


def _key(provider):
    return getattr(settings, provider.upper()+"_API_KEY").strip()


def configured() -> dict[str, str]:
    choices = {}
    for name in _ENDPOINTS:
        model = getattr(settings, name.upper()+"_VISION_MODEL").strip()
        pattern = r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127}"
        if name == "groq":
            pattern += r"(?:/[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127})?"
        if _key(name) and re.fullmatch(pattern, model):
            choices[name] = model
    return choices


def _payload(provider, model, prompt, image):
    mime = re.fullmatch(r"data:(image/(?:jpeg|png|webp));base64", image.partition(",")[0])
    raw = image.partition(",")[2]
    if not mime or not raw or len(raw) > 4_000_000:
        raise ValueError("Expected an inline thumbnail sheet")
    base64.b64decode(raw, validate=True)
    key = _key(provider)
    if provider == "gemini":
        parts = [{"text": prompt}, {"inlineData": {"mimeType": mime[1], "data": raw}}]
        return {"x-goog-api-key": key}, {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 4096}}
    if provider == "anthropic":
        source = {"type":"base64", "media_type": mime[1], "data": raw}
        content = [{"type":"image","source":source},{"type":"text","text":prompt}]
        return {"anthropic-version":"2026-10-21", "x-api-key":key}, {
            "model":model, "messages":[{"role":"user","content":content}], "max_tokens":4096}
    headers = {"Authorization":"Bearer "+key}
    if provider == "openai":
        content = [{"type":"input_text","text":prompt},{"type":"input_image","image_url":image}]
        return headers, {"model":model, "input":[{"role":"user","content":content}],
                         "store":False, "max_output_tokens":4096,
                         "text":{"format":{"type":"json_object"}}}
    content = [{"type":"text","text":prompt},{"type":"image_url","image_url":{"url":image}}]
    return headers, dict(model=model,messages=[dict(role="user",content=content)],temperature=0,
                         max_completion_tokens=3200,response_format={"type":"json_object"})


def _extract(provider, payload):
    if provider == "groq":
        return payload["choices"][0]["message"]["content"]
    if provider == "gemini":
        blocks = payload["candidates"][0]["content"]["parts"]
        return "".join(p["text"] for p in blocks if "text" in p and not p.get("thought"))
    if provider == "anthropic":
        return "".join(b["text"] for b in payload["content"] if b["type"]=="text")
    return "".join(p["text"] for item in payload["output"] if item["type"]=="message"
                   for p in item["content"] if p["type"]=="output_text")


def chat(provider: str, prompt: str, image: str) -> tuple[str, str]:
    if is_local() or provider not in configured():
        raise ValueError("Vision API disabled or unconfigured")
    model = configured()[provider]
    headers, body = _payload(provider, model, prompt, image)
    try:
        reply = requests.post(_ENDPOINTS[provider].format(model=model), headers=headers,
                              json=body, timeout=(5,60), allow_redirects=False)
        if reply.status_code != 200:
            raise RuntimeError
        text = _extract(provider, reply.json()).strip()
    except (requests.RequestException, RuntimeError, ValueError, KeyError,
            IndexError, AttributeError, TypeError):
        raise ValueError(f"{provider} vision request failed") from None
    if not text or len(text)>65536:
        raise ValueError("Missing or oversized vision response")
    return re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I), model
