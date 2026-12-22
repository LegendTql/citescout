import http.client
import io
import json
import urllib.error
import urllib.parse

import pytest

from citescout.index import enrich_openalex as eo
from citescout.index.db import connect
from citescout.index.enrich_openalex import (
    abstract_from_index,
    enrich_openalex,
    openalex_fetcher,
)


def _add(
    db,
    key,
    doi,
    *,
    tier="A",
    area="arch",
    main=1,
    non_paper=0,
    oa=None,
    abstract=None,
    src=None,
    track=None,
    venue=None,
):
    db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title, doi, ccf_tier, area, main_track, non_paper,"
        " oa_status, abstract, abstract_src, year, tier, venue_abbr)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,2020,?,?)",
        (
            key,
            key,
            key,
            doi,
            tier,
            area,
            main,
            non_paper,
            oa,
            abstract,
            src,
            track,
            venue,
        ),
    )
    db.commit()
    return db.execute("SELECT id FROM papers WHERE dblp_key=?", (key,)).fetchone()[0]


def _work(doi, **kw):
    w = {
        "id": "https://openalex.org/W1",
        "doi": f"https://doi.org/{doi}",
        "cited_by_count": 12,
        "publication_date": "2020-01-01",
        "referenced_works": [],
        "abstract_inverted_index": None,
    }
    w.update(kw)
    return w


@pytest.fixture
def db(tmp_path):
    return connect(tmp_path / "i.sqlite")


def test_abstract_from_index():
    assert abstract_from_index({"hello": [0], "world": [1, 2]}) == "hello world world"
    assert abstract_from_index(None) is None
    assert abstract_from_index({}) is None


def test_enrich_fills_fields(db):
    a = _add(db, "a", "10.1/a")
    b = _add(db, "b", "10.1/b")
    refs = [f"https://openalex.org/W{i}" for i in range(10, 13)]

    def fetch(dois):
        return [
            _work(
                "10.1/a",
                abstract_inverted_index={"An": [0], "abstract": [1]},
                referenced_works=refs,
            )
        ], 5000

    stats = enrich_openalex(db, fetch, ["A"], ["arch"])
    row = db.execute("SELECT * FROM papers WHERE id=?", (a,)).fetchone()
    assert row["abstract"] == "An abstract" and row["abstract_src"] == "openalex"
    assert (
        row["cited_by"] == 12
        and row["oa_status"] == "ok"
        and row["openalex_id"] == "W1"
    )
    assert row["refs_status"] == "openalex"
    rows = db.execute(
        "SELECT cited_openalex, src FROM refs WHERE citing=?", (a,)
    ).fetchall()
    assert sorted(r[0] for r in rows) == ["W10", "W11", "W12"] and {
        r[1] for r in rows
    } == {"openalex"}
    assert (
        db.execute("SELECT oa_status FROM papers WHERE id=?", (b,)).fetchone()[0]
        == "notfound"
    )
    assert (stats.done, stats.abstracts, stats.refs, stats.stopped_for_budget) == (
        2,
        1,
        1,
        False,
    )


def test_existing_abstract_not_overwritten(db):
    a = _add(db, "a", "10.1/a", abstract="Original", src="usenix")
    fetch = lambda dois: ([_work("10.1/a", abstract_inverted_index={"New": [0]})], 5000)
    enrich_openalex(db, fetch, ["A"], ["arch"])
    row = db.execute(
        "SELECT abstract, abstract_src, oa_status FROM papers WHERE id=?", (a,)
    ).fetchone()
    assert tuple(row) == ("Original", "usenix", "ok")


def test_stops_below_budget(db):
    for i in range(600):
        _add(db, f"p{i}", f"10.1/{i}")
    calls = []

    def fetch(dois):
        calls.append(dois)
        return [], 250

    stats = enrich_openalex(db, fetch, ["A"], ["arch"], workers=1)
    assert stats.stopped_for_budget is True
    assert 0 < len(calls) < 6 and all(len(c) <= 100 for c in calls)


