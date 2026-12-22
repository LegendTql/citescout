import asyncio
import sqlite3
from datetime import date
from pathlib import Path

import httpx
import respx

from citescout.index.contexts import (
    SqliteContextIndex,
    anchor_keys,
    build_contexts,
    parse_citation_contexts,
)
from citescout.index.db import connect, title_key

FIX = Path(__file__).parent.parent / "fixtures"
TEI = (FIX / "grobid_fulltext.tei.xml").read_text()
GROBID = "http://grobid.test:8070"
OVS = "The Design and Implementation of Open vSwitch"


def _add(db, key, title, year, pdf=None, doi=None, pub_date=None, arxiv=None):
    cur = db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title, year, pdf_path, doi, pub_date,"
        " arxiv_id) VALUES (?,?,?,?,?,?,?,?)",
        (key, title, title_key(title), year, pdf, doi, pub_date, arxiv),
    )
    db.commit()
    return cur.lastrowid


def test_parse_anchors_and_skips():
    ctxs = parse_citation_contexts(TEI)
    got = [(c.anchor_raw, c.name_like, c.ref_title[:5]) for c in ctxs]
    assert (
        got
        == [
            ("Systems such as Open vSwitch", True, "The D"),
            ("Ceph", True, "Ceph:"),  # own anchor, list punctuation and "and" trimmed
            ("Kafka", True, "Kafka"),
            ("Storage backends like RocksDB", True, "RocksD"[:5]),
            (
                "Storage backends like RocksDB",
                True,
                "Ceph:",
            ),  # grouped marker, same anchor
            ("We serve static content with Nginx", True, "Nginx"),
            ("Raft", False, "Kafka"),  # sentence-initial word is not name-like
        ]
    )
    # skipped: the interval, the equation number, the sentence-initial marker, the
    # reference with neither title nor URL
    page = ctxs[5]
    assert page.ref_url == "https://nginx.org" and page.ref_year == 2020
    assert ctxs[0].ref_doi == "10.1000/ovs" and ctxs[0].ref_venue == "NSDI"
    assert "Open vSwitch [1]" in ctxs[0].sentence


def _tei(sentence: str) -> str:
    return f"""<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body><div><p><s>{sentence}</s></p></div></body>
<back><listBibl>
<biblStruct xml:id="b0"><analytic><title>Some Real Paper Title</title></analytic><monogr><title>OSDI</title></monogr></biblStruct>
<biblStruct xml:id="b1"><analytic><title>Another Real Paper Title</title></analytic><monogr><title>FAST</title></monogr></biblStruct>
</listBibl></back></text></TEI>"""


def _ref(n: int, text: str | None = None) -> str:
    return f'<ref type="bibr" target="#b{n % 2}">{text or f"[{n}]"}</ref>'


def test_bracketed_numbers_after_line_eq_step_are_skipped():
    for lead in ("(line", "(line ", "Eq.", "Step", "in Figure", "Algorithm 1, lines"):
        tei = _tei(f"We apply the lemma {lead}{_ref(24)}{_ref(25)}{_ref(26)} here.")
        assert parse_citation_contexts(tei) == [], lead
    tei = _tei(f"as shown (line {_ref(29, '[29]')}, {_ref(30)}) and Raft {_ref(5)}.")
    assert [c.name for c in parse_citation_contexts(tei)] == ["raft"]
    # an interval marker is skipped, a real citation after "line" words is not
    assert parse_citation_contexts(_tei(f"Memcached {_ref(1, '[2,3)')}")) == []
    assert len(parse_citation_contexts(_tei(f"the line of work {_ref(1)}"))) == 1


def test_names_follow_the_shared_capture_rule():
    cases = {
        "For example ARC": "arc",
        "Key-value caches e.g. Memcached": "memcached",
        "e.g., Memcached": "memcached",
        "Policies like LRU and MQ": "mq",
        "Pelikan 8 and Cachelib": "cachelib",
        "It improves throughput and scalability; MICA": "mica",
        "It improves throughput and scalability MICA": "mica",
        "Systems such as Open vSwitch": "open vswitch",
        "We then deploy 3 replicas of Open vSwitch": "open vswitch",
        "Hits grew a lot in 2021": "",
        "with ratio 0.56": "",
        "and 0.6-1.5": "",
        "An approach with 0.6": "",
        "Compared to the baseline": "",
    }
    for sent, want in cases.items():
        got = parse_citation_contexts(_tei(f"{sent} {_ref(0)}."))
        assert got, sent
        assert got[0].name == want, (sent, got[0].name)
        assert got[0].name_like is bool(want)
        assert not got[0].anchor_raw.lower().startswith(("for example", "e.g", "and "))


