import json

import pytest

from citescout.index.db import connect, title_key
from citescout.index.resolve import collect_external, resolve_refs


@pytest.fixture
def db(tmp_path):
    return connect(tmp_path / "i.sqlite")


def _paper(db, key, title="T", year=2020, doi=None, oa=None):
    cur = db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title, year, doi, openalex_id) VALUES (?,?,?,?,?,?)",
        (key, title, title_key(title), year, doi, oa),
    )
    return cur.lastrowid


def _gref(db, citing, title, year=None, doi=None):
    text = json.dumps(
        {"title": title, "authors": [], "year": year, "venue": None, "doi": doi}
    )
    db.execute(
        "INSERT INTO refs (citing, cited_doi, cited_text, src) VALUES (?,?,?,'grobid')",
        (citing, doi, text),
    )


def _oref(db, citing, oa):
    db.execute(
        "INSERT INTO refs (citing, cited_openalex, src) VALUES (?,?,'openalex')",
        (citing, oa),
    )


def _cited(db):
    return [r[0] for r in db.execute("SELECT cited_paper FROM refs ORDER BY rowid")]


def test_resolve_by_openalex_doi_title(db):
    a = _paper(db, "a")
    b = _paper(db, "b", oa="W2")
    c = _paper(db, "c", doi="10.1/x")
    d = _paper(db, "d", title="Slicer: auto-sharding", year=2019)
    _oref(db, a, "W2")
    _gref(db, a, "Whatever", doi="10.1/x")
    _gref(db, a, "Slicer: Auto-Sharding", year=2019)
    db.commit()
    st = resolve_refs(db)
    assert _cited(db) == [b, c, d]
    assert (st.by_openalex, st.by_doi, st.by_title, st.unresolved) == (1, 1, 1, 0)


def test_title_tiebreak_by_year(db):
    a = _paper(db, "a")
    _paper(db, "old", title="Caching", year=2005)
    new = _paper(db, "new", title="Caching", year=2019)
    _gref(db, a, "Caching", year=2019)
    _gref(db, a, "Caching", year=None)
    db.commit()
    st = resolve_refs(db)
    assert _cited(db) == [new, None]
    assert st.unresolved == 1


def test_title_key_matches_accents(db):
    a = _paper(db, "a")
    m = _paper(db, "m", title="Müller &amp; caches")
    _gref(db, a, "Muller & caches", year=2020)
    db.commit()
    resolve_refs(db)
    assert _cited(db) == [m]


def test_self_citation_ignored(db):
    a = _paper(db, "a", oa="W1", doi="10.1/s", title="Self")
    _oref(db, a, "W1")
    _gref(db, a, "x", doi="10.1/s")
    _gref(db, a, "Self", year=2020)
    db.commit()
    st = resolve_refs(db)
    assert _cited(db) == [None, None, None]
    assert st.unresolved == 3


def test_resolve_is_incremental(db):
    a = _paper(db, "a")
    b = _paper(db, "b", oa="W2")
    _oref(db, a, "W2")
    db.commit()
    resolve_refs(db)
    c = _paper(db, "c", oa="W3")
    _oref(db, a, "W3")
    db.commit()
    st = resolve_refs(db)
    assert _cited(db) == [b, c]
    assert st.by_openalex == 1


