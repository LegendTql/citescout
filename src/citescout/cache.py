from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any


class Cache:
    """Small SQLite-backed JSON cache with optional per-entry expiry."""

    def __init__(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS cache "
            "(key TEXT PRIMARY KEY, value TEXT, expires REAL NULL)"
        )
        self._db.commit()

    def get(self, key: str) -> Any | None:
        row = self._db.execute(
            "SELECT value, expires FROM cache WHERE key = ?", (key,)
        ).fetchone()
        if row is None:
            return None
        value, expires = row
        if expires is not None and expires <= time.time():
            return None
        return json.loads(value)

    def set(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        expires = None if ttl_seconds is None else time.time() + ttl_seconds
        self._db.execute(
            "INSERT OR REPLACE INTO cache (key, value, expires) VALUES (?, ?, ?)",
            (key, json.dumps(value), expires),
        )
        self._db.commit()

    def close(self) -> None:
        self._db.close()
