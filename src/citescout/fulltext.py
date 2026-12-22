"""Paper full text: PDF -> cached plain text, and passage selection.

Where a PDF may come from (see the network politeness rules of the project):
  1. a PDF already on disk: `papers.pdf_path` of the local index, or one this store
     downloaded earlier (`<pdf_dir>/<sha1 of paper.key>.pdf`);
  2. arXiv: the paper's own arXiv id, or the arXiv version the index holds of it as a
     preprint under the same title; the public bulk mirror
     (storage.googleapis.com/arxiv-dataset), and only when it does not have the paper,
     arxiv.org/pdf/<id> at 15 s spacing;
  3. the index's PDF link when its host serves papers free (USENIX, ACL Anthology,
     OpenReview, ...: `index.search.FREE_PDF_HOSTS`);
  4. the open-access PDF OpenAlex lists.
Steps 3 and 4: at most one request every 3 s per host, honouring robots.txt.
Every download: 30 s timeout, 30 MB cap, a PDF (`%PDF` magic), generic User-Agent.
The text of a paper (or a marker that it has none) is cached under `config.dir`.
The index database is never written here.
"""

from __future__ import annotations

import asyncio
import contextlib
import gzip
import hashlib
import ipaddress
import json
import logging
import os
import re
import time
import unicodedata
import urllib.robotparser
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import urljoin, urlparse

from citescout.config import FullTextConfig
from citescout.models import Paper

if TYPE_CHECKING:
    from citescout.http import HttpClient

log = logging.getLogger(__name__)

PDFTOTEXT = "pdftotext"
CONVERT_TIMEOUT = 30.0
MAX_TEXT_CHARS = 400_000
REAP_TIMEOUT = 5.0  # seconds to wait for a killed pdftotext child to be reaped
MIN_TEXT_CHARS = 500
MAX_PDF_BYTES = 30 * 1024 * 1024
MAX_ROBOTS_BYTES = 500_000
MAX_REDIRECTS = 3
MIN_TITLE_OVERLAP = 0.6
TITLE_HEAD_CHARS = 4000
TITLE_MISMATCH = "pdf does not match the paper's title"
NONE_MARKER_DAYS = 7

MIRROR_BASE = "https://storage.googleapis.com/arxiv-dataset/"
MIRROR_LIST = "https://storage.googleapis.com/storage/v1/b/arxiv-dataset/o"
MIRROR_HOST = "storage.googleapis.com"
ARXIV_HOSTS = ("arxiv.org", "www.arxiv.org")
ARXIV_INTERVAL = 15.0  # arxiv.org robots.txt: Crawl-delay 15
HOST_INTERVAL = 3.0  # open-access hosts
ROBOTS_AGENT = "citescout"

WINDOW = 900
OVERLAP = 150

Source = Literal["cache", "local", "arxiv", "index_link", "open_access", "none"]
Fetch = Callable[[str], Awaitable[tuple[int, bytes]]]
Lister = Callable[[str], Awaitable[list[str]]]
Convert = Callable[[Path], Awaitable[str | None]]

_NEW_ID = re.compile(r"(\d{4})\.(\d{4,5})(?:v\d+)?")
_OLD_ID = re.compile(
    r"([a-z]+(?:-[a-z]+)*)(?:\.[A-Z]{2})?/(\d{2})(\d{2})(\d{3})(?:v\d+)?"
)


def valid_arxiv_id(raw: str | None) -> str | None:
    """The bare arXiv id (version suffix removed) when `raw` is a well-formed new-style
    (``2001.00001``) or old-style (``cs/0301001``, ``math.GT/0301001``) id, else None."""
    if not raw or not (_NEW_ID.fullmatch(raw) or _OLD_ID.fullmatch(raw)):
        return None
    return re.sub(r"v\d+$", "", raw)


# ---- arXiv bulk mirror --------------------------------------------------------


def _mirror_prefix(arxiv_id: str) -> str | None:
    bare = valid_arxiv_id(arxiv_id)
    if bare is None:
        return None
    m = _NEW_ID.fullmatch(bare)
    if m:
        return f"arxiv/arxiv/pdf/{m[1]}/{m[1]}.{m[2]}"
    m = _OLD_ID.fullmatch(bare)
    if m:
        return f"arxiv/{m[1]}/pdf/{m[2]}{m[3]}/{m[2]}{m[3]}{m[4]}"
    return None


