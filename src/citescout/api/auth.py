"""The local server's bearer token (never printed or logged here)."""

from __future__ import annotations

import hmac
import os
import secrets
import time
from pathlib import Path

from citescout.config import config_dir


def token_path() -> Path:
    return config_dir() / "serve_token"


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def _write_all(fd: int, data: bytes) -> None:
    try:
        os.fchmod(fd, 0o600)
        while data:
            data = data[os.write(fd, data) :]
    finally:
        os.close(fd)


def load_or_create_token(path: Path | None = None) -> str:
    path = path or token_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    for _ in range(50):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            existing = _read(path)
            if existing:
                return existing
            time.sleep(0.02)  # another writer may not have finished
            continue
        _write_all(fd, token.encode("utf-8"))
        return token
    # the file stayed empty: take it over
    _write_all(os.open(path, os.O_WRONLY | os.O_TRUNC, 0o600), token.encode("utf-8"))
    return token


def token_ok(header: str | None, token: str) -> bool:
    if not token or not header or not header.startswith("Bearer "):
        return False
    given = header[7:]
    if not given:
        return False
    return hmac.compare_digest(given.encode(), token.encode())
