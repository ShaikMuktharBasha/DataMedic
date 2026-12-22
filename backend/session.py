from dataclasses import dataclass, field
from contextlib import contextmanager
import os
import threading
import time
import uuid
from fastapi import HTTPException

from .data import infer, profile
from .ml import detect
from .redis_sessions import RedisSessions

TTL = int(os.getenv("DATAMEDIC_TTL_SECONDS", "1800"))
MAX_SESSIONS = int(os.getenv("DATAMEDIC_MAX_SESSIONS", "8"))
LOCK = threading.RLock()
SESSIONS = {}


@dataclass
class Dataset:
    name: str
    original: tuple
    current: tuple
    labels: set | None = None
    revision: int = 0
    sensitivity: float = 5
    history: list = field(default_factory=list)
    pending: tuple | None = None
    expires: float = field(default_factory=lambda: time.monotonic() + TTL)

    def __post_init__(self):
        self.refresh()
        self.baseline = self.quality

    def refresh(self):
        self.quality = profile(*self.current)
        self.detection = detect(*self.current, self.sensitivity)

    def state(self):
        return {"name": self.name, "profile": self.quality, "baseline": self.baseline,
                "detection": self.detection, "revision": self.revision,
                "canUndo": bool(self.history), "sensitivity": self.sensitivity,
                "sample": self.labels is not None}

    def mutate(self, version):
        self.current = version
        self.revision += 1
        self.pending = None
        self.refresh()


def prune():
    now = time.monotonic()
    for key in list(SESSIONS):
        if SESSIONS[key].expires <= now:
            del SESSIONS[key]

STORE_URL = os.getenv("KV_URL") or os.getenv("REDIS_URL")
ENCRYPTION_KEY = os.getenv("DATAMEDIC_SESSION_KEY")
SHARED = RedisSessions(STORE_URL, ENCRYPTION_KEY, TTL, Dataset) if STORE_URL and ENCRYPTION_KEY else None


def require_store():
    if SHARED is None and (os.getenv("VERCEL") or STORE_URL):
        raise HTTPException(503, "Shared dataset storage is not configured.")


@contextmanager
def lookup(key, *, write=False):
    require_store()
    if SHARED:
        with SHARED.access(key, write=write) as dataset:
            if dataset is None:
                expired()
            yield dataset
    else:
        with LOCK:
            prune()
            dataset = SESSIONS.get(key)
            if dataset is None:
                expired()
            dataset.expires = time.monotonic() + TTL
            yield dataset


def expired():
    raise HTTPException(404, "This dataset has expired. Load the sample or upload your file again.")


def delete(key):
    require_store()
    if SHARED:
        SHARED.delete(key)
    else:
        with LOCK:
            SESSIONS.pop(key, None)


def create(name, df, labels=None, replace=None):
    require_store()
    schema = {name: infer(df[name], name) for name in df.columns}
    version = (df, schema)
    ds = Dataset(name, version, version, labels)
    key = uuid.uuid4().hex
    if SHARED:
        SHARED.create(key, ds)
        if replace:
            SHARED.delete(replace)
    else:
        prune()
        SESSIONS.pop(replace, None)
        if len(SESSIONS) >= MAX_SESSIONS:
            del SESSIONS[min(SESSIONS, key=lambda key: SESSIONS[key].expires)]
        SESSIONS[key] = ds
    return {"id": key, **ds.state()}
