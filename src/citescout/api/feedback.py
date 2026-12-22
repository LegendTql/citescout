"""Feedback store shared by every front-end: one JSON object per line."""

from __future__ import annotations

import os
from pathlib import Path

from citescout.api.schema import Feedback


def feedback_path() -> Path:
    base = os.environ.get("XDG_DATA_HOME")
    root = Path(base) if base else Path.home() / ".local" / "share"
    return root / "citescout" / "feedback.jsonl"


def record(fb: Feedback, path: Path | None = None) -> None:
    path = path or feedback_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.fchmod(fd, 0o600)
        os.write(fd, (fb.model_dump_json() + "\n").encode("utf-8"))
    finally:
        os.close(fd)
