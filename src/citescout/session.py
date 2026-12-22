"""The paper session: what CiteScout remembers about one paper across spots, Finds and
scans (design: docs/superpowers/specs/2026-12-20-paper-session-design.md).

Memory, not context: the session is stored state; each DeepSeek call gets only the part
of it that concerns its spot (`view`), and some of it is used by code alone (answered
claims are reused without a model call, rejected papers are filtered out).

Stored as JSON under the user data directory, one file per paper, written atomically
with mode 600. Holds only text from the user's own draft and the tool's results.

Several processes may work on one paper at the same time (the editor extension's
server and a `citescout cite` run). A save therefore never writes "what this process
has" over the file: under a lock it reads what is stored now, adds what this process
changed since it last looked (a three-way merge, `merge`), and writes the result. Each
decision, event and answered claim is a fact with its own identity, so facts from both
sides are kept. A file this version cannot read (written by a newer version, or
damaged) is never replaced: it is moved aside and named in a warning. A file of an
older version is upgraded on reading (`UPGRADES`).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, PrivateAttr

from citescout.filelock import locked

log = logging.getLogger(__name__)

SESSION_VERSION = 1
MAX_EVENTS = 2000  # older events are covered by the summary


def sessions_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME")
    root = Path(base) if base else Path.home() / ".local" / "share"
    return root / "citescout" / "sessions"


class Event(BaseModel):
    """One finished spot, compact (what the session history records)."""

    at: float = Field(default_factory=time.time)
    section: str = ""
    sentence: str = ""  # cut to 300 characters
    anchor: str = ""
    kind: str = ""  # the slot's attaches_to
    status: str = ""
    route: list[str] = []
    picks: list[str] = []  # "key: title (year)" of the first shown candidates (<= 3)


class Decision(BaseModel):
    at: float = Field(default_factory=time.time)
    action: Literal["insert", "reject"]
    anchor: str = ""
    key: str = ""  # the cite key inserted / rejected
    node: str | None = None  # the index paper, when known
    title: str = ""


class ClaimAnswer(BaseModel):
    """A settled open claim; a later identical claim is answered from it."""

    key: str
    anchor: str
    picks: list[str] = []
    result: dict = {}  # the SlotResult (model_dump), reused as the answer


class PaperSession(BaseModel):
    version: int = SESSION_VERSION
    key: str
    title: str = ""
    created: float = Field(default_factory=time.time)
    updated: float = Field(default_factory=time.time)
    events: list[Event] = []
    decisions: list[Decision] = []
    # cite keys CiteScout itself wrote into the paper's .bib (papers and web pages):
    # they are not the author's changes, so they do not change a run's scope
    written_keys: list[str] = []
    # the paper context as first sent to the models, kept so later prompts start with
    # the very same text (`paper_memory.frozen`): {"text", "rest", "bib"}
    prefix_base: dict | None = None
    claims: dict[str, ClaimAnswer] = {}
    summary: str = ""  # model-written summary of events[:summary_upto]
    summary_upto: int = 0
    stats: dict[str, int] = {}  # counters: spots, reused_claims, compactions, ...
    # what the file held when this process last read or wrote it (`SessionStore`):
    # the base of the next merge. Not stored.
    _base: dict | None = PrivateAttr(default=None)
    _seen: tuple[int, int] | None = PrivateAttr(default=None)  # file (mtime_ns, size)

    def bump(self, name: str, n: int = 1) -> None:
        self.stats[name] = self.stats.get(name, 0) + n

    def record(self, event: Event) -> None:
        self.events.append(event)
        if len(self.events) > MAX_EVENTS:
            drop = len(self.events) - MAX_EVENTS
            self.events = self.events[drop:]
            self.summary_upto = max(0, self.summary_upto - drop)
        self.bump("spots")
        self.updated = time.time()

    def decide(self, d: Decision) -> None:
        self.decisions.append(d)
        self.bump("inserted" if d.action == "insert" else "rejected")
        self.updated = time.time()

    def rejected_nodes(self, anchor: str) -> set[str]:
        a = norm_anchor(anchor)
        return {
            d.node
            for d in self.decisions
            if d.action == "reject" and d.node and norm_anchor(d.anchor) == a
        }

    def inserted_nodes(self) -> list[str]:
        return [d.node for d in self.decisions if d.action == "insert" and d.node]


def norm_anchor(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def session_key(
    paper: str | None = None, title: str = "", authors: list[str] = ()
) -> str:
    """The session's key: the client's stable `paper` id (Overleaf project id, VS Code
    folder, the main file's path), else the title and author surnames."""
    if paper and paper.strip():
        # the VS Code extension sends "vscode:<folder>", `citescout cite` the folder
        # itself: the same paper, so the same session and kept work
        raw = "paper:" + paper.strip().removeprefix("vscode:").rstrip("/\\")
    else:
        raw = (
            "title:"
            + norm_anchor(title)
            + "|"
            + ",".join(sorted(a.lower() for a in authors))
        )
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


# -- old files -----------------------------------------------------------------------

# version -> the function that turns a stored session of that version into the next
# one. Add an entry whenever SESSION_VERSION is raised; never drop one.
UPGRADES: dict[int, Callable[[dict], dict]] = {}


def upgrade(raw: Any) -> dict | None:
    """`raw` (a stored session) brought to this version, or None when it cannot be:
    not a session, written by a newer version, or from a version with no upgrade."""
    if not isinstance(raw, dict):
        return None
    version = raw.get("version", 1)
    if not isinstance(version, int) or isinstance(version, bool):
        return None
    while version < SESSION_VERSION:
        step = UPGRADES.get(version)
        if step is None:
            return None
        raw = step(dict(raw))
        version += 1
        raw["version"] = version
    return raw if version == SESSION_VERSION else None


# -- merging what two processes hold ---------------------------------------------------


def _fid(x: BaseModel) -> str:
    """The identity of a fact (an event or a decision): its content. Two processes
    never produce the same one (it carries the time it was made)."""
    return hashlib.sha256(x.model_dump_json().encode()).hexdigest()[:20]


def _facts(s: PaperSession | None) -> dict:
    """What a merge needs to know about a state to tell what changed since."""
    if s is None:
        return {
            "events": set(),
            "decisions": set(),
            "claims": {},
            "written": set(),
            "prefix": None,
            "summary": ("", 0),
            "stats": {},
        }
    return {
        "events": {_fid(e) for e in s.events},
        "decisions": {_fid(d) for d in s.decisions},
        "claims": {k: _fid(c) for k, c in s.claims.items()},
        "written": set(s.written_keys),
        "prefix": json.dumps(s.prefix_base, sort_keys=True, default=str),
        "summary": (s.summary, s.summary_upto),
        "stats": dict(s.stats),
    }


def merge(mine: PaperSession, theirs: PaperSession) -> None:
    """Bring into `mine` (in place) what `theirs` (the stored state) holds, keeping
    what `mine` changed since its base (`mine._base`, the state both started from).

    Facts are united: every decision, event, answered claim and written key of both
    sides stays. A single value (the summary, the frozen prefix, a claim's answer)
    is mine when I changed it since the base, else theirs. Counters add up."""
    base = mine._base or _facts(None)
    # decisions: theirs in their order, then mine that they do not have
    have = {_fid(d) for d in theirs.decisions}
    mine.decisions = [
        *theirs.decisions,
        *(d for d in mine.decisions if _fid(d) not in have),
    ]
    # events: the summary covers a prefix of the list, so the side whose summary is
    # kept goes first and the other side's new events follow it
    mine_summary_changed = (mine.summary, mine.summary_upto) != base["summary"]
    # What is new, and what is gone, is judged against the base: an event both sides
    # knew and one of them has since dropped (the cap on events) stays dropped.
    known = base["events"]
    their_ids = {_fid(e) for e in theirs.events}
    my_ids = {_fid(e) for e in mine.events}
    my_gone, their_gone = known - my_ids, known - their_ids

    def without(events: list[Event], gone: set[str], upto: int) -> tuple[list, int]:
        """`events` without the dropped ones, and `upto` moved accordingly."""
        kept = [e for e in events if _fid(e) not in gone]
        lost_before = sum(1 for e in events[:upto] if _fid(e) in gone)
        return kept, max(0, upto - lost_before)

    if (
        mine_summary_changed
        and (theirs.summary, theirs.summary_upto) == base["summary"]
    ):
        first, upto = without(mine.events, their_gone, mine.summary_upto)
        new = [e for e in theirs.events if _fid(e) not in my_ids | known]
        mine.events, mine.summary_upto = [*first, *new], upto
    else:
        first, upto = without(theirs.events, my_gone, theirs.summary_upto)
        new = [e for e in mine.events if _fid(e) not in their_ids | known]
        mine.events = [*first, *new]
        mine.summary, mine.summary_upto = theirs.summary, upto
    if len(mine.events) > MAX_EVENTS:
        drop = len(mine.events) - MAX_EVENTS
        mine.events = mine.events[drop:]
        mine.summary_upto = max(0, mine.summary_upto - drop)
    # answered claims: a claim I answered (or answered anew) since the base is mine
    claims = dict(theirs.claims)
    for k, c in mine.claims.items():
        if k not in claims or base["claims"].get(k) != _fid(c):
            claims[k] = c
    mine.claims = claims
    mine.written_keys = list(dict.fromkeys([*theirs.written_keys, *mine.written_keys]))
    if json.dumps(mine.prefix_base, sort_keys=True, default=str) == base["prefix"]:
        mine.prefix_base = theirs.prefix_base
    names = set(mine.stats) | set(theirs.stats)
    mine.stats = {
        n: theirs.stats.get(n, 0) + mine.stats.get(n, 0) - base["stats"].get(n, 0)
        for n in sorted(names)
    }
    mine.title = mine.title or theirs.title
    mine.created = min(mine.created, theirs.created)
    mine.updated = max(mine.updated, theirs.updated)


class SessionStore:
    """Sessions on disk, one JSON file per key."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root) if root is not None else sessions_dir()

    def path(self, key: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{8,64}", key):
            raise ValueError("bad session key")
        return self.root / f"{key}.json"

    def _read(self, key: str) -> tuple[PaperSession | None, bool]:
        """(the stored session, the file is in the way). `None, False`: no file.
        `None, True`: a file this version cannot read, which must not be replaced."""
        p = self.path(key)
        try:
            text = p.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None, False
        except (OSError, UnicodeDecodeError):
            return None, True
        try:
            raw = upgrade(json.loads(text))
            if raw is None:
                return None, True
            s = PaperSession.model_validate(raw)
        except ValueError:
            return None, True
        return (s, False) if s.key == key else (None, True)

    def _set_aside(self, key: str) -> None:
        """Move a file that cannot be read out of the way, keeping it."""
        p = self.path(key)
        aside = p.with_name(f"{p.name}.unreadable-{time.strftime('%Y%m%d-%H%M%S')}")
        try:
            os.replace(p, aside)
        except OSError:
            return
        log.warning(
            "The saved session %s could not be read by this version of CiteScout. "
            "It was kept as %s and a new session was started.",
            p.name,
            aside.name,
        )

    def _locked(self, key: str):
        """One process at a time reads, merges and writes a paper's file."""
        return locked(self.path(key).with_suffix(".lock"))

    def _stamp(self, key: str) -> tuple[int, int] | None:
        try:
            st = self.path(key).stat()
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size

    def open(self, key: str, title: str = "") -> PaperSession:
        """The stored session, or a new one. A file that cannot be read is left
        where it is until the first save sets it aside."""
        stored, _ = self._read(key)
        s = stored if stored is not None else PaperSession(key=key, title=title)
        if title and not s.title:
            s.title = title
        s._base = _facts(stored) if stored is not None else _facts(None)
        s._seen = self._stamp(key) if stored is not None else None
        return s

    def refresh(self, session: PaperSession) -> bool:
        """Take in what another process saved since this one last looked (nothing is
        written). True when something was taken in."""
        if self._stamp(session.key) == session._seen:
            return False
        stored, _ = self._read(session.key)
        if stored is None:
            return False
        merge(session, stored)
        session._base = _facts(stored)
        session._seen = self._stamp(session.key)
        return True

    def save(self, session: PaperSession) -> Path:
        """Merge with what is stored now and write atomically (temp file + rename),
        mode 600. `session` ends up holding the merged state."""
        p = self.path(session.key)
        with self._locked(session.key):
            stored, in_the_way = self._read(session.key)
            if in_the_way:
                self._set_aside(session.key)
            if stored is not None:
                merge(session, stored)
            fd, tmp = tempfile.mkstemp(dir=self.root, prefix=".tmp-", suffix=".json")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(session.model_dump_json())
                os.chmod(tmp, 0o600)
                os.replace(tmp, p)
            except BaseException:
                Path(tmp).unlink(missing_ok=True)
                raise
            session._base = _facts(session)
            session._seen = self._stamp(session.key)
        return p

    def clear(self, key: str) -> bool:
        """Forget a paper: its session and the journal of its unfinished run."""
        p = self.path(key)
        journal = p.with_name(f"{key}.journal.jsonl")
        had = p.exists() or journal.exists()
        p.unlink(missing_ok=True)
        journal.unlink(missing_ok=True)
        p.with_suffix(".lock").unlink(missing_ok=True)
        journal.with_name(journal.name + ".lock").unlink(missing_ok=True)
        return had

    def list(self) -> list[PaperSession]:
        out = []
        for p in sorted(self.root.glob("*.json")) if self.root.is_dir() else []:
            if not re.fullmatch(r"[0-9a-f]{8,64}", p.stem):
                continue
            stored, _ = self._read(p.stem)
            if stored is not None:
                out.append(stored)
        return out


def describe(session: PaperSession) -> str:
    """A short human summary (for `citescout session show`)."""
    lines = [
        f"session {session.key}  {session.title or '(untitled)'}",
        (
            f"  spots {len(session.events)}, answered claims {len(session.claims)}, "
            f"decisions {len(session.decisions)}, stats {json.dumps(session.stats)}"
        ),
    ]
    if session.summary:
        lines.append(f"  summary: {session.summary[:300]}")
    for e in session.events[-5:]:
        lines.append(
            f"  - [{e.section}] {e.anchor}: {e.status} {'; '.join(e.picks[:2])}"
        )
    return "\n".join(lines)