def test_anchor_keys():
    assert anchor_keys("such as Open vSwitch") == [
        "vswitch",
        "open vswitch",
        "as open vswitch",
    ]
    assert anchor_keys("Müller,") == ["muller"]
    assert anchor_keys("") == []


def _name_of(anchor: str) -> str:
    from citescout.names import name_before

    return name_before(anchor, sentence_start=False)


def _populate(tmp_path):
    path = tmp_path / "i.sqlite"
    db = connect(path)
    ovs = _add(db, "ovs", OVS, 2015, doi="10.1000/ovs")
    ceph = _add(db, "ceph", "Ceph: A Scalable File System", 2006)
    older = _add(db, "a", "Citing A", 2018)
    newer = _add(db, "b", "Citing B", 2022, pub_date="2022-05-01")
    third = _add(db, "c", "Citing C", 2019, doi="10.9/c")
    self_ = _add(db, "s", "Self Paper", 2020, arxiv="2001.00001")

    def ins(citing, year, anchor, paper=None, raw="r", url=None, page=0, name_like=1):
        from citescout.index.contexts import RawContext, _store_keys, anchor_norm

        # name-like anchors: the stored name is the last capitalised run
        name = _name_of(anchor) if name_like else ""
        c = RawContext("", anchor, bool(name), "", raw, url, None, name=name)
        norm = name or anchor_norm(anchor)
        cur = db.execute(
            "INSERT INTO cite_contexts (citing, anchor_norm, anchor_raw, name_like,"
            " cited_paper, cited_raw, cited_url, is_page, citing_year)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (citing, norm, anchor, name_like, paper, raw, url, page, year),
        )
        db.executemany(
            "INSERT INTO cite_context_keys (key, ctx) VALUES (?,?)",
            [(k, cur.lastrowid) for k in _store_keys(c, norm)],
        )

    for citing, year in ((older, 2018), (older, 2018), (third, 2019), (newer, 2022)):
        ins(citing, year, "in Open vSwitch", ovs)
    ins(third, 2019, "the vSwitch", ceph)  # same last token, other work
    ins(self_, 2020, "Open vSwitch", ovs)
    ins(
        older,
        2018,
        "Open vSwitch",
        None,
        raw="OVS home page",
        url="https://ovs.org",
        page=1,
    )
    ins(
        older,
        2018,
        "see Nginx",
        None,
        raw="Nginx web server",
        url="https://nginx.org",
        page=1,
    )
    ins(
        third,
        2019,
        "of Nginx",
        None,
        raw="Nginx web server",
        url="https://nginx.org",
        page=1,
    )
    ins(older, 2018, "we use ovs", ovs, name_like=0)
    db.commit()
    db.close()
    return path, {
        "ovs": ovs,
        "ceph": ceph,
        "older": older,
        "newer": newer,
        "third": third,
        "self_": self_,
    }


def test_works_cited_for_counts_order_and_fallback(tmp_path):
    path, ids = _populate(tmp_path)
    idx = SqliteContextIndex(path)
    got = idx.works_cited_for("Open vSwitch")
    # exact full-anchor key only: the "the vSwitch" -> Ceph row is not mixed in
    assert [(c.node, c.count, c.is_page) for c in got] == [
        (f"p:{ids['ovs']}", 5, False),
        (None, 1, True),
    ]
    assert got[1].url == "https://ovs.org"
    # final review I2: a multi-token name with no full-key rows has no last-token
    # fallback; a single-token name reaches longer stored names, flagged fallback
    assert idx.works_cited_for("Fancy vSwitch") == []
    fb = idx.works_cited_for("vSwitch")
    assert {(c.node, c.fallback) for c in fb} == {
        (f"p:{ids['ovs']}", True),
        (None, True),
        (f"p:{ids['ceph']}", False),
    }
    pages = idx.works_cited_for("Nginx")
    assert [(c.url, c.count, c.is_page, c.node) for c in pages] == [
        ("https://nginx.org", 2, True, None)
    ]
    assert idx.works_cited_for("Unknown") == []
    assert idx.works_cited_for("") == []