class MirrorUnavailable(Exception):
    """The mirror could not be asked (outage, timeout): not the same as "not there"."""


async def arxiv_mirror_url(arxiv_id: str, lister: Lister) -> str | None:
    """URL of the highest version of `arxiv_id` on the arXiv bulk mirror; None when it
    is listed as not there (or the id is invalid); raises MirrorUnavailable when the
    listing itself failed.

    `lister(prefix)` returns the object names starting with `prefix`; only names that are
    exactly ``<prefix>v<digits>.pdf`` count (a prefix also matches other ids).
    """
    prefix = _mirror_prefix(arxiv_id)
    if prefix is None:
        return None
    try:
        names = await lister(prefix)
    except Exception as e:
        log.info("arXiv mirror listing failed: %r", e)
        raise MirrorUnavailable(repr(e)) from e
    pat = re.compile(re.escape(prefix) + r"v(\d+)\.pdf")
    versions = [(int(m[1]), n) for n in names if (m := pat.fullmatch(n)) is not None]
    if not versions:
        return None
    return MIRROR_BASE + max(versions)[1]


# ---- pdftotext ----------------------------------------------------------------


async def pdf_to_text(path: Path) -> str | None:
    """Plain text of a PDF through `pdftotext` in reading order; None on any failure.
    (Not `-layout`: it keeps the page layout, so a two-column paper comes out with a
    left-column and a right-column sentence side by side on every line.)

    The path is made absolute and follows `--`, so a name starting with `-` is never an
    option. Output is read in chunks up to 4 x the character cap in bytes; a child that
    prints more is killed and its text cut.
    """
    limit = 4 * MAX_TEXT_CHARS
    buf = bytearray()
    proc = None

    async def run() -> bool:
        nonlocal proc
        proc = await asyncio.create_subprocess_exec(
            PDFTOTEXT,
            "-enc",
            "UTF-8",
            "--",
            str(Path(path).resolve()),
            "-",
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        assert proc.stdout is not None
        while len(buf) < limit:
            chunk = await proc.stdout.read(min(65536, limit - len(buf)))
            if not chunk:
                break
            buf.extend(chunk)
        if len(buf) >= limit:
            return True  # cut: the child is killed in `finally`
        return await proc.wait() == 0

    try:
        ok = await asyncio.wait_for(run(), CONVERT_TIMEOUT)
    except (TimeoutError, OSError, ValueError) as e:
        log.info("pdftotext failed for %s: %r", Path(path).name, e)
        return None
    finally:
        if proc is not None and proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            # bounded: if something else reaped the child, asyncio never sees it exit
            try:
                await asyncio.wait_for(proc.wait(), REAP_TIMEOUT)
            except TimeoutError:
                log.warning("pdftotext child %s not reaped after kill", proc.pid)
    if not ok:
        return None
    text = bytes(buf).decode("utf-8", "replace").replace("\x00", "")
    return text.replace("\x0c", "\n\n")[:MAX_TEXT_CHARS]


# ---- text extracted in layout mode (cached before 2026-12-21) ------------------

_GAP = re.compile(r"\S( {6,})\S")
LAYOUT_SHARE = 0.2  # lines with a column gap above which a text is two-column layout


def _column_split(lines: list[str]) -> int | None:
    """The column where the right column starts, from the lines that hold both."""
    starts: dict[int, int] = {}
    for line in lines:
        m = _GAP.search(line)
        if m:
            at = m.end(1)
            starts[at // 4] = starts.get(at // 4, 0) + 1
    if not starts:
        return None
    bucket = max(starts, key=lambda b: starts[b])
    return bucket * 4


def delayout(text: str) -> str:
    """Text extracted with `pdftotext -layout` from a two-column paper, put back in
    reading order: in each run of two-column lines, the left column's lines, then
    the right column's. Text that is not two-column layout is returned unchanged."""
    lines = text.split("\n")
    filled = [ln for ln in lines if ln.strip()]
    if not filled or sum(1 for ln in filled if _GAP.search(ln)) < LAYOUT_SHARE * len(
        filled
    ):
        return text
    split = _column_split(filled)
    if split is None or split < 20:
        return text
    out: list[str] = []
    left: list[str] = []
    right: list[str] = []

    def flush() -> None:
        out.extend(left)
        if left and right:
            out.append("")
        out.extend(right)
        left.clear()
        right.clear()

    for line in lines:
        if not line.strip():
            left.append("")
            continue
        lead = len(line) - len(line.lstrip(" "))
        if lead >= split - 6:  # right column only
            right.append(line.strip())
            continue
        cut = None
        for m in _GAP.finditer(line):
            if abs(m.end(1) - split) <= 12:
                cut = m.end(1)
                break
        if cut is not None:
            left.append(line[:cut].strip())
            right.append(line[cut:].strip())
        elif len(line.rstrip()) <= split + 2:  # left column only
            left.append(line.strip())
        else:  # a line across both columns (a heading, a figure): ends the run
            flush()
            out.append(line.strip())
    flush()
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out))