def test_batching_resolves_everything(db):
    a = _paper(db, "a")
    ids = [
        _paper(db, f"p{i}", oa=f"W{i}", doi=f"10.1/{i}", title=f"Paper {i} x")
        for i in range(1000)
    ]
    for i in range(1000):
        _oref(db, a, f"W{i}")
        _gref(db, a, "zzz", doi=f"10.1/{i}")
        _gref(db, a, f"Paper {i} x", year=2020)
    db.commit()
    st = resolve_refs(db, batch=500)
    assert (st.by_openalex, st.by_doi, st.by_title, st.unresolved) == (
        1000,
        1000,
        1000,
        0,
    )
    got = [r[0] for r in db.execute("SELECT cited_paper FROM refs ORDER BY rowid")]
    assert got == [ids[i // 3] for i in range(3000)]


def test_collect_external_threshold(db):
    ps = [_paper(db, f"p{i}") for i in range(3)]
    for p in ps:
        _oref(db, p, "W1")
    for p in ps[:2]:
        _oref(db, p, "W2")
    db.commit()
    calls = []

    def fetch(wid):
        calls.append(wid)
        return {
            "title": "Belady",
            "publication_year": 1966,
            "primary_location": {"source": {"display_name": "IBM Systems Journal"}},
            "doi": "https://doi.org/10.1147/SJ.52.0078",
            "cited_by_count": 900,
            "abstract_inverted_index": {"hello": [0], "world": [1]},
        }

    assert collect_external(db, fetch).added == 1
    assert calls == ["W1"]
    row = db.execute("SELECT * FROM external_works").fetchone()
    assert (row["openalex_id"], row["title"], row["year"], row["venue"]) == (
        "W1",
        "Belady",
        1966,
        "IBM Systems Journal",
    )
    assert (row["doi"], row["cited_by"], row["abstract"]) == (
        "10.1147/sj.52.0078",
        900,
        "hello world",
    )
    assert collect_external(db, fetch).added == 0
    assert calls == ["W1"]


class _Resp:
    def __init__(self, body):
        import io

        self._b = io.BytesIO(json.dumps(body).encode())
        self.headers = {"x-ratelimit-remaining": "5000"}

    def read(self, *a):
        return self._b.read(*a)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _http_error(code, headers=None):
    import urllib.error

    return urllib.error.HTTPError(
        "https://x/?api_key=SECRETKEY", code, "m", headers or {}, None
    )


def _fake_urlopen(monkeypatch, outcomes, urls=None):
    import urllib.request

    it = iter(outcomes)

    def fake(req, timeout):
        if urls is not None:
            urls.append(getattr(req, "full_url", req))
        o = next(it)
        if isinstance(o, BaseException):
            raise o
        return _Resp(o)

    monkeypatch.setattr(urllib.request, "urlopen", fake)


def test_fetch_work_retries_429_then_succeeds(monkeypatch):
    import urllib.error

    from citescout.index.resolve import make_fetch_work

    sleeps = []
    urls = []
    _fake_urlopen(
        monkeypatch,
        [
            _http_error(429, {"Retry-After": "5"}),
            _http_error(503),
            urllib.error.URLError("down"),
            {"id": "https://openalex.org/W1", "title": "T"},
        ],
        urls,
    )
    fetch = make_fetch_work("SECRETKEY", sleep=sleeps.append)
    assert fetch("W1")["title"] == "T"
    assert sleeps == [5, 2, 4]
    assert all("api_key=SECRETKEY" in u and "/works/W1" in u for u in urls)


def test_fetch_work_404_is_none(monkeypatch):
    from citescout.index.resolve import make_fetch_work

    _fake_urlopen(monkeypatch, [_http_error(404)])
    assert make_fetch_work("K", sleep=lambda s: None)("W404") is None


def test_fetch_work_never_leaks_key(monkeypatch):
    from citescout.index.resolve import make_fetch_work

    _fake_urlopen(monkeypatch, [_http_error(403)])
    with pytest.raises(RuntimeError) as ei:
        make_fetch_work("SECRETKEY", sleep=lambda s: None)("W1")
    assert "SECRETKEY" not in str(ei.value) and "403" in str(ei.value)
    assert ei.value.__cause__ is None and ei.value.__suppress_context__
    _fake_urlopen(monkeypatch, [OSError("x")] * 6)
    with pytest.raises(RuntimeError, match="unreachable") as ei:
        make_fetch_work("SECRETKEY", sleep=lambda s: None)("W1")
    assert "SECRETKEY" not in str(ei.value)


def test_collect_external_records_misses(db):
    ps = [_paper(db, f"p{i}") for i in range(3)]
    for p in ps:
        _oref(db, p, "W404")
    db.commit()
    calls = []

    def fetch(wid):
        calls.append(wid)

    assert collect_external(db, fetch).missing == 1
    row = db.execute(
        "SELECT openalex_id, status, tried_at FROM external_misses"
    ).fetchone()
    assert (row[0], row[1]) == ("W404", "notfound") and row[2]
    assert collect_external(db, fetch).missing == 0
    assert calls == ["W404"]


# --- C1: linking USENIX (no-DOI) papers to their OpenAlex works -------------------


def _upaper(db, key, title, year=2016, venue="FAST", oa=None, **cols):
    names = ["dblp_key", "title", "norm_title", "year", "venue_abbr", "openalex_id"]
    vals = [key, title, title_key(title), year, venue, oa]
    for k, v in cols.items():
        names.append(k)
        vals.append(v)
    cur = db.execute(
        f"INSERT INTO papers ({','.join(names)}) VALUES ({','.join('?' * len(vals))})",
        vals,
    )
    return cur.lastrowid


def _row(db, pid):
    return db.execute("SELECT * FROM papers WHERE id=?", (pid,)).fetchone()


def _w(wid, title, year=2016, **kw):
    w = {
        "id": f"https://openalex.org/{wid}",
        "title": title,
        "publication_year": year,
        "publication_date": f"{year}-03-01",
        "cited_by_count": 77,
        "abstract_inverted_index": {"Sharding": [0], "made": [1], "easy": [2]},
        "referenced_works": [],
        "primary_location": {"source": {"display_name": "FAST"}},
    }
    w.update(kw)
    return w


def test_collect_external_links_index_paper_instead_of_inserting(db):
    from citescout.index.resolve import collect_external

    slicer = _upaper(db, "slicer", "Slicer: Auto-Sharding for Datacenter Applications")
    citers = [_paper(db, f"c{i}") for i in range(3)]
    for c in citers:
        _oref(db, c, "W5")
    _oref(db, slicer, "W5")  # a self-reference must stay unresolved
    db.commit()

    def fetch(wid):
        return _w(
            wid,
            "Slicer: auto-sharding for datacenter applications",
            year=2017,
            referenced_works=["https://openalex.org/W77"],
        )

    st = collect_external(db, fetch)
    assert (st.added, st.linked) == (0, 1)
    assert db.execute("SELECT count(*) FROM external_works").fetchone()[0] == 0
    r = _row(db, slicer)
    assert (r["openalex_id"], r["cited_by"], r["pub_date"]) == ("W5", 77, "2017-03-01")
    assert (r["abstract"], r["abstract_src"]) == ("Sharding made easy", "openalex")
    got = dict(
        db.execute("SELECT citing, cited_paper FROM refs WHERE cited_openalex='W5'")
    )
    assert got == {
        citers[0]: slicer,
        citers[1]: slicer,
        citers[2]: slicer,
        slicer: None,
    }
    assert db.execute(
        "SELECT cited_openalex, src FROM refs WHERE citing=? AND cited_openalex='W77'",
        (slicer,),
    ).fetchone()[:] == ("W77", "openalex")
    assert r["refs_status"] == "openalex"


def test_collect_external_link_keeps_existing_fields(db):
    from citescout.index.resolve import collect_external

    p = _upaper(
        db,
        "p",
        "Caching at scale",
        cited_by=5,
        pub_date="2016-02-22",
        abstract="Kept.",
        abstract_src="usenix",
        refs_status="grobid",
    )
    for c in [_paper(db, f"c{i}") for i in range(3)]:
        _oref(db, c, "W6")
    db.commit()
    st = collect_external(
        db,
        lambda wid: _w(
            wid, "Caching at Scale", referenced_works=["https://openalex.org/W1"]
        ),
    )
    assert st.linked == 1
    r = _row(db, p)
    assert (r["openalex_id"], r["cited_by"], r["pub_date"]) == ("W6", 5, "2016-02-22")
    assert (r["abstract"], r["abstract_src"]) == ("Kept.", "usenix")
    assert r["refs_status"] == "grobid,openalex"


def test_collect_external_no_link_when_ambiguous_or_year_far(db):
    from citescout.index.resolve import collect_external

    _upaper(db, "a", "Same Title", year=2016)
    _upaper(db, "b", "Same Title", year=2016, venue="OSDI")
    _upaper(db, "c", "Far Title", year=2010)
    _upaper(db, "d", "Linked Already", oa="W0")
    for c in [_paper(db, f"c{i}") for i in range(3)]:
        _oref(db, c, "W1")
        _oref(db, c, "W2")
        _oref(db, c, "W3")
    db.commit()
    titles = {"W1": "Same title", "W2": "Far title", "W3": "Linked already"}
    st = collect_external(db, lambda wid: _w(wid, titles[wid], year=2016))
    assert (st.added, st.linked) == (3, 0)
    assert (
        db.execute(
            "SELECT count(*) FROM papers WHERE openalex_id IS NOT NULL"
        ).fetchone()[0]
        == 1
    )


def test_link_external_to_index(db):
    from citescout.index.resolve import link_external_to_index

    p = _upaper(db, "p", "Flash Storage Done Right", year=2015)
    c = _paper(db, "c")
    _oref(db, c, "W8")
    _oref(db, c, "W9")
    db.execute(
        "INSERT INTO external_works (openalex_id, title, year, cited_by, abstract)"
        " VALUES ('W8', 'Flash storage done right', 2015, 40, 'Abs.'),"
        " ('W9', 'Belady', 1966, 900, NULL)"
    )
    db.commit()
    assert link_external_to_index(db) == 1
    assert [r[0] for r in db.execute("SELECT openalex_id FROM external_works")] == [
        "W9"
    ]
    r = _row(db, p)
    assert (r["openalex_id"], r["cited_by"], r["abstract"], r["abstract_src"]) == (
        "W8",
        40,
        "Abs.",
        "openalex",
    )
    assert (
        db.execute("SELECT cited_paper FROM refs WHERE cited_openalex='W8'").fetchone()[
            0
        ]
        == p
    )
    assert link_external_to_index(db) == 0


class _Pages:
    """Fake OpenAlex list endpoint: sources search + cursor-paged works."""

    def __init__(self, sources, pages, remaining=5000):
        self.sources = sources
        self.pages = pages  # filter -> list of pages (lists of works)
        self.remaining = remaining
        self.calls = []

    def __call__(self, path, params):
        self.calls.append((path, dict(params)))
        if path == "sources":
            return {"results": self.sources.get(params["search"], [])}, self.remaining
        assert path == "works"
        assert params["per-page"] == "200"
        for f in ("id", "title", "referenced_works", "abstract_inverted_index"):
            assert f in params["select"]
        pages = self.pages[params["filter"]]
        i = 0 if params["cursor"] == "*" else int(params["cursor"])
        nxt = str(i + 1) if i + 1 < len(pages) else None
        return {"results": pages[i], "meta": {"next_cursor": nxt}}, self.remaining


def test_link_openalex_by_source(db):
    from citescout.index.resolve import link_openalex_by_source

    a = _upaper(db, "a", "Alpha Store", year=2018)
    b = _upaper(db, "b", "Beta Cache", year=2019)
    o = _upaper(db, "o", "Beta Cache", year=2019, venue="OSDI")
    d = _upaper(db, "d", "Has DOI", year=2019, oa="W30")
    c = _paper(db, "c")
    _oref(db, c, "W10")
    db.commit()
    src = {
        "File and Storage Technologies": [
            {
                "id": "https://openalex.org/S1",
                "display_name": "File and Storage Technologies",
            },
            {"id": "https://openalex.org/S7", "display_name": "Journal of Plants"},
        ]
    }
    pages = {
        "primary_location.source.id:S1": [
            [
                _w(
                    "W10",
                    "Alpha store",
                    2018,
                    referenced_works=["https://openalex.org/W99"],
                )
            ],
            [
                _w("W20", "Beta cache", 2018),
                _w("W30", "Has DOI", 2019),
                _w("W40", "Unknown", 2019),
            ],
        ]
    }
    fake = _Pages(src, pages)
    st = link_openalex_by_source(db, fake, venues=["FAST"])
    assert (st.works, st.linked, st.refs) == (4, 2, 1)
    assert not st.stopped_for_budget
    assert _row(db, a)["openalex_id"] == "W10"
    assert _row(db, b)["openalex_id"] == "W20"
    assert _row(db, o)["openalex_id"] is None  # other venue untouched
    assert _row(db, d)["openalex_id"] == "W30"
    assert _row(db, a)["refs_status"] == "openalex"
    assert (
        db.execute(
            "SELECT cited_paper FROM refs WHERE citing=? AND cited_openalex='W10'", (c,)
        ).fetchone()[0]
        == a
    )
    assert (
        db.execute(
            "SELECT count(*) FROM refs WHERE citing=? AND cited_openalex='W99' AND src='openalex'",
            (a,),
        ).fetchone()[0]
        == 1
    )
    assert [c[0] for c in fake.calls] == ["sources", "works", "works"]
    assert fake.calls[1][1]["cursor"] == "*"


def test_link_openalex_by_source_override_and_budget(db):
    from citescout.index.resolve import link_openalex_by_source

    _upaper(db, "a", "Alpha Store", year=2018, venue="OSDI")
    db.commit()
    pages = {
        "primary_location.source.id:S5|S6": [
            [_w("W10", "Alpha store", 2018)],
            [_w("W20", "Never fetched", 2018)],
        ]
    }
    fake = _Pages({}, pages, remaining=250)
    st = link_openalex_by_source(
        db, fake, venues=["OSDI", "FAST"], source_ids={"OSDI": ["S5", "S6"]}
    )
    assert st.stopped_for_budget and st.linked == 1
    assert [c[0] for c in fake.calls] == ["works"]


def test_link_openalex_by_source_no_matching_source(db):
    from citescout.index.resolve import link_openalex_by_source

    fake = _Pages(
        {"File and Storage Technologies": [{"id": "S7", "display_name": "Plants"}]}, {}
    )
    st = link_openalex_by_source(db, fake, venues=["FAST"])
    assert st.linked == 0 and st.unmatched_venues == ["FAST"]


def test_openalex_page_fetcher_url_and_key(monkeypatch):
    from citescout.index.enrich_openalex import openalex_page_fetcher

    urls = []
    _fake_urlopen(monkeypatch, [{"results": [1]}, _http_error(403)], urls)
    get = openalex_page_fetcher("SECRETKEY", sleep=lambda s: None)
    body, rem = get("works", {"filter": "primary_location.source.id:S1", "cursor": "*"})
    assert body == {"results": [1]} and rem == 5000
    assert urls[0].startswith("https://api.openalex.org/works?")
    assert "api_key=SECRETKEY" in urls[0] and "cursor=%2A" in urls[0]
    with pytest.raises(RuntimeError) as ei:
        get("sources", {"search": "x"})
    assert "SECRETKEY" not in str(ei.value)


# --- Task 1b: batched external-work fetching ---------------------------------------


def _cited_ids(db, ids, citers=3):
    ps = [_paper(db, f"bc{i}") for i in range(citers)]
    for wid in ids:
        for p in ps:
            _oref(db, p, wid)
    db.commit()


def _fake_batch(calls, credits=None, skip=(), titles=None):
    def fetch(ids):
        calls.append(list(ids))
        works = [
            _w(i, (titles or {}).get(i, f"Title {i}")) for i in ids if i not in skip
        ]
        return works, credits(len(calls)) if callable(credits) else credits

    return fetch


def test_collect_external_batched_inserts_and_links(db):
    slicer = _upaper(db, "slicer", "Slicer: Auto-Sharding for Datacenter Applications")
    ids = [f"W{i:04d}" for i in range(250)]
    _cited_ids(db, ids)
    calls = []
    fetch = _fake_batch(
        calls, titles={"W0007": "Slicer: auto-sharding for datacenter applications"}
    )
    st = collect_external(db, fetch_batch=fetch)
    assert [len(c) for c in calls] == [100, 100, 50]
    assert (st.added, st.linked, st.missing) == (249, 1, 0)
    assert not st.stopped_for_budget
    assert _row(db, slicer)["openalex_id"] == "W0007"
    assert db.execute("SELECT count(*) FROM external_works").fetchone()[0] == 249
    assert (
        db.execute(
            "SELECT count(*) FROM external_works WHERE openalex_id='W0007'"
        ).fetchone()[0]
        == 0
    )


def test_batch_missing_ids_recorded_as_misses(db):
    _cited_ids(db, ["W1", "W2", "W3"])
    calls = []
    st = collect_external(db, fetch_batch=_fake_batch(calls, skip={"W2"}))
    assert (st.added, st.missing) == (2, 1)
    assert db.execute("SELECT openalex_id, status FROM external_misses").fetchall()[0][
        :
    ] == ("W2", "notfound")
    assert collect_external(db, fetch_batch=_fake_batch(calls)).missing == 0
    assert len(calls) == 1  # nothing left to fetch the second time


def test_batch_stops_below_budget(db):
    _cited_ids(db, [f"W{i:04d}" for i in range(250)])
    calls = []
    st = collect_external(
        db,
        fetch_batch=_fake_batch(calls, credits=lambda n: 1000 if n == 1 else 299),
        stop_below=300,
    )
    assert len(calls) == 2 and st.stopped_for_budget
    assert st.added == 200  # both fetched batches were committed


def test_make_fetch_works_url_bound_and_key_not_in_errors(monkeypatch):
    from citescout.index.resolve import make_fetch_works

    ids = [f"W{'9' * 90}{i:04d}" for i in range(150)]
    urls = []
    outcomes = iter(
        [{"results": [{"id": f"https://openalex.org/{i}"} for i in ids[:70]]}]
        + [{"results": [{"id": f"https://openalex.org/{i}"} for i in ids[70:100]]}]
        + [{"results": []}] * 5
    )
    import urllib.request

    def fake(req, timeout):
        urls.append(req.full_url)
        return _Resp(next(outcomes))

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    works, credits = make_fetch_works("SECRETKEY", sleep=lambda s: None)(ids[:100])
    assert len(works) == 100 and credits == 5000
    assert len(urls) >= 2 and all(len(u.encode()) <= 7500 + 64 for u in urls)
    assert all("api_key=SECRETKEY" in u and "openalex_id%3A" in u for u in urls)
    assert all("per-page=100" in u for u in urls)

    _fake_urlopen(monkeypatch, [_http_error(403)])
    with pytest.raises(RuntimeError) as ei:
        make_fetch_works("SECRETKEY", sleep=lambda s: None)(ids[:2])
    assert "SECRETKEY" not in str(ei.value) and "403" in str(ei.value)


def test_batch_request_failure_keeps_earlier_chunk_and_no_misses(db, tmp_path):
    ids = [f"W{i:04d}" for i in range(150)]
    _cited_ids(db, ids)
    calls = []

    def fetch(chunk):
        calls.append(list(chunk))
        if len(calls) == 2:
            raise RuntimeError("OpenAlex HTTP 500")
        return [_w(i, f"Title {i}") for i in chunk], 5000

    with pytest.raises(RuntimeError):
        collect_external(db, fetch_batch=fetch)
    fresh = connect(tmp_path / "i.sqlite")
    assert fresh.execute("SELECT count(*) FROM external_misses").fetchone()[0] == 0
    stored = {r[0] for r in fresh.execute("SELECT openalex_id FROM external_works")}
    assert stored == set(calls[0]) and len(stored) == 100
    assert not stored & set(calls[1])


def test_s2_references_resolve_by_arxiv_then_title(db):
    a = _paper(db, "a")
    t = _paper(db, "t", title="Attention Is All You Need", year=2017)
    x = _paper(db, "x", title="Some Other Title", year=2021)
    db.execute("UPDATE papers SET arxiv_id='2101.00001' WHERE id=?", (x,))
    for info in (
        {"title": "attention is all you need", "year": 2017},
        {"title": "A Title S2 Spells Differently", "year": 2021, "arxiv": "2101.00001"},
    ):
        db.execute(
            "INSERT INTO refs (citing, cited_text, src) VALUES (?,?,'s2')",
            (a, json.dumps(info)),
        )
    db.commit()
    st = resolve_refs(db)
    assert _cited(db) == [t, x]
    assert st.by_title == 2