def test_filters_before_exclude_and_keys(tmp_path):
    path, ids = _populate(tmp_path)
    idx = SqliteContextIndex(path)
    ovs = f"p:{ids['ovs']}"

    def count(**kw):
        got = [c for c in idx.works_cited_for("Open vSwitch", **kw) if c.node == ovs]
        return got[0].count if got else 0

    assert count() == 5
    assert count(before=date(2022, 1, 1)) == 4  # drops the paper dated 2022-05-01
    assert count(before=date(2018, 6, 1)) == 0  # 2018+ papers (year fallback) dropped
    assert count(exclude=frozenset({f"p:{ids['older']}"})) == 3
    assert count(exclude_keys=frozenset({"10.9/c"})) == 4  # by citing DOI
    assert count(exclude_keys=frozenset({title_key("Citing B")})) == 4
    assert count(exclude_keys=frozenset({"arxiv:2001.00001"})) == 4
    assert count(exclude=frozenset({ovs})) == 0  # the cited work itself is excluded
    assert count(exclude_keys=frozenset({"10.1000/ovs"})) == 0
    # pages are filtered by their citing paper too
    pages = idx.works_cited_for(
        "Nginx", exclude=frozenset({f"p:{ids['older']}", f"p:{ids['third']}"})
    )
    assert pages == []
    pages = idx.works_cited_for("Nginx", before=date(2019, 1, 1))
    assert [c.count for c in pages] == [1]


def test_names_for(tmp_path):
    path, ids = _populate(tmp_path)
    idx = SqliteContextIndex(path)
    # "in Open vSwitch" x4 -> trailing name run; the name_like=0 row is ignored
    assert idx.names_for(f"p:{ids['ovs']}")[0] == "open vswitch"
    assert idx.names_for(f"p:{ids['ceph']}") == []  # seen once only
    assert idx.names_for("x:W1") == [] and idx.names_for("junk") == []


def _pdf(tmp_path, name):
    p = tmp_path / name
    p.write_bytes(b"%PDF-1.4")
    return str(p)


@respx.mock
def test_build_contexts_resumable_and_marks_failures(tmp_path):
    path = tmp_path / "i.sqlite"
    db = connect(path)
    ovs = _add(db, "ovs", OVS, 2015, doi="10.1000/ovs")
    a = _add(db, "a", "Citing A", 2018, pdf=_pdf(tmp_path, "a.pdf"))
    b = _add(db, "b", "Citing B", 2019, pdf=_pdf(tmp_path, "b.pdf"))
    c = _add(db, "c", "Citing C", 2019, pdf="error:404")  # no local PDF
    _add(db, "d", "Citing D", 2019, pdf=str(tmp_path / "missing.pdf"))
    db.close()
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content
        calls.append(body)
        assert b"segmentSentences" in body and b"includeRawCitations" in body
        if b'filename="b.pdf"' in body:
            return httpx.Response(500)
        return httpx.Response(200, text=TEI)

    route = respx.post(f"{GROBID}/api/processFulltextDocument").mock(
        side_effect=handler
    )
    stats = asyncio.run(build_contexts(path, GROBID, limit=None, concurrency=2))
    assert (stats.done, stats.failed) == (1, 2) and stats.contexts == 7
    assert route.call_count == 2
    db = sqlite3.connect(path)
    st = dict(db.execute("SELECT id, ctx_status FROM papers"))
    assert st[a] == "ok" and st[b] == "failed" and st[c] is None
    rows = db.execute(
        "SELECT anchor_raw, cited_paper, cited_url, is_page, citing_year, name_like"
        " FROM cite_contexts WHERE citing = ? ORDER BY id",
        (a,),
    ).fetchall()
    assert len(rows) == 7
    assert rows[0] == (
        "Systems such as Open vSwitch",
        ovs,
        None,
        0,
        2018,
        1,
    )  # DOI link
    assert rows[5][1:5] == (None, "https://nginx.org", 1, 2018)  # a web page
    assert db.execute("SELECT count(*) FROM cite_context_keys").fetchone()[0] > 7
    db.close()
    # resumable: nothing left to do, no new requests
    stats = asyncio.run(build_contexts(path, GROBID, limit=None))
    assert stats.done == stats.failed == 0 and route.call_count == 2
    got = SqliteContextIndex(path).works_cited_for("Open vSwitch")
    assert [(x.node, x.count) for x in got] == [(f"p:{ovs}", 1)]