def test_skips_already_done_and_filters(db):
    _add(db, "ok", "10.1/ok")
    _add(db, "done", "10.1/done", oa="ok")
    _add(db, "workshop", "10.1/ws", main=0)
    _add(db, "nonpaper", "10.1/np", non_paper=1)
    _add(db, "pipe", "10.1/a|b")
    _add(db, "comma", "10.1/a,b")
    _add(db, "nodoi", None)
    _add(db, "tierC", "10.1/c", tier="C")
    _add(db, "areaX", "10.1/x", area="ai")
    seen = []

    def fetch(dois):
        seen.extend(dois)
        return [], None

    enrich_openalex(db, fetch, ["A", "B"], ["arch"])
    assert seen == ["10.1/ok"]


def test_limit_and_order(db):
    _add(db, "b", "10.1/b", tier="B")
    _add(db, "a", "10.1/a", tier="A")
    seen = []
    enrich_openalex(
        db, lambda d: (seen.extend(d) or [], None), ["A", "B"], ["arch"], limit=1
    )
    assert seen == ["10.1/a"]


class _Resp:
    def __init__(self, body, remaining="4000"):
        self._b = io.BytesIO(json.dumps(body).encode())
        self.headers = {"x-ratelimit-remaining": remaining}

    def read(self, *a):
        return self._b.read(*a)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _http_error(code, headers=None):
    return urllib.error.HTTPError(
        "https://x/?api_key=SECRET", code, "m", headers or {}, None
    )


def test_fetcher_parses_and_builds_url(monkeypatch):
    urls = []

    def fake(req, timeout):
        urls.append(req.full_url)
        return _Resp({"results": [{"id": "W"}]})

    monkeypatch.setattr(eo.urllib.request, "urlopen", fake)
    works, rem = openalex_fetcher("KEY", sleep=lambda s: None)(["10.1/a", "10.1/b"])
    assert works == [{"id": "W"}] and rem == 4000
    assert (
        "per-page=100" in urls[0] and "api_key=KEY" in urls[0] and "select=" in urls[0]
    )
    assert "10.1%2Fa%7C10.1%2Fb" in urls[0]


def test_fetcher_never_leaks_key(monkeypatch):
    def fake(req, timeout):
        assert "SECRETKEY" in req.full_url
        raise _http_error(403)

    monkeypatch.setattr(eo.urllib.request, "urlopen", fake)
    with pytest.raises(RuntimeError) as ei:
        openalex_fetcher("SECRETKEY", sleep=lambda s: None)(["10.1/a"])
    assert "SECRETKEY" not in str(ei.value) and "403" in str(ei.value)
    assert ei.value.__cause__ is None and ei.value.__suppress_context__


def test_fetcher_retries_transient_then_succeeds(monkeypatch):
    errs = iter(
        [
            http.client.IncompleteRead(b"x"),
            urllib.error.URLError("boom"),
            _http_error(503),
            json.JSONDecodeError("m", "d", 0),
            TimeoutError(),
        ]
    )
    sleeps = []

    def fake(req, timeout):
        e = next(errs, None)
        if e:
            raise e
        return _Resp({"results": []})

    monkeypatch.setattr(eo.urllib.request, "urlopen", fake)
    assert openalex_fetcher("K", sleep=sleeps.append)(["d"]) == ([], 4000)
    assert sleeps == [1, 2, 4, 8, 16]


def test_fetcher_gives_up_after_six_attempts(monkeypatch):
    n = []

    def fake(req, timeout):
        n.append(1)
        raise OSError("down")

    monkeypatch.setattr(eo.urllib.request, "urlopen", fake)
    with pytest.raises(RuntimeError, match="unreachable"):
        openalex_fetcher("K", sleep=lambda s: None)(["d"])
    assert len(n) == 6


