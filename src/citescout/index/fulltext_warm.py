"""Warm the full-text cache in advance (`citescout index fulltext-warm`).

For priority-field main-track CCF papers that have an arXiv copy, newest first: read the
PDF from the arXiv bulk mirror (nothing else is asked for a PDF), keep the extracted text
and the verified link, drop the PDF. The verified URL goes to `papers.pdf_url`.
Resumable: papers with cached text or a fresh "none" marker are skipped.
"""

from __future__ import annotations

import hashlib
import logging
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from citescout.fulltext import FullTextStore
from citescout.index.db import row_to_paper

log = logging.getLogger(__name__)

AREAS = ("arch", "network", "se", "db", "security")
COMMIT_EVERY = 50  # short transactions: other jobs read the same database
PROGRESS_EVERY = 300
MAX_TRANSIENT_RUN = 20  # consecutive transient failures before the job stops


@dataclass
class WarmStats:
    processed: int = 0  # papers handed to the store
    cached: int = 0  # of those, with verified text now
    missed: int = 0  # no PDF on the mirror, a wrong one, or too little text
    linked: int = 0  # `pdf_url` written
    repaired: int = 0  # `pdf_url` restored from a source record (a crash lost it)
    stopped: str | None = None  # why the job stopped early


async def warm(
    db: sqlite3.Connection,
    store: FullTextStore,
    *,
    tiers: Sequence[str] = ("A",),
    limit: int = 0,
    workers: int = 3,
    progress: Callable[[WarmStats], None] | None = None,
) -> WarmStats:
    """Run the warm-up over `db` (read-write). `limit` 0 means all."""
    import asyncio

    tier_marks = ",".join("?" * len(tiers))
    rows = db.execute(
        f"""SELECT * FROM papers
            WHERE tier='ccf' AND main_track=1 AND coalesce(non_paper,0)=0
              AND area IN ({",".join("?" * len(AREAS))})
              AND ccf_tier IN ({tier_marks})
              AND arxiv_id IS NOT NULL
            ORDER BY year DESC, id""",
        (*AREAS, *tiers),
    ).fetchall()
    stats = WarmStats()
    pending = 0
    # Repair: texts cached by an earlier run whose `pdf_url` write was lost.
    have = store.src_keys()
    if have:
        for row in rows:
            if row["pdf_url"] is not None:
                continue
            paper = row_to_paper(row)
            if hashlib.sha1(paper.key.encode()).hexdigest() in have and (
                url := store.link(paper)
            ):
                db.execute(
                    "UPDATE papers SET pdf_url = ? WHERE id = ? AND pdf_url IS NULL",
                    (url, paper.index_id),
                )
                stats.repaired += 1
                pending += 1
                if pending >= COMMIT_EVERY:
                    db.commit()
                    pending = 0
        db.commit()
        pending = 0
    it = iter(rows)
    transient_run = 0

    def next_paper():
        # no await in here: concurrent workers never take the same row
        if (limit and stats.processed >= limit) or stats.stopped:
            return None
        for row in it:
            paper = row_to_paper(row)
            if store.cached(paper):
                continue
            stats.processed += 1
            return paper
        return None

    def record(paper, text) -> None:
        nonlocal pending, transient_run
        if text is None and store.was_transient(paper):
            transient_run += 1
            if transient_run >= MAX_TRANSIENT_RUN and not stats.stopped:
                stats.stopped = (
                    f"mirror unreachable; stopped after {stats.processed} papers, "
                    "resume later"
                )
        else:
            transient_run = 0
        if text is None:
            stats.missed += 1
        else:
            stats.cached += 1
            url = store.link(paper)
            if url:
                db.execute(
                    "UPDATE papers SET pdf_url = ? WHERE id = ? AND pdf_url IS NULL",
                    (url, paper.index_id),
                )
                stats.linked += 1
                pending += 1
                if pending >= COMMIT_EVERY:
                    db.commit()
                    pending = 0
        done = stats.cached + stats.missed
        if progress is not None and done % PROGRESS_EVERY == 0:
            progress(stats)

    async def worker() -> None:
        while (paper := next_paper()) is not None:
            try:
                text = await store.text(paper, bulk=True)
            except Exception as e:  # noqa: BLE001 - one paper must not stop the job
                log.warning("warm-up failed for %s: %r", paper.key, e)
                text = None
            record(paper, text)

    try:
        await asyncio.gather(*(worker() for _ in range(max(workers, 1))))
    finally:
        db.commit()
    return stats
