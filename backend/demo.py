"""The public demo: every visitor gets a private copy of Adda that is soon deleted."""

import os
import secrets
import shutil
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import HTTPException, Request

from backend import files
from backend.config import ROOT

MINUTES = 60
MESSAGES = 8  # for one visitor
RECORDINGS = 4
ADDRESS_MESSAGES = 16  # a day, for everyone behind one internet address
DAY_MESSAGES = 40  # for all visitors: the provider's free plan is small
DAY_RECORDINGS = 40
MAX_VISITORS = 100
GRACE = 300  # seconds for a reply that is still being written when the time is up
DAY = 24 * 3600
SAMPLES = [
    ROOT / "tests" / "files" / name for name in ("library-handbook.pdf", "housing-rules.pdf")
]


@dataclass
class Visitor:
    path: Path
    started: float
    used: dict[str, int] = field(default_factory=dict)


visitors: dict[str, Visitor] = {}
spent: list[tuple[float, str, str]] = []  # time, kind, address; only in memory
folder: Path | None = None
lock = threading.Lock()


def on() -> bool:
    return os.environ.get("ADDA_DEMO", "").strip().lower() == "yes"


def address(request: Request) -> str:
    # The host's network sets this header itself, so a visitor cannot choose it.
    client = request.client.host if request.client else ""
    return request.headers.get("cf-connecting-ip") or client


def sample_copy() -> Path:
    """A new database that already holds the sample files."""
    global folder
    if folder is None or not folder.exists():
        folder = Path(tempfile.mkdtemp(prefix="adda-demo-"))
        for sample in SAMPLES:
            files.add(folder / "samples", sample.name, sample.read_bytes())
    path = folder / f"{secrets.token_hex(16)}.db"
    shutil.copyfile(folder / "samples", path)
    return path


def start() -> str:
    """Lets a visitor in and returns their secret token."""
    sweep()
    with lock:
        if len(visitors) >= MAX_VISITORS:
            raise HTTPException(503, "The demo is full right now. Try again in a while.")
        token = secrets.token_urlsafe(32)
        visitors[token] = Visitor(sample_copy(), time.monotonic())
        return token


def find(token: str) -> Visitor | None:
    visitor = visitors.get(token)
    if visitor and time.monotonic() - visitor.started < MINUTES * 60:
        return visitor
    return None


def end(token: str) -> None:
    with lock:
        if visitor := visitors.pop(token, None):
            visitor.path.unlink(missing_ok=True)


def sweep() -> None:
    """Deletes the chats of visitors whose time is up."""
    now = time.monotonic()
    for token, visitor in list(visitors.items()):
        if now - visitor.started > MINUTES * 60 + GRACE:
            end(token)
    with lock:
        spent[:] = [item for item in spent if now - item[0] < DAY]
        if folder and folder.exists():
            # A reply that ends after its visitor left can leave a file behind.
            known = {visitor.path for visitor in visitors.values()}
            for path in folder.glob("*.db"):
                if path not in known:
                    path.unlink(missing_ok=True)


def spend(request: Request, token: str, kind: str) -> str | None:
    """Counts one message or recording. Returns what is wrong when a limit is reached."""
    each, day = {
        "message": (MESSAGES, DAY_MESSAGES),
        "recording": (RECORDINGS, DAY_RECORDINGS),
    }[kind]
    sweep()
    with lock:
        visitor, where = visitors[token], address(request)
        today = [item for item in spent if item[1] == kind]
        if visitor.used.get(kind, 0) >= each:
            return f"That was the last {kind} of this demo. Run your own copy to continue."
        if len(today) >= day or sum(item[2] == where for item in today) >= ADDRESS_MESSAGES:
            return "The demo has reached its limit for today. Try again tomorrow."
        visitor.used[kind] = visitor.used.get(kind, 0) + 1
        spent.append((time.monotonic(), kind, where))
    return None


def close() -> None:
    visitors.clear()
    if folder:
        shutil.rmtree(folder, ignore_errors=True)
