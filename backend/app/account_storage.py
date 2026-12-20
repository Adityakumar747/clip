"""Seal new provider tokens in SQLite. Keep key files out of database backups."""
import os
from pathlib import Path
from threading import Lock

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings

PREFIX = "sealed:v1:"
lock = Lock()


def provider_cipher(*, create=False):
    secret = settings.STUDIO_CREDENTIAL_KEY.strip()
    if secret:
        return Fernet(secret.encode("ascii"))
    path = Path(settings.STORAGE_DIR) / "provider.key"
    with lock:
        if create and not path.exists():
            path.parent.mkdir(exist_ok=True,parents=True)
            try:
                fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
            except FileExistsError:
                pass
            else:
                with os.fdopen(fd, "wb") as key:
                    key.write(Fernet.generate_key())
        return Fernet(path.read_bytes().strip())


def seal(raw):
    if not raw or raw == "{}":
        return "{}"
    return PREFIX + provider_cipher(create=True).encrypt(raw.encode("utf-8")).decode("ascii")


def unseal(raw):
    if not raw or not raw.startswith(PREFIX):
        return raw  # Legacy channels are upgraded the next time the user reconnects.
    try:
        token = raw[len(PREFIX):].encode("ascii")
        return provider_cipher().decrypt(token).decode("utf-8")
    except (InvalidToken, ValueError, OSError):
        return None  # An unavailable key requires reconnection, never an upload.
