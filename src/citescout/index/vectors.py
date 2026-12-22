"""Paper embeddings (sharded float16 files) and an in-memory FAISS inner-product index.

Layout of the vectors directory: per shard ``vec_NNNNN.npy`` (float16 rows),
``meta_NNNNN.npy`` (int64 hash of the embedded text per row) and ``ids_NNNNN.npy``
(paper ids, written last), plus ``manifest.json`` with the embedding model and
dimension. A paper whose text changed (e.g. an abstract arrived) is embedded again
into a new shard; loading keeps the last vector per id.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sqlite3
import threading
from collections import deque
from collections.abc import Sequence
from pathlib import Path

import faiss
import numpy as np

from citescout.index.db import searchable_sql
from citescout.llm import Embedder
from citescout.text import model_key, paper_text

_SHARD_ROWS = 50_000
# One faiss call at a time in the process: each call already uses every core
# (OpenMP), and concurrent calls from several Python threads overrun the bundled
# OpenBLAS's thread buffers and crash the process (SIGSEGV in sgemm, seen with 8
# spots searching at once). Searches that arrive while a call runs are not queued one
# by one: `_Batcher` sends them together as one batched call.
_SEARCH_LOCK = threading.Lock()


class _Req:
    __slots__ = ("bitmap", "done", "err", "k", "key", "lead", "out", "q")

    def __init__(self, q: np.ndarray, k: int, key: bytes, bitmap: np.ndarray | None):
        self.q, self.k, self.key, self.bitmap = q, k, key, bitmap
        self.done = threading.Event()
        self.lead = False
        self.out: tuple[np.ndarray, np.ndarray] | None = None
        self.err: BaseException | None = None


class _Batcher:
    """Runs the searches of concurrent callers as batched faiss calls.

    The first caller becomes the leader: it takes everything waiting (its own request
    included), runs one faiss call per filter (queries with the same row filter share
    a call), then hands the lead to a waiting caller, so no caller serves the others
    for longer than one round. Results are exactly those of single searches."""

    def __init__(self, index: faiss.IndexFlatIP) -> None:
        self._index = index
        self._lock = threading.Lock()
        self._pending: list[_Req] = []
        self._busy = False
        self.calls = 0  # faiss calls made
        self.served = 0  # requests answered

    def search(
        self, q: np.ndarray, k: int, key: bytes = b"", bitmap: np.ndarray | None = None
    ) -> tuple[np.ndarray, np.ndarray]:
        req = _Req(q, k, key, bitmap)
        with self._lock:
            self._pending.append(req)
            lead = not self._busy
            if lead:
                self._busy = True
        while True:
            if lead:
                with self._lock:
                    batch, self._pending = self._pending, []
                self._run(batch)
                with self._lock:
                    if self._pending:  # hand the lead over
                        self._pending[0].lead = True
                        self._pending[0].done.set()
                    else:
                        self._busy = False
                break
            req.done.wait()
            if req.lead and req.out is None and req.err is None:
                req.lead = False
                req.done.clear()
                lead = True
                continue
            break
        if req.err is not None:
            raise req.err
        assert req.out is not None
        return req.out

    def _run(self, batch: list[_Req]) -> None:
        groups: dict[bytes, list[_Req]] = {}
        for r in batch:
            groups.setdefault(r.key, []).append(r)
        for reqs in groups.values():
            try:
                qs = np.ascontiguousarray(
                    np.vstack([r.q for r in reqs]), dtype=np.float32
                )
                k = max(r.k for r in reqs)
                with _SEARCH_LOCK:
                    if reqs[0].bitmap is None:
                        scores, rows = self._index.search(qs, k)
                    else:
                        # the selector points into the bitmap: both stay referenced
                        selector = faiss.IDSelectorBitmap(reqs[0].bitmap)
                        params = faiss.SearchParameters(sel=selector)
                        scores, rows = self._index.search(qs, k, params=params)
                self.calls += 1
                for n, r in enumerate(reqs):
                    r.out = (scores[n, : r.k], rows[n, : r.k])
            except BaseException as e:  # noqa: BLE001 - every waiting caller must wake
                for r in reqs:
                    r.err = e
            finally:
                self.served += len(reqs)
                for r in reqs:
                    r.done.set()


def _normalize(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m, dtype=np.float32)
    norms = np.linalg.norm(m, axis=-1, keepdims=True)
    return m / np.where(norms == 0, 1.0, norms)


def _save(path: Path, arr: np.ndarray) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        np.save(f, arr)
    os.replace(tmp, path)


def text_hash(text: str) -> int:
    """Stable signed 64-bit hash of an embedded text."""
    return int.from_bytes(
        hashlib.blake2b(text.encode(), digest_size=8).digest(), "little", signed=True
    )


def _meta_path(ids_path: Path) -> Path:
    return ids_path.with_name(ids_path.name.replace("ids_", "meta_", 1))


def _read_manifest(out_dir: Path) -> dict:
    path = out_dir / "manifest.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text())


def _write_manifest(out_dir: Path, manifest: dict) -> None:
    tmp = out_dir / "manifest.json.tmp"
    tmp.write_text(json.dumps(manifest, indent=1))
    os.replace(tmp, out_dir / "manifest.json")


def _shards(out_dir: Path) -> list[tuple[Path, Path]]:
    """(ids file, vec file) pairs that are both present, in shard order."""
    pairs = []
    for ids in sorted(out_dir.glob("ids_*.npy")):
        vec = ids.with_name(ids.name.replace("ids_", "vec_", 1))
        if vec.exists():
            pairs.append((ids, vec))
    return pairs


async def embed_papers(
    db: sqlite3.Connection,
    embedder: Embedder,
    out_dir: Path,
    batch: int = 64,
    limit: int = 0,
    tiers: list[str] | None = None,
    areas: list[str] | None = None,
    shard_size: int = _SHARD_ROWS,
    concurrency: int = 4,
    model: str | None = None,
    extra_tiers: Sequence[str] = (),
) -> int:
    """Embed searchable, non-editorial papers (the FTS scope) into shard files.

    `extra_tiers` are all configured workshop/preprint tiers (CCF rows first, then
    workshop, then preprint).

    Async because the embedder is. Resumable: ids already in `ids_*.npy` are skipped,
    new shards continue the numbering. Each shard is flushed as it fills (vec file
    first, ids file last, both via atomic rename), so an interruption loses at most
    one partial shard. `tiers`/`areas` restrict the set; papers are processed by
    ccf_tier, then year DESC. Up to `concurrency` embed calls run at once;
    results are stored in selection order. `limit` > 0 caps papers embedded this run. Returns the count.

    A paper is embedded again when its text hash differs from the stored one (its
    abstract arrived or changed). Rows of legacy shards without a meta file have no
    stored hash and are kept as they are. `model` is recorded in manifest.json;
    appending with a different model or dimension raises ValueError.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = _read_manifest(out_dir)
    if (
        model
        and manifest.get("model")
        and model_key(manifest["model"]) != model_key(model)
    ):
        raise ValueError(
            f"vectors in {out_dir} were embedded with {manifest['model']!r}, not "
            f"{model!r}; use another vectors directory"
        )
    pairs = _shards(out_dir)
    stored: dict[int, int | None] = {}  # id -> text hash of its latest vector
    for ids_path, _ in pairs:
        ids_arr = np.load(ids_path)
        meta = _meta_path(ids_path)
        hashes = np.load(meta) if meta.exists() else None
        if hashes is not None and len(hashes) != len(ids_arr):
            raise ValueError(
                f"{meta.name}: {len(hashes)} hashes for {len(ids_arr)} ids"
            )
        for i, pid in enumerate(ids_arr.tolist()):
            stored[pid] = int(hashes[i]) if hashes is not None else None
    dim: int | None = manifest.get("dim")
    if dim is None and pairs:
        dim = int(np.load(pairs[0][1], mmap_mode="r").shape[1])
    next_shard = len(pairs)
    if pairs:
        next_shard = int(pairs[-1][0].stem.split("_")[1]) + 1

    scope, scope_args = searchable_sql(extra_tiers=extra_tiers)
    sql = [
        f"SELECT id FROM papers WHERE {scope}",
        "AND COALESCE(non_paper, 0) = 0",
    ]
    args: list = list(scope_args)
    if tiers:
        sql.append(f"AND ccf_tier IN ({','.join('?' * len(tiers))})")
        args += tiers
    if areas:
        sql.append(f"AND area IN ({','.join('?' * len(areas))})")
        args += areas
    sql.append(
        "ORDER BY ccf_tier IS NULL, ccf_tier,"
        " CASE tier WHEN 'workshop' THEN 1 WHEN 'preprint' THEN 2 ELSE 0 END,"
        " year DESC, id"
    )
    # Fetch the ordered id list up front (fully consumed, so no read snapshot stays
    # open during the long embedding run), then page through titles by id chunk.
    order = [r[0] for r in db.execute(" ".join(sql), args)]
    changed: set[int] = set()
    known = [i for i in order if stored.get(i) is not None]
    for lo in range(0, len(known), 900):
        chunk = known[lo : lo + 900]
        q = f"SELECT id, title, abstract FROM papers WHERE id IN ({','.join('?' * len(chunk))})"
        for pid, title, abstract in db.execute(q, chunk).fetchall():
            if text_hash(paper_text(title, abstract)) != stored[pid]:
                changed.add(pid)
    todo = [i for i in order if i not in stored or i in changed]
    pos = 0

    buf_ids: list[int] = []
    buf_hashes: list[int] = []
    buf_vecs: list[np.ndarray] = []
    count = 0

    def flush(n: int | None = None) -> None:
        """Write the first n buffered rows (all by default) as one shard."""
        nonlocal next_shard, dim
        if not buf_ids:
            return
        n = len(buf_ids) if n is None else n
        mat = np.concatenate(buf_vecs)
        if dim is not None and mat.shape[1] != dim:
            raise ValueError(
                f"embedder returned {mat.shape[1]}-dimensional vectors; "
                f"{out_dir} holds {dim}-dimensional ones"
            )
        if manifest.get("dim") != mat.shape[1] or (model and not manifest.get("model")):
            manifest.update(model=model or manifest.get("model"), dim=int(mat.shape[1]))
            _write_manifest(out_dir, manifest)
        dim = int(mat.shape[1])
        tag = f"{next_shard:05d}"
        _save(out_dir / f"vec_{tag}.npy", mat[:n].astype(np.float16))
        _save(out_dir / f"meta_{tag}.npy", np.asarray(buf_hashes[:n], dtype=np.int64))
        _save(out_dir / f"ids_{tag}.npy", np.asarray(buf_ids[:n], dtype=np.int64))
        next_shard += 1
        del buf_ids[:n]
        del buf_hashes[:n]
        buf_vecs[:] = [mat[n:]] if n < len(mat) else []

    def next_batch() -> list:
        nonlocal scheduled, pos
        want = batch if not limit else min(batch, limit - scheduled)
        ids = todo[pos : pos + max(want, 0)]
        pos += len(ids)
        if not ids:
            return []
        q = f"SELECT id, title, abstract FROM papers WHERE id IN ({','.join('?' * len(ids))})"
        by_id = {r[0]: r for r in db.execute(q, ids).fetchall()}
        rows = [by_id[i] for i in ids if i in by_id]
        scheduled += len(rows)
        return rows

    def start(rows: list) -> tuple[list, list[str], asyncio.Task]:
        texts = [paper_text(r[1], r[2]) for r in rows]
        return rows, texts, asyncio.ensure_future(embedder.embed(texts))

    scheduled = 0
    pending: deque[tuple[list, list[str], asyncio.Task]] = deque()
    exhausted = False
    try:
        while True:
            while not exhausted and len(pending) < max(1, concurrency):
                rows = next_batch()
                if not rows:
                    exhausted = True
                    break
                pending.append(start(rows))
            if not pending:
                break
            # Results are consumed oldest-first, so shards keep selection order.
            rows, texts, task = pending.popleft()
            vecs = await task
            if len(vecs) != len(rows):
                raise RuntimeError(
                    f"embedder returned {len(vecs)} vectors for {len(rows)} texts"
                )
            buf_vecs.append(_normalize(np.asarray(vecs, dtype=np.float32)))
            buf_ids.extend(int(r[0]) for r in rows)
            buf_hashes.extend(text_hash(t) for t in texts)
            count += len(rows)
            while len(buf_ids) >= shard_size:
                flush(shard_size)
    finally:
        for _, _, t in pending:
            t.cancel()
    flush()
    return count


