from dataclasses import dataclass, field
import os
import threading
import time
import uuid

from .data import infer, profile
from .ml import detect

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


def create(name, df, labels=None, replace=None):
    schema = {name: infer(df[name], name) for name in df.columns}
    version = (df, schema)
    ds = Dataset(name, version, version, labels)
    prune()
    SESSIONS.pop(replace, None)
    if len(SESSIONS) >= MAX_SESSIONS:
        del SESSIONS[min(SESSIONS, key=lambda key: SESSIONS[key].expires)]
    key = uuid.uuid4().hex
    SESSIONS[key] = ds
    return {"id": key, **ds.state()}