def test_fetcher_honors_retry_after_on_429(monkeypatch):
    errs = iter([_http_error(429, {"Retry-After": "7"})])
    sleeps = []

    def fake(req, timeout):
        e = next(errs, None)
        if e:
            raise e
        return _Resp({"results": []})

    monkeypatch.setattr(eo.urllib.request, "urlopen", fake)
    openalex_fetcher("K", sleep=sleeps.append)(["d"])
    assert sleeps == [7]


def _http400(body: bytes):
    return urllib.error.HTTPError(
        "https://x/?api_key=SECRET", 400, "m", {}, io.BytesIO(body)
    )


def test_fetcher_other_400_raises_immediately(monkeypatch):
    n = []

    def fake(req, timeout):
        n.append(1)
        raise _http400(b"bad filter")

    monkeypatch.setattr(eo.urllib.request, "urlopen", fake)
    with pytest.raises(RuntimeError, match="OpenAlex HTTP 400") as ei:
        openalex_fetcher("SECRET", sleep=lambda s: None)(["a", "b"])
    assert len(n) == 1 and "SECRET" not in str(ei.value)


def test_fetcher_splits_batch_on_url_too_long(monkeypatch):
    sizes = []

    def fake(req, timeout):
        dois = (
            urllib.parse.unquote(req.full_url)
            .split("filter=doi:")[1]
            .split("&")[0]
            .split("|")
        )
        sizes.append(len(dois))
        if len(dois) > 2:
            raise _http400(b"Request URL too long, over the 8190-byte limit")
        return _Resp(
            {"results": [{"doi": d} for d in dois]}, remaining=str(1000 + len(dois))
        )

    monkeypatch.setattr(eo.urllib.request, "urlopen", fake)
    works, rem = openalex_fetcher("K", sleep=lambda s: None)(["a", "b", "c", "d"])
    assert [w["doi"] for w in works] == ["a", "b", "c", "d"]
    assert sizes == [4, 2, 2] and rem == 1002


def test_pack_batches_bounds_url_length():
    rows = [(i, "10.1234/" + "x" * 200 + str(i)) for i in range(120)]
    batches = eo.pack_batches(rows)
    assert len(batches) > 1 and [r for b in batches for r in b] == rows
    for b in batches:
        assert len(b) <= 100
        assert len(eo.build_url([d for _, d in b], "k" * 64)) <= 7500
    short = eo.pack_batches([(i, f"10.1/{i}") for i in range(250)])
    assert [len(b) for b in short] == [100, 100, 50]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Wed, 21 Oct 2026 07:28:00 GMT", 10),
        ("99999", 120),
        ("", 10),
        ("3.5", 3.5),
        ("-4", 0),
    ],
)
def test_fetcher_retry_after_http_date_and_cap(monkeypatch, value, expected):
    errs = iter([_http_error(429, {"Retry-After": value})])
    sleeps = []

    def fake(req, timeout):
        e = next(errs, None)
        if e:
            raise e
        return _Resp({"results": []})

    monkeypatch.setattr(eo.urllib.request, "urlopen", fake)
    openalex_fetcher("K", sleep=sleeps.append)(["d"])
    assert sleeps == [expected]


def test_retry_after_seconds():
    assert eo.retry_after_seconds(None) == 10
    assert eo.retry_after_seconds("7") == 7
    assert eo.retry_after_seconds("Fri, 31 Dec 1999 23:59:59 GMT") == 10
    assert eo.retry_after_seconds("500") == 120


def _fetch_all(seen):
    def fetch(dois):
        seen.extend(dois)
        return [_work(d) for d in dois], 10_000

    return fetch