# ---- store --------------------------------------------------------------------


class _Attempt:
    """What went wrong while looking for a paper's text."""

    def __init__(self) -> None:
        self.reasons: list[str] = []
        self.transient = False  # a failure that may not repeat: no marker
        self.url: str | None = None  # where the PDF in hand came from


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


class FullTextStore:
    def __init__(
        self,
        config: FullTextConfig,
        *,
        index: Any | None = None,
        openalex: Any | None = None,
        http: HttpClient | None = None,
        fetch: Fetch | None = None,
        lister: Lister | None = None,
        convert: Convert | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.config = config
        self.index = index
        self.openalex = openalex
        self.http = http
        self._fetch: Fetch = fetch or self._http_fetch
        self._lister: Lister = lister or self._http_lister
        self._convert: Convert = convert or pdf_to_text
        self._clock = clock
        self._sleep = sleep
        self.max_pdf_bytes = MAX_PDF_BYTES
        self._key_locks: dict[str, asyncio.Lock] = {}
        self._host_locks: dict[str, asyncio.Lock] = {}
        self._last: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._robots_locks: dict[str, asyncio.Lock] = {}
        self._labels: dict[str, Source] = {}
        self._disk_used: int | None = None
        self._disk_warned = False
        self._transient: set[str] = set()
        _sweep_tmp(config.pdf_dir)

    # -- default network functions (the shared HttpClient: timeouts, circuit breaker)

    async def _http_fetch(self, url: str) -> tuple[int, bytes]:
        if self.http is None:
            raise RuntimeError("no HTTP client")
        return await self.http.get_bytes(url, self.max_pdf_bytes)

    async def _http_lister(self, prefix: str) -> list[str]:
        if self.http is None:
            raise RuntimeError("no HTTP client")
        data = await self.http.get_json(
            MIRROR_LIST,
            params={"prefix": prefix, "maxResults": 50},
            ttl=86400,
        )
        return [i["name"] for i in data.get("items") or []]

    # -- public ------------------------------------------------------------------

    def _paths(self, key: str) -> tuple[Path, Path, Path]:
        h = hashlib.sha1(key.encode()).hexdigest()
        d = self.config.dir
        return d / f"{h}.txt.gz", d / f"{h}.none.json", self.config.pdf_dir / f"{h}.pdf"

    def source(self, paper: Paper) -> Source:
        """Where the last `text(paper)` came from (for traces)."""
        key = paper.key
        if not key:
            return "none"
        if key in self._labels:
            return self._labels[key]
        return "cache" if self._paths(key)[0].is_file() else "none"

    def _remember(self, key: str, label: Source) -> None:
        self._labels[key] = label

    def cached(self, paper: Paper) -> bool:
        """Is there cached text, or a fresh "none" marker, for this paper? (the warm-up
        job skips such papers)"""
        key = paper.key
        if not key:
            return True
        cache, marker, _ = self._paths(key)
        return cache.is_file() or _fresh_marker(marker) is not None

    def link(self, paper: Paper) -> str | None:
        """The verified URL the cached text of `paper` was extracted from, else None
        (no cached text, or it came from a local PDF)."""
        key = paper.key
        if not key:
            return None
        try:
            rec = json.loads(self._src_path(key).read_text())
        except (OSError, ValueError):
            return None
        url = rec.get("url") if isinstance(rec, dict) else None
        return url if isinstance(url, str) and url else None

    def _src_path(self, key: str) -> Path:
        return self.config.dir / f"{hashlib.sha1(key.encode()).hexdigest()}.src.json"

    async def text(self, paper: Paper, *, bulk: bool = False) -> str | None:
        """The paper's full text, or None. Never raises (except cancellation).

        `bulk` (the warm-up job): only the arXiv bulk mirror may be asked for a PDF,
        neither arxiv.org nor an open-access host."""
        key = paper.key
        if not key:
            return None
        lock = self._key_locks.setdefault(key, asyncio.Lock())
        async with lock:
            try:
                return await self._text(paper, key, bulk)
            except Exception as e:  # noqa: BLE001 - a full-text failure is "no text"
                log.warning("full text failed for %s: %r", key, e)
                self._remember(key, "none")
                return None

    async def _text(self, paper: Paper, key: str, bulk: bool) -> str | None:
        cache, marker, kept = self._paths(key)
        self._transient.discard(key)
        cached = await asyncio.to_thread(_read_gz, cache)
        if cached is not None:
            mended = delayout(cached)
            if mended != cached:  # cached in layout mode: kept in reading order now
                await asyncio.to_thread(_write_gz, cache, mended)
            self._remember(key, "cache")
            return mended
        att = _Attempt()
        # 1. PDFs already on disk (also found after a marker: a bulk job may have
        # added one since)
        marked = await asyncio.to_thread(_fresh_marker, marker)  # dict or None
        local = await self._local_pdf(paper, kept)
        sig = await asyncio.to_thread(_pdf_sig, local) if local is not None else None
        if marked is not None and (local is None or marked.get("pdf") == sig):
            # nothing new since the last failure (an unchanged local PDF is not
            # converted again: that may cost a 30 s pdftotext run per call)
            self._remember(key, "none")
            return None
        if local is not None:
            text = await self._verified(paper, await self._to_text(local, att), att)
            if text is not None:
                return await self._done(paper, key, text[0], "local", None, text[1])
            if marked is not None:  # a changed local PDF that fails again
                await asyncio.to_thread(
                    _write_marker, marker, "; ".join(att.reasons), sig
                )
                self._remember(key, "none")
                return None
        # 2. arXiv, 3. open access: the PDF is read, checked against the title and
        # deleted again (unless `keep_pdfs`)
        steps: list[tuple[Source, Callable[[], Awaitable[Path | None]]]] = []
        link, twin = await self._index_sources(paper)
        if self.config.fetch_arxiv and (paper.arxiv_id or twin):
            # the paper's arXiv copy, or the arXiv version the index holds of it under
            # the same title (a conference paper with a preprint)
            on_arxiv = (
                paper if paper.arxiv_id else paper.model_copy(update={"arxiv_id": twin})
            )
            steps.append(("arxiv", lambda: self._arxiv_pdf(on_arxiv, key, att, bulk)))
        if not bulk and self.config.fetch_open_access and link:
            # the free PDF link the index knows (USENIX, ACL Anthology, ...)
            steps.append(("index_link", lambda: self._download(link, key, att)))
        if (
            not bulk
            and self.config.fetch_open_access
            and paper.openalex_id
            and self.openalex
        ):
            steps.append(("open_access", lambda: self._oa_pdf(paper, key, att)))
        for label, get_pdf in steps:
            att.url = None
            pdf = await get_pdf()
            if pdf is None:
                continue
            accepted = None
            try:
                accepted = await self._verified(
                    paper, await self._to_text(pdf, att), att
                )
            finally:
                # synchronous on purpose: it must also run when the task is cancelled
                self._finish_download(pdf, key, keep=accepted is not None)
            if accepted is not None:
                return await self._done(
                    paper, key, accepted[0], label, att.url, accepted[1]
                )
        if not att.reasons:
            att.reasons.append("no source")
        if att.transient:
            self._transient.add(key)
        else:
            await asyncio.to_thread(_write_marker, marker, "; ".join(att.reasons), sig)
        self._remember(key, "none")
        return None

    async def _verified(
        self, paper: Paper, text: str | None, att: _Attempt
    ) -> tuple[str, float] | None:
        """(text, title overlap) when `text` is the paper's own, else None."""
        if text is None:
            return None
        overlap = title_overlap(paper.title, text)
        if overlap < MIN_TITLE_OVERLAP:
            log.warning(
                "PDF text does not match the title of %s (overlap %.2f)",
                paper.key,
                overlap,
            )
            att.reasons.append(TITLE_MISMATCH)
            return None
        return text, overlap

    def _finish_download(self, pdf: Path, key: str, *, keep: bool) -> None:
        """Delete the temporary download; with `keep_pdfs` and a verified text, move it
        to `<pdf_dir>/<sha1>.pdf` instead (never read back as a local PDF)."""
        try:
            if keep and self.config.keep_pdfs:
                os.replace(pdf, self._paths(key)[2])
                return
            size = pdf.stat().st_size
            pdf.unlink()
            if self._disk_used is not None:
                self._disk_used = max(0, self._disk_used - size)
        except OSError:
            pass

    def was_transient(self, paper: Paper) -> bool:
        """Did the last `text(paper)` fail for a reason that may not repeat (mirror
        unreachable, network error, disk cap)? Nothing is marked then."""
        return paper.key in self._transient

    def src_keys(self) -> set[str]:
        """Hashes (sha1 of the paper key) that have a `.src.json` record."""
        try:
            return {
                p.name.removesuffix(".src.json")
                for p in self.config.dir.glob("*.src.json")
            }
        except OSError:
            return set()

    async def _done(
        self,
        paper: Paper,
        key: str,
        text: str,
        label: Source,
        url: str | None,
        overlap: float,
    ) -> str:
        cache, marker, _ = self._paths(key)
        rec = {
            "url": url,
            "source": label,
            "verified_at": time.time(),
            "title_overlap": round(overlap, 3),
        }
        await asyncio.to_thread(_write_src, self._src_path(key), rec)
        await asyncio.to_thread(_write_gz, cache, text)
        with contextlib.suppress(OSError):
            marker.unlink()
        self._remember(key, label)
        return text

    async def _index_sources(self, paper: Paper) -> tuple[str | None, str | None]:
        """(free PDF link, arXiv id of the same paper) from the index, if it has them."""
        if self.index is None or paper.index_id is None:
            return None, None
        free = getattr(self.index, "free_pdf", None)
        if free is None:
            return None, None
        try:
            return await asyncio.to_thread(free, f"p:{paper.index_id}")
        except Exception as e:  # noqa: BLE001 - a missing source is not a failure
            log.info("index free_pdf failed: %r", e)
            return None, None

    async def _local_pdf(self, paper: Paper, kept: Path) -> Path | None:
        if self.index is not None:
            node = (
                f"p:{paper.index_id}"
                if paper.index_id is not None
                else (f"x:{paper.openalex_id}" if paper.openalex_id else None)
            )
            if node:
                try:
                    path = await asyncio.to_thread(self.index.pdf_path, node)
                except Exception as e:  # noqa: BLE001
                    log.info("index pdf_path failed: %r", e)
                    path = None
                if path is not None:
                    return path
        return None  # only papers.pdf_path makes a PDF local

    async def _to_text(self, pdf: Path, att: _Attempt) -> str | None:
        try:
            text = await self._convert(pdf)
        except Exception as e:  # noqa: BLE001
            log.info("PDF conversion failed for %s: %r", pdf.name, e)
            text = None
        if text is None:
            att.reasons.append("PDF could not be converted")
            return None
        if len(text.strip()) < MIN_TEXT_CHARS:
            att.reasons.append("PDF has too little text")
            return None
        return text

    async def _from_pdf(self, pdf: Path | None, att: _Attempt) -> str | None:
        return None if pdf is None else await self._to_text(pdf, att)

    # -- sources -----------------------------------------------------------------

    async def _arxiv_pdf(
        self, paper: Paper, key: str, att: _Attempt, bulk: bool = False
    ) -> Path | None:
        bare = valid_arxiv_id(paper.arxiv_id)
        if bare is None:
            att.reasons.append("invalid arXiv id")
            return None
        try:
            mirror = await arxiv_mirror_url(bare, self._lister)
        except MirrorUnavailable:
            # not "the mirror does not have it": no marker, and no arxiv.org instead
            att.reasons.append("arXiv mirror unreachable")
            att.transient = True
            return None
        if mirror:
            path = await self._download(mirror, key, att)
            if path is not None:
                return path
        if bulk:
            att.reasons.append("not on the arXiv mirror")
            return None
        return await self._download(f"https://arxiv.org/pdf/{bare}", key, att)

    async def _oa_pdf(self, paper: Paper, key: str, att: _Attempt) -> Path | None:
        try:
            url = await self.openalex.pdf_url(paper)
        except Exception as e:  # noqa: BLE001
            log.info("OpenAlex lookup failed: %r", e)
            att.transient = True
            return None
        if not url or urlparse(url).scheme not in ("http", "https"):
            att.reasons.append("no open-access PDF")
            return None
        return await self._download(url, key, att)

    # -- downloads ---------------------------------------------------------------

    def _interval(self, host: str) -> float:
        if host in ARXIV_HOSTS:
            return ARXIV_INTERVAL
        return 0.0 if host == MIRROR_HOST else HOST_INTERVAL

    async def _spaced(self, url: str) -> tuple[int, bytes, str | None]:
        """One request, at least the host's interval after its previous one.
        Returns (status, body, redirect location)."""
        host = _host(url)
        lock = self._host_locks.setdefault(host, asyncio.Lock())
        async with lock:
            wait = self._last.get(host, float("-inf")) + self._interval(host)
            wait -= self._clock()
            if wait > 0:
                await self._sleep(wait)
            try:
                res = await self._fetch(url)
            finally:
                self._last[host] = self._clock()
        return res[0], res[1], (res[2] if len(res) > 2 else None)

    async def _robots_ok(self, url: str) -> bool:
        parts = urlparse(url)
        host = parts.netloc.lower()
        lock = self._robots_locks.setdefault(host, asyncio.Lock())
        async with lock:
            rp = self._robots.get(host)
            if rp is None:
                try:
                    status, body, _ = await self._spaced(
                        f"{parts.scheme}://{host}/robots.txt"
                    )
                except Exception as e:  # noqa: BLE001
                    log.info("robots.txt of %s unreachable: %r", host, e)
                    return False
                rp = urllib.robotparser.RobotFileParser()
                if status == 200 and len(body) <= MAX_ROBOTS_BYTES:
                    rp.parse(body.decode("utf-8", "replace").splitlines())
                elif status in (404, 410) or (
                    400 <= status < 500 and status not in (401, 403, 429)
                ):
                    rp.parse([])  # no robots.txt: everything allowed
                else:  # 401/403 (access restricted), too large, 5xx, redirect
                    return False
                self._robots[host] = rp
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        return rp.can_fetch(ROBOTS_AGENT, path or "/")

    async def _used(self) -> int:
        if self._disk_used is None:
            self._disk_used = await asyncio.to_thread(_dir_size, self.config.pdf_dir)
        return self._disk_used

    def _warn_disk(self) -> None:
        if not self._disk_warned:
            self._disk_warned = True
            log.warning(
                "full-text PDF directory %s is at its %.1f GB cap: no more downloads",
                self.config.pdf_dir,
                self.config.max_disk_gb,
            )

    async def _download(self, url: str, key: str, att: _Attempt) -> Path | None:
        """Download `url` (following at most 3 validated redirects) to
        `<pdf_dir>/<sha1 key>.pdf`; None when refused or failed."""
        original = url
        cap = int(self.config.max_disk_gb * 1e9)
        if await self._used() >= cap:
            self._warn_disk()
            att.reasons.append("disk cap reached")
            att.transient = True
            return None
        status, body = 0, b""
        for hop in range(MAX_REDIRECTS + 1):
            refusal = _unsafe_url(url)
            if refusal:
                att.reasons.append(
                    f"redirect refused: {refusal}" if hop else f"url refused: {refusal}"
                )
                return None
            if _host(url) != MIRROR_HOST and not await self._robots_ok(url):
                att.reasons.append(
                    f"robots.txt of {_host(url)} disallows or is unreachable"
                )
                return None
            try:
                status, body, loc = await self._spaced(url)
            except Exception as e:  # noqa: BLE001
                log.info("download of %s failed: %r", url, e)
                att.reasons.append(f"download failed from {_host(url)}")
                att.transient = True
                return None
            if status in (301, 302, 303, 307, 308) and loc:
                if hop == MAX_REDIRECTS:
                    att.reasons.append("redirect refused: more than 3 hops")
                    return None
                url = urljoin(url, loc)
                continue
            break
        if status != 200:
            att.reasons.append(f"HTTP {status} from {_host(url)}")
            att.transient = att.transient or status >= 500
            return None
        if not body or len(body) > self.max_pdf_bytes or not body.startswith(b"%PDF"):
            att.reasons.append(f"response from {_host(url)} is not a usable PDF")
            return None
        if await self._used() + len(body) > cap:
            self._warn_disk()
            att.reasons.append("disk cap reached")
            att.transient = True
            return None
        used = await self._used()
        path = (
            self.config.pdf_dir
            / "tmp"
            / f"{hashlib.sha1(key.encode()).hexdigest()}.{os.getpid()}.part"
        )
        att.url = original
        self._disk_used = used + len(body)
        await asyncio.to_thread(_write_bytes, path, body)
        return path


def _unsafe_url(url: str) -> str | None:
    """Why `url` must not be requested (scheme, local or private address), else None."""
    parts = urlparse(url)
    if parts.scheme not in ("http", "https"):
        return f"scheme {parts.scheme or '(none)'!r} not allowed"
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        return "no host"
    if host == "localhost" or host.endswith(".localhost"):
        return "localhost"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return None  # a name (not resolved here)
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    ):
        return "private or reserved address"
    return None


