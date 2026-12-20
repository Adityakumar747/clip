"""Per-job policy, isolated from other requests and publisher workers."""
from contextlib import contextmanager
from contextvars import ContextVar

_policy = ContextVar("clipstudio_local", default=False)

def is_local() -> bool:
    return _policy.get()


@contextmanager
def local_scope(enabled):
    token = _policy.set(bool(enabled) or is_local())
    try:
        yield
    finally:
        _policy.reset(token)