class VectorIndex:
    """Exact inner-product search (cosine, vectors are normalized) over all shards."""

    def __init__(
        self, index: faiss.IndexFlatIP, ids: np.ndarray, model: str | None = None
    ) -> None:
        self._index = index
        self._ids = ids
        self.dim: int = index.d
        self._batcher = _Batcher(index)
        self.model = model  # embedding model from manifest.json (None for legacy dirs)

    def __len__(self) -> int:
        return len(self._ids)

    @property
    def ids(self) -> np.ndarray:
        """Paper id of each row (unique)."""
        return self._ids

    @classmethod
    def load(cls, out_dir: Path) -> VectorIndex:
        """Load every shard; the last vector of an id wins (it was embedded later).

        ValueError when a shard's ids and vectors differ in length, shards differ in
        dimension, or the dimension disagrees with manifest.json.
        """
        out_dir = Path(out_dir)
        pairs = _shards(out_dir)
        if not pairs:
            raise FileNotFoundError(f"no embedding shards in {out_dir}")
        manifest = _read_manifest(out_dir)
        parts: list[tuple[np.ndarray, np.ndarray]] = []
        dim: int | None = manifest.get("dim")
        for ids_path, vec_path in pairs:
            ids = np.load(ids_path)
            vecs = np.load(vec_path, mmap_mode="r")
            if ids.ndim != 1 or vecs.ndim != 2 or len(ids) != len(vecs):
                raise ValueError(
                    f"shard {ids_path.name}/{vec_path.name}: {len(ids)} ids but "
                    f"{len(vecs)} vectors"
                )
            if dim is not None and vecs.shape[1] != dim:
                raise ValueError(
                    f"shard {vec_path.name} has dimension {vecs.shape[1]}, expected {dim}"
                )
            dim = int(vecs.shape[1])
            parts.append((ids, vecs))
        assert dim is not None
        all_ids = np.concatenate([p[0] for p in parts]).astype(np.int64)
        keep = None
        if len(np.unique(all_ids)) < len(all_ids):
            _, first_rev = np.unique(all_ids[::-1], return_index=True)
            keep = np.sort(len(all_ids) - 1 - first_rev)
        index = faiss.IndexFlatIP(dim)
        start = 0
        for _, vecs in parts:
            end = start + len(vecs)
            mat = np.asarray(vecs, dtype=np.float32)
            if keep is not None:
                sel = keep[(keep >= start) & (keep < end)] - start
                mat = mat[sel]
            if len(mat):
                index.add(np.ascontiguousarray(mat))
            start = end
        ids = all_ids if keep is None else all_ids[keep]
        return cls(index, ids, manifest.get("model"))

    def row_mask(self, allowed: set[int] | np.ndarray) -> np.ndarray:
        """Boolean mask over rows whose paper id is in `allowed` (cacheable)."""
        if isinstance(allowed, np.ndarray):
            arr = allowed.astype(np.int64, copy=False)
        else:
            arr = np.fromiter(allowed, dtype=np.int64, count=len(allowed))
        return np.isin(self._ids, arr)

    def search(
        self,
        query_vec: list[float],
        k: int,
        allowed: set[int] | np.ndarray | None = None,
        row_mask: np.ndarray | None = None,
    ) -> list[tuple[int, float]]:
        """Top-k (paper id, cosine) descending; optionally restricted to `allowed` ids.

        A restricted search is a single exact FAISS search with a row bitmap selector
        (no per-row work in Python). Pass a precomputed `row_mask` (see `row_mask`)
        instead of `allowed` to skip the id lookup.
        """
        q = np.asarray(query_vec, dtype=np.float32)
        if q.ndim != 1 or q.shape[0] != self.dim:
            raise ValueError(
                f"query has {q.shape[-1]} dimensions, index has {self.dim}"
            )
        if k <= 0 or len(self) == 0:
            return []
        q = _normalize(q)[None, :]
        if row_mask is None and allowed is None:
            return self._fetch(q, k)
        if row_mask is None:
            row_mask = self.row_mask(allowed)  # type: ignore[arg-type]
        n_ok = int(np.count_nonzero(row_mask))
        if n_ok == 0:
            return []
        bitmap = np.packbits(row_mask, bitorder="little")
        key = hashlib.blake2b(bitmap.tobytes(), digest_size=12).digest()
        return self._fetch(q, min(k, n_ok), key, bitmap)

    def _fetch(
        self, q: np.ndarray, k: int, key: bytes = b"", bitmap: np.ndarray | None = None
    ) -> list[tuple[int, float]]:
        k = min(k, len(self))
        scores, rows = self._batcher.search(q, k, key, bitmap)
        return [(int(self._ids[r]), float(s)) for s, r in zip(scores, rows) if r >= 0]