# ---- file helpers -------------------------------------------------------------


def _read_gz(path: Path) -> str | None:
    try:
        return gzip.decompress(path.read_bytes()).decode("utf-8")
    except (OSError, EOFError, UnicodeDecodeError):
        return None


def _atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _write_gz(path: Path, text: str) -> None:
    _atomic(path, gzip.compress(text.encode("utf-8")))


def _sweep_tmp(pdf_dir: Path) -> None:
    """Remove leftovers of interrupted downloads: `*.part` files and files under
    `<pdf_dir>/tmp`, when older than an hour (a younger one may be another process's
    download in progress)."""
    try:
        if not pdf_dir.is_dir():
            return
        cutoff = time.time() - 3600
        for f in list(pdf_dir.rglob("*.part")) + list((pdf_dir / "tmp").glob("*")):
            with contextlib.suppress(OSError):
                if f.is_file() and f.stat().st_mtime < cutoff:
                    f.unlink()
    except OSError:
        pass


def _write_src(path: Path, rec: dict[str, Any]) -> None:
    _atomic(path, json.dumps(rec).encode())


def _write_bytes(path: Path, data: bytes) -> None:
    _atomic(path, data)


def _write_marker(path: Path, reason: str, pdf: list[int] | None = None) -> None:
    data: dict[str, Any] = {"reason": reason, "time": time.time()}
    if pdf is not None:
        data["pdf"] = pdf
    _atomic(path, json.dumps(data).encode())