@respx.mock
def test_build_contexts_limit_and_transport_error_leaves_untried(tmp_path):
    path = tmp_path / "i.sqlite"
    db = connect(path)
    a = _add(db, "a", "Citing A", 2018, pdf=_pdf(tmp_path, "a.pdf"))
    b = _add(db, "b", "Citing B", 2019, pdf=_pdf(tmp_path, "b.pdf"))
    db.close()
    respx.post(f"{GROBID}/api/processFulltextDocument").mock(
        return_value=httpx.Response(200, text="<not xml")
    )
    stats = asyncio.run(build_contexts(path, GROBID, limit=1))
    assert stats.failed == 1 and stats.done == 0  # bad XML is a failure
    db = sqlite3.connect(path)
    st = dict(db.execute("SELECT id, ctx_status FROM papers"))
    assert st[a] == "failed" and st[b] is None
    db.close()


def test_schema_is_idempotent_on_existing_db(tmp_path):
    path = tmp_path / "i.sqlite"
    raw = sqlite3.connect(path)
    raw.execute(
        "CREATE TABLE papers (id INTEGER PRIMARY KEY, dblp_key TEXT UNIQUE NOT NULL,"
        " title TEXT NOT NULL, norm_title TEXT NOT NULL)"
    )
    raw.commit()
    raw.close()
    for _ in range(2):
        db = connect(path)
        assert "ctx_status" in {r[1] for r in db.execute("PRAGMA table_info(papers)")}
        assert db.execute("SELECT count(*) FROM cite_contexts").fetchone()[0] == 0
        db.close()


def test_has_rows_gate(tmp_path):
    path, _ = _populate(tmp_path)
    assert SqliteContextIndex.has_rows(path)
    empty = tmp_path / "e.sqlite"
    connect(empty).close()
    assert not SqliteContextIndex.has_rows(empty)
    old = tmp_path / "o.sqlite"
    sqlite3.connect(old).close()
    assert not SqliteContextIndex.has_rows(old)


async def test_build_deps_opens_context_index_only_with_rows(monkeypatch, tmp_path):
    from citescout.config import Settings
    from citescout.pipeline.run import build_deps

    monkeypatch.setenv("DEEPSEEK_API_KEY", "dummy")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "dummy")
    path, _ = _populate(tmp_path)
    empty = tmp_path / "e.sqlite"
    connect(empty).close()
    for db_path, want in ((path, True), (empty, False), (tmp_path / "none", False)):
        settings = Settings(cache_path=tmp_path / f"c{want}.sqlite")
        settings.index.path = db_path
        deps = build_deps(settings)
        try:
            assert isinstance(deps.context_index, SqliteContextIndex) is want
            assert (deps.context_index is None) is (not want)
        finally:
            await deps.aclose()


@respx.mock
def test_cli_contexts_and_stats(tmp_path):
    from typer.testing import CliRunner

    from citescout.cli import app

    cfg = tmp_path / "c.toml"
    cfg.write_text(
        f'[index]\npath = "{tmp_path / "p.sqlite"}"\n'
        f'vectors = "{tmp_path / "vec"}"\nsnapshots = "{tmp_path / "snaps"}"\n'
    )
    db = connect(tmp_path / "p.sqlite")
    _add(db, "a", "Citing A", 2018, pdf=_pdf(tmp_path, "a.pdf"))
    db.close()
    respx.post(f"{GROBID}/api/processFulltextDocument").mock(
        return_value=httpx.Response(200, text=TEI)
    )
    r = CliRunner().invoke(
        app, ["index", "contexts", "--url", GROBID, "--config", str(cfg)]
    )
    assert r.exit_code == 0, r.output
    assert "done=1" in r.output and "contexts=7" in r.output
    r = CliRunner().invoke(app, ["index", "stats", "--config", str(cfg)])
    assert r.exit_code == 0 and "citation contexts: 7" in r.output


