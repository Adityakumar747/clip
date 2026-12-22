"""Workspace vision overrides. Credentials never enter job parameters or browser responses."""
import json
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock
from dataclasses import dataclass, field

from app.account_storage import PREFIX, seal, unseal
from app.config import settings

PROVIDERS = {
    "groq": ("Groq", ["qwen/qwen3.8-27b"]),
    "anthropic": ("Claude", ["claude-haiku-5-5", "claude-sonnet-4-6", "claude-opus-4-7"]),
    "openai": ("OpenAI", ["gpt-4.1-mini", "gpt-4.1", "gpt-4o-mini"]),
    "gemini": ("Gemini", ["gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.5-pro"]),
}
_lock = RLock()


@dataclass(frozen=True)
class Connection:
    model: str
    key: str = field(repr=False)
    source: str = "none"


def valid_model(provider, model):
    pattern = r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127}"
    if provider=="groq":
        pattern += r"(?:/[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127})?"
    return (provider in PROVIDERS and isinstance(model,str) and re.fullmatch(pattern,model)
            and not model.lower().startswith(("sk-","gsk_","aiza","ghp_","github_pat_")))


def _path(provider):
    if provider not in PROVIDERS:
        raise ValueError("Unknown provider")
    return Path(settings.STORAGE_DIR) / "private-connections" / (provider+".sealed")


def resolve(provider):
    path = _path(provider)
    model = getattr(settings,provider.upper()+"_VISION_MODEL").strip()
    key = getattr(settings,provider.upper()+"_API_KEY").strip()
    source = "environment" if key else "none"
    with _lock:
        if path.exists():
            try:
                data = path.read_text(encoding="ascii")
                if not data.startswith(PREFIX):
                    raise ValueError
                record = json.loads(unseal(data) or "")
                if record["provider"]!=provider or not valid_model(provider,record["model"]):
                    raise ValueError
                model = record["model"]
                key = record["key"] or key
                source = "saved"
            except (OSError,ValueError,KeyError,TypeError):
                # A damaged or inaccessible override must never switch accounts silently.
                return Connection(PROVIDERS[provider][1][0],"","saved")
    if not valid_model(provider,model):
        return Connection(PROVIDERS[provider][1][0],"",source)
    return Connection(model,key,source)


def candidate(provider, model, api_key):
    if not valid_model(provider,model):
        raise ValueError
    key = api_key or resolve(provider).key
    if not isinstance(key,str) or not 6<=len(key)<=4096 or not key.isascii() or not key.isprintable() or " " in key or key==model:
        raise ValueError
    return Connection(model,key,"saved")


def save(provider,model,api_key):
    path = _path(provider)
    with _lock:
        current = resolve(provider)
        connection = candidate(provider,model,api_key)
        # A model-only override keeps following an environment key after rotation.
        use_env = (not api_key and current.key == getattr(settings,provider.upper()+"_API_KEY").strip())
        record = dict(provider=provider,model=model,key="" if use_env else connection.key)
        encrypted = seal(json.dumps(record))
        path.parent.mkdir(parents=True,exist_ok=True)
        with NamedTemporaryFile(dir=path.parent,delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(encrypted.encode("ascii"))
        try:
            os.replace(tmp,path)
        finally:
            tmp.unlink(missing_ok=True)


def remove(provider):
    with _lock:
        _path(provider).unlink(missing_ok=True)
