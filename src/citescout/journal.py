"""The journal of a `citescout cite` run: every finished piece of work, on disk at
once, so an interrupted run continues instead of starting over.

One append-only JSON-lines file per paper, next to its session
(`<sessions>/<key>.journal.jsonl`). Two kinds of lines:

- an analysis: the citation spots of one sentence (keyed by the sentence and its
  neighbours, which the analysis reads);
- a spot: the full result of one citation spot (keyed by the sentence and the spot).

Every line carries the run's `scope` (the .bib without the entries CiteScout itself
wrote, the settings that shape a result, the cutoff and the exclusions). Lines of
another scope are ignored: a changed .bib or setting never gets answers computed under
the old one. Keys are made from the text, not from line numbers, so edits elsewhere in
the paper do not invalidate them. A spot's line also carries a mark of the paper index
it was searched in (`index_stamp`): once the index has new papers, such a spot is
searched again (a kept "nothing found" must not outlive what could now be found).
Sentence analyses do not depend on the index and stay.

The journal outlives a complete run: `compact` keeps this scope's lines (whichever
files of the paper they came from), so the same command later analyses and searches
only what is new or changed. A spot that was left open is answered from here instead
of being searched (and paid for) again; a sentence that got its citation is no longer
a candidate. A result that found nothing while an outside source failed is kept only
until the run is complete: the next run searches it again. `fresh` (`cite --fresh`, a scan request's
`fresh`) forgets this scope's lines.

Several front-ends share the file (a `cite` run, a scan from an editor extension), each
possibly with its own scope and in its own process. Lines are appended and the file is
rewritten under a lock, `compact` reads the file again before it rewrites it (so lines
another process appended meanwhile are not lost), and the lines of other scopes stay
until they are OTHER_SCOPE_DAYS old.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

from citescout.filelock import locked
from citescout.slot_models import CiteSlot, SlotResult

# a result made while our own search was down, or cut short by the spot's time limit,
# is not final: it is neither journalled nor remembered as an answered claim
# ("llm": a model call failed for a reason that was not the request's fault)
CORE_PARTS = frozenset({"vectors", "index", "reranker", "timeout", "llm"})


OTHER_SCOPE_DAYS = 30  # how long `compact` keeps the lines of other scopes
# a result that found something stays past a complete run even when an outside source
# failed meanwhile (what it found was checked); one that found nothing does not
SETTLED = frozenset({"found", "reuse_existing", "needs_non_paper_source"})


def is_final(res: SlotResult) -> bool:
    """A result to keep and to give again: finished, made with our own search and the
    models working, and with no tool failing because of a bug (`defect:<tool>`)."""
    return (
        not res.refining
        and not (CORE_PARTS & set(res.degraded))
        and not any(d.startswith("defect:") for d in res.degraded)
    )


def _h(*parts: Any) -> str:
    raw = json.dumps(parts, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def analysis_key(sentence: str, previous: str = "", following: str = "") -> str:
    return _h("a", sentence, previous, following)


def spot_key(sentence: str, slot: CiteSlot) -> str:
    return _h(
        "s",
        sentence,
        slot.anchor_text,
        list(slot.span),
        slot.attaches_to,
        slot.role,
        slot.form,
        slot.property,
        slot.fixed_key,
    )


class Journal:
    def __init__(
        self, path: Path, scope: str, *, frozen: bool = False, index: str = ""
    ) -> None:
        self.path = Path(path)
        self.scope = scope
        # frozen (`cite --apply`): nothing new is computed, only what is here is used
        self.frozen = frozen
        # the state of the paper index now (`index_stamp`; "": not known, not checked)
        self.index = index
        self.set_aside = 0  # kept spots not used: searched in an older index
        self._analyses: dict[str, list[dict] | None] = {}
        self._spots: dict[str, dict] = {}
        self.reused_analyses = 0
        self.reused_spots = 0
        self._load()

    def _read_lines(self) -> list[str]:
        try:
            return self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []

    def _take(self, lines: list[str]) -> list[dict]:
        """Read `lines` into this journal (this scope's rows); returns the rows of
        other scopes, as they are."""
        self._analyses.clear()
        self._spots.clear()
        others: list[dict] = []
        stale: set[str] = set()
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue  # a line cut off by a crash: ignored
            if not isinstance(row, dict):
                continue
            if row.get("scope") != self.scope:
                others.append(row)
                continue
            # a row this version cannot read (written by another version) is dropped:
            # that piece of work is simply done again
            try:
                if row.get("t") == "a" and "k" in row:
                    slots = row.get("slots")
                    if slots is not None:
                        [CiteSlot.model_validate(r) for r in slots]
                    self._analyses[row["k"]] = slots
                elif (
                    row.get("t") == "s"
                    and "k" in row
                    and isinstance(row.get("r"), dict)
                ):
                    SlotResult.model_validate(row["r"])
                    if self.index and row.get("ix", self.index) != self.index:
                        # searched before the index grew: done again (a newer line
                        # of the same spot replaces it)
                        self._spots.pop(row["k"], None)
                        stale.add(row["k"])
                        continue
                    stale.discard(row["k"])
                    self._spots[row["k"]] = row["r"]
            except ValueError:
                continue
        self.set_aside = len(stale)
        return others

    def _load(self) -> None:
        self._take(self._read_lines())

    def _locked(self):
        """One process at a time appends to or rewrites the file."""
        return locked(self.path.with_name(self.path.name + ".lock"))

    def _write(self, rows: list[dict]) -> None:
        """Replace the file by `rows` (the caller holds the lock)."""
        if not rows:
            self.path.unlink(missing_ok=True)
            return
        tmp = self.path.with_name(self.path.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)

    def _append(self, row: dict) -> None:
        with self._locked():
            new = not self.path.exists()
            # a line cut off by a crash must not swallow the next row: start on a new
            # line
            torn = False
            if not new:
                with open(self.path, "rb") as f:
                    f.seek(0, os.SEEK_END)
                    if f.tell() > 0:
                        f.seek(-1, os.SEEK_END)
                        torn = f.read(1) != b"\n"
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(
                    ("\n" if torn else "")
                    + json.dumps(
                        {**row, "scope": self.scope, "ts": int(time.time())},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                f.flush()
            if new:
                os.chmod(self.path, 0o600)  # it holds text of the user's draft

    # -- analyses --------------------------------------------------------------------

    def has_analysis(self, key: str) -> bool:
        return key in self._analyses

    def analysis(self, key: str) -> list[CiteSlot] | None:
        """The stored spots of a sentence (call `has_analysis` first)."""
        self.reused_analyses += 1
        rows = self._analyses[key]
        return None if rows is None else [CiteSlot.model_validate(r) for r in rows]

    def put_analysis(self, key: str, slots: list[CiteSlot]) -> None:
        rows = [s.model_dump(mode="json") for s in slots]
        self._analyses[key] = rows
        self._append({"t": "a", "k": key, "slots": rows})

    # -- spots -----------------------------------------------------------------------

    def has_spot(self, key: str) -> bool:
        return key in self._spots

    def spot(self, key: str, slot: CiteSlot) -> SlotResult:
        """The stored result of a spot, for today's `slot` object."""
        self.reused_spots += 1
        res = SlotResult.model_validate(self._spots[key])
        res.slot = slot
        res.tokens = 0
        return res

    def put_spot(self, key: str, res: SlotResult) -> None:
        if not is_final(res):
            # done again next time. A result where only an outside source failed
            # (web:..., dblp) is kept.
            return
        row = res.model_dump(mode="json")
        self._spots[key] = row
        self._append(self._spot_row(key, row))

    # -- the file --------------------------------------------------------------------

    @property
    def kept(self) -> tuple[int, int]:
        """(sentence analyses, spot results) kept for this scope."""
        return len(self._analyses), len(self._spots)

    def _spot_row(self, key: str, row: dict) -> dict:
        out = {"t": "s", "k": key, "r": row}
        if self.index:
            out["ix"] = self.index
        return out

    def clear(self) -> None:
        """Forget this scope's lines (`fresh`); other scopes' lines stay."""
        with self._locked():
            others = self._take(self._read_lines())
            self._analyses.clear()
            self._spots.clear()
            self.set_aside = 0
            self._write(others)

    def compact(self) -> tuple[int, int]:
        """After a complete run: rewrite the file. The file is read again first, under
        the lock, so lines another process appended since this one loaded it are kept.

        This scope's lines stay whichever files of the paper they came from (a run on
        one section must not forget another section's work), except spots searched in
        an older index and spots that found nothing while an outside source failed
        (kept so far for a resume; a later run should search them again). Lines of other scopes (the
        other front-end, other settings) stay until they are OTHER_SCOPE_DAYS old.
        Returns what is kept of this scope, as `kept`."""
        now = int(time.time())
        with self._locked():
            others = self._take(self._read_lines())
            self._spots = {
                k: v
                for k, v in self._spots.items()
                if not v.get("degraded") or v.get("status") in SETTLED
            }
            keep_others = []
            for row in others:
                ts = row.get("ts")
                if not isinstance(ts, int):
                    row = {**row, "ts": now}  # an older line: it ages from now
                elif now - ts > OTHER_SCOPE_DAYS * 86400:
                    continue
                keep_others.append(row)
            mine = [
                {"t": "a", "k": k, "slots": v, "scope": self.scope, "ts": now}
                for k, v in self._analyses.items()
            ] + [
                {**self._spot_row(k, v), "scope": self.scope, "ts": now}
                for k, v in self._spots.items()
            ]
            self._write([*keep_others, *mine])
        return self.kept


def index_stamp(db_path: Path | str) -> str:
    """A cheap mark of the paper index: its newest paper row. It changes when papers
    are added (a rebuild, a new venue), not when existing papers are enriched or
    embedded, which background jobs do all the time. "" when the index cannot be
    read."""
    try:
        con = sqlite3.connect(f"file:{Path(db_path)}?mode=ro", uri=True, timeout=5)
        try:
            row = con.execute("select max(id) from papers").fetchone()
            return str(row[0] or "") if row else ""
        finally:
            con.close()
    except sqlite3.Error:
        return ""


def journal_path(sessions_root: Path, session_key: str) -> Path:
    return Path(sessions_root) / f"{session_key}.journal.jsonl"