def _fresh_marker(path: Path) -> dict[str, Any] | None:
    """The marker's content when it exists and is under 7 days old, else None."""
    try:
        data = json.loads(path.read_text())
        t = float(data["time"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not isinstance(data, dict) or time.time() - t >= NONE_MARKER_DAYS * 86400:
        return None
    return data


def _pdf_sig(path: Path) -> list[int] | None:
    """[size, mtime in ns] of a local PDF, for the none marker."""
    try:
        st = path.stat()
    except OSError:
        return None
    return [st.st_size, st.st_mtime_ns]


def _dir_size(path: Path) -> int:
    total = 0
    if path.is_dir():
        for f in path.rglob("*"):
            with contextlib.suppress(OSError):
                if f.is_file():
                    total += f.stat().st_size
    return total


# ---- passages and quotes ------------------------------------------------------

_REFS = re.compile(
    r"^[ \t]*(?:\d+\.?[ \t]+)?(?:references|bibliography)[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)
_WORD = re.compile(r"\w+")
_SENT_END = re.compile(r"[.!?][\"')\]]?\s")
NUMBER_BONUS = 3.0


def _stems(text: str, stop: frozenset[str]) -> set[str]:
    return {w[:6] for w in _WORD.findall(text.lower()) if len(w) > 2 and w not in stop}


def _cut_end(text: str, s: int, e: int) -> int:
    """End of the window [s, e): at a paragraph, else a sentence end, in its last part."""
    lo = s + WINDOW * 2 // 3
    para = text.rfind("\n\n", lo, e)
    if para != -1:
        return para
    end = None
    for m in _SENT_END.finditer(text, lo, e):
        end = m.start() + 1
    return end if end is not None else e


def _cut_start(text: str, s: int) -> int:
    """Start of a window nominally at `s`: just after a nearby paragraph/sentence end."""
    hi = min(s + OVERLAP, len(text))
    para = text.find("\n\n", s, hi)
    if para != -1:
        return para + 2
    m = _SENT_END.search(text, s, hi)
    return m.end() if m else s


def passages(
    text: str, query: str, k: int = 3, numbers: Sequence[str] = ()
) -> list[str]:
    """The `k` windows (900 characters, 150 overlap) of `text` that best match `query`.

    Score: distinct content words shared with the query, plus a bonus when the window
    contains one of `numbers`. The references section is left out. Document order.
    Never raises; windows without any match are not returned.
    """
    try:
        return _passages(text, query, k, numbers)
    except Exception as e:  # noqa: BLE001 - odd input must not break a caller
        log.info("passages failed: %r", e)
        return []


def _passages(text: str, query: str, k: int, numbers: Sequence[str]) -> list[str]:
    if not text or k <= 0:
        return []
    from citescout.pipeline.things import _STOP

    m = next((m for m in _REFS.finditer(text) if m.start() >= len(text) * 0.2), None)
    if m is not None:
        text = text[: m.start()]
    want = _stems(query, _STOP)
    nums = [n for n in numbers if n]
    if not text.strip() or not (want or nums):
        return []
    scored: list[tuple[float, int, str]] = []
    step = WINDOW - OVERLAP
    s = 0
    while s < len(text):
        e = min(s + WINDOW, len(text))
        if e < len(text):
            e = _cut_end(text, s, e)
        b = _cut_start(text, s) if s else 0
        window = text[b:e].strip()
        if window:
            score = float(len(want & _stems(window, frozenset())))
            if any(n in window for n in nums):
                score += NUMBER_BONUS
            if score > 0:
                scored.append((score, len(scored), window))
        if s + WINDOW >= len(text):
            break
        s += step
    best = sorted(scored, key=lambda t: (-t[0], t[1]))[:k]
    return [w for _, _, w in sorted(best, key=lambda t: t[1])]


def _fold_words(text: str, stop: frozenset[str]) -> set[str]:
    folded = "".join(
        c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)
    )
    return _stems(folded, stop)


def title_overlap(title: str, text: str) -> float:
    """Share of the title's distinct content words (stop words and words under 3
    characters left out; LaTeX markup dropped) found in the first 4,000 characters of
    `text`, case-insensitive, accents folded. A title with fewer than 3 content words
    counts as fully matching (1.0): too little to check."""
    from citescout.pipeline.things import _STOP

    plain = re.sub(r"\$[^$]*\$", " ", title)
    plain = re.sub(r"\\[A-Za-z]+\*?", " ", plain)
    want = _fold_words(plain, _STOP)
    if len(want) < 3:
        return 1.0
    have = _fold_words(text[:TITLE_HEAD_CHARS], frozenset())
    return len(want & have) / len(want)


def _collapse(s: str) -> str:
    return " ".join(s.split())


def quote_in(text: str, quote: str) -> bool:
    """Is `quote` (at least 20 characters) in `text`, whitespace collapsed, case-sensitive."""
    q = _collapse(quote)
    return len(q) >= 20 and q in _collapse(text)