def test_enrich_includes_workshop_rows(db):
    _add(
        db, "w", "10.1/w", tier=None, area=None, main=0, track="workshop", venue="HotOS"
    )
    _add(db, "c", "10.1/c", main=1, track="ccf")
    seen = []
    enrich_openalex(db, _fetch_all(seen), ["A"], ["arch"], venues=["HotOS"])
    assert seen == ["10.1/w"]
    assert (
        db.execute("SELECT oa_status FROM papers WHERE dblp_key='w'").fetchone()[0]
        == "ok"
    )


def test_enrich_skips_preprints(db):
    _add(db, "p", "10.1/p", main=0, track="preprint", venue="arXiv")
    seen = []
    enrich_openalex(db, _fetch_all(seen), ["A"], ["arch"])
    enrich_openalex(db, _fetch_all(seen), ["A"], ["arch"], venues=["arXiv"])
    assert seen == []


def test_enrich_venues_filter(db):
    _add(db, "a", "10.1/a", main=1, track="ccf", venue="SIGMOD")
    _add(db, "b", "10.1/b", main=1, track="ccf", venue="ISCA")
    _add(
        db,
        "h",
        "10.1/h",
        tier=None,
        area=None,
        main=0,
        track="workshop",
        venue="HotStorage",
    )
    seen = []
    enrich_openalex(
        db, _fetch_all(seen), ["A"], ["arch"], venues=["SIGMOD", "HotStorage"]
    )
    assert sorted(seen) == ["10.1/a", "10.1/h"]


def test_workshop_rows_excluded_without_venues(db):
    _add(
        db,
        "w",
        "10.1/w",
        tier=None,
        area="arch",
        main=0,
        track="workshop",
        venue="HotOS",
    )
    _add(db, "c", "10.1/c", main=1, track="ccf", venue="OSDI")
    seen = []
    enrich_openalex(db, _fetch_all(seen), ["A", "B", "C"], ["arch"])
    assert seen == ["10.1/c"]


def test_pacm_row_selected_by_venues_despite_tier_and_area(db):
    # a SIGMOD (PACMMOD) row is tier A, area db: outside --tiers C --areas arch
    _add(db, "m", "10.1/m", tier="A", area="db", main=1, track="ccf", venue="SIGMOD")
    seen = []
    enrich_openalex(db, _fetch_all(seen), ["C"], ["arch"])
    assert seen == []
    enrich_openalex(db, _fetch_all(seen), ["C"], ["arch"], venues=["SIGMOD"])
    assert seen == ["10.1/m"]


def test_limited_venues_run_takes_ccf_rows_before_workshops(db):
    _add(db, "w", "10.1/w", tier=None, area=None, main=0, track="workshop",
         venue="HotStorage")  # fmt: skip
    _add(db, "m", "10.1/m", tier="A", area="db", main=1, track="ccf", venue="SIGMOD")
    seen = []
    enrich_openalex(
        db, _fetch_all(seen), ["A"], ["arch"], limit=1, venues=["HotStorage", "SIGMOD"]
    )
    assert seen == ["10.1/m"]


def test_open_access_pdf_link_is_kept_without_overwriting(db):
    from citescout.index.enrich_openalex import oa_pdf_link

    a = _add(db, "a", "10.1/a")
    b = _add(db, "b", "10.1/b")
    db.execute("UPDATE papers SET pdf_url='mine.pdf' WHERE id=?", (b,))
    db.commit()

    def fetch(dois):
        loc = {"best_oa_location": {"pdf_url": "https://x.org/a.pdf"}}
        return [_work("10.1/a", **loc), _work("10.1/b", **loc)], 5000

    stats = enrich_openalex(db, fetch, ["A"], ["arch"])
    urls = dict(db.execute("SELECT id, pdf_url FROM papers").fetchall())
    assert urls[a] == "https://x.org/a.pdf" and urls[b] == "mine.pdf"
    assert stats.links == 2
    assert oa_pdf_link({"best_oa_location": None}) is None
    assert oa_pdf_link({"best_oa_location": {"pdf_url": "ftp://x"}}) is None
