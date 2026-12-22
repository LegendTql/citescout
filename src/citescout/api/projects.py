"""Uploaded projects: safe zip import and a short-lived in-memory store."""

from __future__ import annotations

import io
import lzma
import posixpath
import stat
import time
import uuid
import zipfile
import zlib
from collections.abc import Callable

from citescout.api.schema import ProjectInfo
from citescout.pipeline.memory import SlotMemory

MAX_ZIP_BYTES = 50 * 1024 * 1024
KEEP_EXT = (".tex", ".bib", ".bbl", ".cls", ".sty")


class ProjectError(ValueError):
    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


def _safe_name(name: str) -> str | None:
    if "\\" in name:
        name = name.replace("\\", "/")
    if name.startswith("/") or name.endswith("/"):
        return None
    parts = name.split("/")
    if any(p in ("..", "") for p in parts):
        return None
    clean = posixpath.normpath(name)
    return clean if clean.lower().endswith(KEEP_EXT) else None


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    return stat.S_ISLNK(info.external_attr >> 16)


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def files_from_zip(data: bytes) -> dict[str, str]:
    """Read a project zip in memory; keep LaTeX files only; never touch the disk."""
    if len(data) > MAX_ZIP_BYTES:
        raise ProjectError("zip_too_large", "project zip is larger than 50 MB")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
        infos = zf.infolist()
    except zipfile.BadZipFile:
        raise ProjectError("bad_zip", "not a valid zip file") from None
    picked: list[tuple[str, zipfile.ZipInfo]] = []
    total = 0
    for info in infos:
        name = _safe_name(info.filename)
        if name is None or _is_symlink(info):
            continue
        total += info.file_size
        if total > MAX_ZIP_BYTES:
            raise ProjectError("zip_too_large", "project is larger than 50 MB unpacked")
        picked.append((name, info))
    tops = {n.split("/")[0] for n, _ in picked if "/" in n}
    if picked and len(tops) == 1 and all("/" in n for n, _ in picked):
        picked = [(n.split("/", 1)[1], i) for n, i in picked]
    out: dict[str, str] = {}
    try:
        for name, info in picked:
            out[name] = _decode(zf.read(info))
    except (
        zipfile.BadZipFile,
        zlib.error,
        lzma.LZMAError,
        OSError,
        EOFError,
        NotImplementedError,
        RuntimeError,
        ValueError,
    ):
        raise ProjectError("bad_zip", "corrupt entry in zip") from None
    return out


def guess_main(files: dict[str, str]) -> str | None:
    has_class = [
        n
        for n in sorted(files)
        if n.lower().endswith(".tex") and r"\documentclass" in files[n]
    ]
    if "main.tex" in has_class:
        return "main.tex"
    return has_class[0] if has_class else None


MAX_PROJECTS = 20


class ProjectStore:
    """Uploaded projects, each kept `ttl_s` seconds; at most `max_items` at once
    (adding one more drops the oldest)."""

    def __init__(
        self,
        ttl_s: float = 3600,
        clock: Callable[[], float] = time.monotonic,
        max_items: int = MAX_PROJECTS,
    ) -> None:
        self._ttl = ttl_s
        self._clock = clock
        self._max = max_items
        self._items: dict[str, tuple[float, dict[str, str], str | None]] = {}
        self._memory: dict[str, SlotMemory] = {}

    def _purge(self) -> None:
        now = self._clock()
        for pid in [p for p, (t, _, _) in self._items.items() if now - t >= self._ttl]:
            self._drop(pid)

    def _drop(self, pid: str) -> None:
        del self._items[pid]
        self._memory.pop(pid, None)

    def add(self, files: dict[str, str], main: str | None) -> ProjectInfo:
        tex = sorted(n for n in files if n.lower().endswith(".tex"))
        if not tex:
            raise ProjectError("no_tex", "the project has no .tex file")
        if main not in files:
            main = guess_main(files)
        self._purge()
        while len(self._items) >= self._max:  # dicts keep insertion order
            self._drop(next(iter(self._items)))
        pid = uuid.uuid4().hex
        self._items[pid] = (self._clock(), dict(files), main)
        bib = sorted(n for n in files if n.lower().endswith(".bib"))
        return ProjectInfo(project_id=pid, main=main, tex_files=tex, bib_files=bib)

    def memory(self, project_id: str) -> SlotMemory | None:
        """The project's slot memory (made on first use, kept as long as the
        project); None for an unknown or expired project."""
        self._purge()
        if project_id not in self._items:
            return None
        return self._memory.setdefault(project_id, SlotMemory())

    def get(self, project_id: str) -> tuple[dict[str, str], str | None] | None:
        self._purge()
        item = self._items.get(project_id)
        return (item[1], item[2]) if item else None