def test_names_for_filters_like_works_cited_for(tmp_path):
    path, ids = _populate(tmp_path)
    idx = SqliteContextIndex(path)
    node = f"p:{ids['ovs']}"
    assert idx.names_for(node) == ["open vswitch"]
    assert idx.names_for(node, before=date(2019, 1, 1)) == ["open vswitch"]  # 2 left
    assert idx.names_for(node, before=date(2018, 6, 1)) == []
    assert idx.names_for(node, exclude=frozenset({f"p:{ids['older']}"})) == [
        "open vswitch"
    ]
    gone = frozenset(f"p:{ids[k]}" for k in ("older", "third", "newer"))
    assert idx.names_for(node, exclude=gone) == []
    assert idx.names_for(node, exclude_keys=frozenset({"10.9/c"})) == ["open vswitch"]
    assert idx.names_for(node, exclude_keys=frozenset({"10.1000/ovs"})) == []
    assert idx.names_for(node, exclude=frozenset({node})) == []


def test_unlinked_rows_checked_against_exclude_keys(tmp_path):
    path, ids = _populate(tmp_path)
    db = sqlite3.connect(path)
    cur = db.execute(
        "INSERT INTO cite_contexts (citing, anchor_norm, anchor_raw, name_like, cited_raw,"
        " is_page) VALUES (?, 'zed', 'Zed', 1, 'A. Author. The Zed Storage System Design."
        " arXiv:2001.99999, 2020.', 0)",
        (ids["third"],),
    )
    db.execute("INSERT INTO cite_context_keys VALUES ('zed', ?)", (cur.lastrowid,))
    db.commit()
    db.close()
    idx = SqliteContextIndex(path)
    assert len(idx.works_cited_for("Zed")) == 1
    for key in (title_key("The Zed Storage System Design"), "arxiv:2001.99999"):
        assert idx.works_cited_for("Zed", exclude_keys=frozenset({key})) == []


@respx.mock
def test_build_contexts_circuit_breaker_and_transient_statuses(tmp_path, monkeypatch):
    import pytest

    from citescout.index import contexts as mod

    monkeypatch.setattr(mod, "_BACKOFF", 0)
    path = tmp_path / "i.sqlite"
    db = connect(path)
    for i in range(12):
        _add(db, f"p{i}", f"Paper {i}", 2018, pdf=_pdf(tmp_path, f"p{i}.pdf"))
    db.close()
    route = respx.post(f"{GROBID}/api/processFulltextDocument").mock(
        side_effect=httpx.ConnectError("down")
    )
    with pytest.raises(mod.GrobidUnavailable):
        asyncio.run(build_contexts(path, GROBID, concurrency=1))
    assert route.call_count == mod.MAX_CONSECUTIVE_DOWN  # not one try per paper
    db = sqlite3.connect(path)
    assert (
        db.execute(
            "SELECT count(*) FROM papers WHERE ctx_status IS NOT NULL"
        ).fetchone()[0]
        == 0
    )
    db.close()
    # 429/502/504 (and 503 after its retries) stay untried; 404 is a failure
    codes = iter([429, 502, 504, 503, 503, 503, 404] + [200] * 20)
    respx.post(f"{GROBID}/api/processFulltextDocument").mock(
        side_effect=lambda req: httpx.Response(next(codes), text=TEI)
    )
    stats = asyncio.run(build_contexts(path, GROBID, concurrency=1, limit=5))
    assert (stats.skipped, stats.failed, stats.done) == (4, 1, 0)
    db = sqlite3.connect(path)
    st = [r[0] for r in db.execute("SELECT ctx_status FROM papers ORDER BY id LIMIT 5")]
    assert st[:3] == [None, None, None]
    db.close()


async def test_build_deps_closes_context_index_when_later_step_fails(
    monkeypatch, tmp_path
):
    import pytest

    from citescout.config import Settings
    from citescout.pipeline import run as run_mod

    monkeypatch.setenv("DEEPSEEK_API_KEY", "dummy")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "dummy")
    path, _ = _populate(tmp_path)
    settings = Settings(cache_path=tmp_path / "c.sqlite")
    settings.index.path = path
    opened = []
    real = run_mod._open_context_index

    def spy(s):
        idx = real(s)
        opened.append(idx)
        return idx

    class Boom(Exception):
        pass

    def boom(*a, **kw):
        raise Boom

    monkeypatch.setattr(run_mod, "_open_context_index", spy)
    monkeypatch.setattr(run_mod, "Deps", boom)
    with pytest.raises(Boom):
        run_mod.build_deps(settings)
    with pytest.raises(sqlite3.ProgrammingError):  # connection was closed
        opened[0].db.execute("SELECT 1")
