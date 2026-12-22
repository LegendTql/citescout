"""Paper sessions behind the HTTP API: open one per Find / scan, and fold the user's
Insert / Reject decisions (feedback) back into it.

A result's `request_id` is remembered with its session key and, per slot, the phrase
and each candidate's index paper, so a later feedback record (request id, slot id,
cite key) can be recorded as a `Decision` in the right session. It is remembered in
memory and in a small file next to the sessions, so an Insert or Reject clicked after
the server was restarted still counts.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
from collections import OrderedDict
from pathlib import Path

from citescout.api.schema import Feedback, FindResult, ScanResult, Slot
from citescout.config import Settings
from citescout.pipeline.context import ProjectContext
from citescout.pipeline.session_run import SessionRun
from citescout.session import Decision, PaperSession, SessionStore, session_key

log = logging.getLogger(__name__)

MAX_REMEMBERED = 500
MAX_LIVE = 64
REQUESTS_DIR = "requests"  # under the sessions folder: one small file per result
# request id -> (session key, slot id -> (phrase, cite key -> (node, title)))
_RESULTS: OrderedDict[str, tuple[str, dict[str, tuple[str, dict]]]] = OrderedDict()
# One live session object per paper, shared by every request on the server's event
# loop: a decision recorded while a scan runs is seen by that scan, and no request
# saves an older copy over it.
_LIVE: OrderedDict[tuple[str, str], PaperSession] = OrderedDict()


def live_session(key: str, store: SessionStore, title: str = "") -> PaperSession:
    k = (str(store.root), key)
    s = _LIVE.get(k)
    if s is None:
        s = store.open(key, title=title)
        _LIVE[k] = s
    else:
        # another process (a `citescout cite` run on this paper) may have saved
        # since: take its decisions and answers in before this request starts
        try:
            store.refresh(s)
        except (OSError, ValueError) as e:
            log.warning("session %s not refreshed: %s", key[:8], type(e).__name__)
    _LIVE.move_to_end(k)
    while len(_LIVE) > MAX_LIVE:
        _LIVE.popitem(last=False)
    if title and not s.title:
        s.title = title
    return s


def open_run(
    paper: str | None,
    ctx: ProjectContext | None,
    settings: Settings,
    llm=None,
    store: SessionStore | None = None,
) -> SessionRun | None:
    """The session run for a request (None when sessions are off or there is no
    project): keyed by the client's `paper` id, else the title and authors."""
    if not settings.slots.session or ctx is None:
        return None
    if not paper and not ctx.title:
        return None  # nothing stable to key the session on
    store = store or SessionStore()
    key = session_key(paper, ctx.title, list(ctx.own_authors))
    return SessionRun(live_session(key, store, ctx.title), store, llm=llm)


def _request_path(root: Path, request_id: str) -> Path:
    # the id comes from a client: only its hash ever becomes a file name
    name = hashlib.sha256(request_id.encode()).hexdigest()[:32]
    return Path(root) / REQUESTS_DIR / f"{name}.json"


def _keep_request(root: Path, request_id: str, key: str, slots: dict) -> None:
    """Write what feedback needs to know about a result; best effort."""
    path = _request_path(root, request_id)
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"request_id": request_id, "session": key, "slots": slots}, f)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        files = sorted(
            (p for p in path.parent.glob("*.json")), key=lambda p: p.stat().st_mtime
        )
        for old in files[: max(0, len(files) - MAX_REMEMBERED)]:
            old.unlink(missing_ok=True)
    except OSError as e:
        log.warning("result not remembered for feedback: %s", type(e).__name__)


def _kept_request(root: Path, request_id: str) -> tuple[str, dict] | None:
    try:
        raw = json.loads(_request_path(root, request_id).read_text(encoding="utf-8"))
        if raw.get("request_id") != request_id:
            return None
        slots = {
            sid: (str(v[0]), {ck: (c[0], str(c[1])) for ck, c in dict(v[1]).items()})
            for sid, v in dict(raw["slots"]).items()
        }
        return str(raw["session"]), slots
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


def _slots_of(result: FindResult | ScanResult) -> list[Slot]:
    if isinstance(result, FindResult):
        return list(result.slots)
    return [s for issue in result.issues for s in issue.slots]


def remember(result: FindResult | ScanResult, run: SessionRun | None) -> None:
    """Remember which session and papers a result's slots belong to (for feedback);
    early results too (their request id is the final one), merged slot by slot."""
    if run is None:
        return
    known = _RESULTS.get(result.request_id)
    slots = dict(known[1]) if known is not None else {}
    for s in _slots_of(result):
        cands = {c.cite_key: (c.node, c.title) for c in s.candidates}
        if s.id in slots:  # keep papers shown earlier (Insert from the early list)
            cands = {**slots[s.id][1], **cands}
        slots[s.id] = (s.anchor_text, cands)
    _RESULTS[result.request_id] = (run.session.key, slots)
    _RESULTS.move_to_end(result.request_id)
    while len(_RESULTS) > MAX_REMEMBERED:
        _RESULTS.popitem(last=False)
    if run.store is not None:
        _keep_request(run.store.root, result.request_id, run.session.key, slots)


def apply_feedback(fb: Feedback, store: SessionStore | None = None) -> bool:
    """Record an Insert / Reject in its session; False when the request is unknown
    or the action is not a decision. A result shown before the server was restarted
    is still known (from its file)."""
    if fb.action not in ("insert", "accept", "reject"):
        return False
    store = store or SessionStore()
    known = _RESULTS.get(fb.request_id) or _kept_request(store.root, fb.request_id)
    if known is None:
        return False
    key, slots = known
    anchor, cands = slots.get(fb.slot_id, ("", {}))
    node, title = cands.get(fb.candidate_key, (None, ""))
    session = live_session(key, store)
    session.decide(
        Decision(
            action="reject" if fb.action == "reject" else "insert",
            anchor=anchor,
            key=fb.candidate_key,
            node=node,
            title=title,
        )
    )
    store.save(session)
    return True
