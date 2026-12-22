import json
import sqlite3

import pytest

from citescout.evaluation.sentences import resolve_key
from citescout.index.build import recompute_title_keys
from citescout.index.db import connect, ensure_schema, title_key, title_tail_key
from citescout.index.resolve import resolve_refs
from citescout.text import strip_author_prefix

EDEN = "Eden: Developer-Friendly Application-Integrated Far Memory"
EDEN_REF = "Developer-Friendly Application-Integrated far memory"


@pytest.fixture
def db(tmp_path):
    return connect(tmp_path / "i.sqlite")


def _paper(db, key, title):
    return db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title, norm_tail, year)"
        " VALUES (?,?,?,?,2020)",
        (key, title, title_key(title), title_tail_key(title)),
    ).lastrowid


def _gref(db, citing, title):
    db.execute(
        "INSERT INTO refs (citing, cited_text, src) VALUES (?,?,'grobid')",
        (citing, json.dumps({"title": title, "year": None})),
    )


def test_nfkc_math_mu():
    a = "Shinjuku: Preemptive Scheduling for \U0001d707second-scale Tail Latency"
    b = "Shinjuku: Preemptive Scheduling for μsecond-scale Tail Latency"
    assert title_key(a) == title_key(b)


def test_tail_key():
    assert title_tail_key(EDEN) == title_key(EDEN_REF)
    assert title_tail_key("M5: Short") is None
    assert title_tail_key("No colon here") is None


def test_strip_author_prefix():
    t = "Dimitrios Skarlatos, Daniel Gruss, and Tianyin Xu. Programmable system call security with eBPF"
    assert strip_author_prefix(t) == "Programmable system call security with eBPF"
    assert strip_author_prefix("Paxos made simple") == "Paxos made simple"
    assert (
        strip_author_prefix("Jane Roe, John Doe. Short") == "Jane Roe, John Doe. Short"
    )


def test_resolve_titles_uses_tail(db):
    src = _paper(db, "src", "Citing paper")
    eden = _paper(db, "eden", EDEN)
    _gref(db, src, EDEN_REF)
    resolve_refs(db)
    assert db.execute("SELECT cited_paper FROM refs").fetchone()[0] == eden


def test_resolve_titles_tail_must_be_unique(db):
    src = _paper(db, "src", "Citing paper")
    _paper(db, "a", EDEN)
    _paper(db, "b", "Other: " + EDEN_REF)
    _gref(db, src, EDEN_REF)
    resolve_refs(db)
    assert db.execute("SELECT cited_paper FROM refs").fetchone()[0] is None


def test_resolve_titles_strips_author_prefix(db):
    src = _paper(db, "src", "Citing paper")
    p = _paper(db, "p", "Programmable system call security with eBPF")
    _gref(
        db,
        src,
        "Dimitrios Skarlatos, Daniel Gruss, and Tianyin Xu. Programmable system call security with eBPF",
    )
    resolve_refs(db)
    assert db.execute("SELECT cited_paper FROM refs").fetchone()[0] == p


def test_resolve_key_uses_tail_and_author_strip(tmp_path):
    db = sqlite3.connect(tmp_path / "s.sqlite")
    db.row_factory = sqlite3.Row
    ensure_schema(db)
    eden = _paper(db, "eden", EDEN)
    ebpf = _paper(db, "ebpf", "Programmable system call security with eBPF")
    assert resolve_key({"title": EDEN_REF}, db).node == f"p:{eden}"
    t = "Dimitrios Skarlatos, Daniel Gruss, and Tianyin Xu. Programmable system call security with eBPF"
    assert resolve_key({"title": t}, db).node == f"p:{ebpf}"
    _paper(db, "dup", "Other: " + EDEN_REF)
    assert resolve_key({"title": EDEN_REF}, db) is None


def test_recompute_updates_tail(db):
    pid = _paper(db, "eden", EDEN)
    db.execute("UPDATE papers SET norm_tail = 'stale' WHERE id = ?", (pid,))
    recompute_title_keys(db)
    got = db.execute("SELECT norm_tail FROM papers WHERE id = ?", (pid,)).fetchone()[0]
    assert got == title_tail_key(EDEN)


def test_ensure_schema_adds_norm_tail(tmp_path):
    raw = sqlite3.connect(tmp_path / "o.sqlite")
    raw.execute(
        "CREATE TABLE papers (id INTEGER PRIMARY KEY, dblp_key TEXT UNIQUE NOT NULL,"
        " title TEXT NOT NULL, norm_title TEXT NOT NULL)"
    )
    ensure_schema(raw)
    cols = {r[1] for r in raw.execute("PRAGMA table_info(papers)")}
    idx = {r[1] for r in raw.execute("PRAGMA index_list(papers)")}
    assert "norm_tail" in cols and "papers_norm_tail" in idx


ORG_TITLE = "Red Hat, Linux Kernel. Live Patching Explained in Depth"
STRIPPED = "Live Patching Explained in Depth"


def test_resolve_titles_tries_original_key_before_author_strip(db):
    src = _paper(db, "src", "Citing paper")
    full = _paper(db, "full", ORG_TITLE)
    _paper(db, "short", STRIPPED)
    _gref(db, src, ORG_TITLE)
    resolve_refs(db)
    assert db.execute("SELECT cited_paper FROM refs").fetchone()[0] == full


def test_resolve_key_tries_original_key_before_author_strip(tmp_path):
    db = sqlite3.connect(tmp_path / "s.sqlite")
    db.row_factory = sqlite3.Row
    ensure_schema(db)
    full = _paper(db, "full", ORG_TITLE)
    _paper(db, "short", STRIPPED)
    assert resolve_key({"title": ORG_TITLE}, db).node == f"p:{full}"
