import itertools

import pytest

from citescout.index.db import connect
from citescout.index.enrich_s2 import enrich_s2_titles


def _add(db, key, title, *, cited=None, doi=None, venue="OSDI", year=2020, ee=None):
    db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title, doi, ee, venue_abbr, year, cited_by,"
        " main_track, non_paper) VALUES (?,?,?,?,?,?,?,?,1,0)",
        (
            key,
            title,
            title.lower(),
            doi,
            ee if ee is not None else '["https://www.usenix.org/x"]',
            venue,
            year,
            cited,
        ),
    )
    db.commit()


def _hit(title, key=None, pid="abc", cites=7):
    return {
        "data": [
            {
                "paperId": pid,
                "title": title,
                "citationCount": cites,
                "externalIds": {"DBLP": key} if key else {},
            }
        ]
    }


class Clock:
    def __init__(self):
        self.t = 0.0
        self.sleeps = []

    def now(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


@pytest.fixture
def db(tmp_path):
    return connect(tmp_path / "i.sqlite")


def _run(db, get, **kw):
    c = Clock()
    stats = enrich_s2_titles(db, get, sleep=c.sleep, clock=c.now, **kw)
    return stats, c


def _row(db, key):
    return db.execute(
        "SELECT s2_id, s2_status, cited_by FROM papers WHERE dblp_key=?", (key,)
    ).fetchone()


def test_match_by_dblp_key_and_title(db):
    _add(db, "conf/a/1", "Paper One: A Study")
    _add(db, "conf/a/2", "Second Paper")

    def get(path, params):
        assert path == "/paper/search/match"
        if "One" in params["query"]:
            return 200, _hit("Different Title Entirely", key="conf/a/1", pid="p1"), {}
        return 200, _hit("Second  Paper!", pid="p2", cites=3), {}

    _run(db, get)
    assert tuple(_row(db, "conf/a/1")) == ("p1", "ok", 7)
    assert tuple(_row(db, "conf/a/2")) == ("p2", "ok", 3)


def test_title_mismatch_is_nomatch(db):
    _add(db, "k1", "Real Title")
    _add(db, "k2", "Gone")

    def get(path, params):
        if params["query"] == "Gone":
            return 404, None, {}
        return 200, _hit("Other Title", key="other/key"), {}

    _run(db, get)
    assert tuple(_row(db, "k1")) == (None, "nomatch", None)
    assert tuple(_row(db, "k2")) == (None, "nomatch", None)


def test_min_interval_between_requests(db):
    for i in range(3):
        _add(db, f"k{i}", f"Title {i}")
    times = []
    c = Clock()

    def get(path, params):
        times.append(c.now())
        return 200, _hit(params["query"], pid="x"), {}

    enrich_s2_titles(db, get, sleep=c.sleep, clock=c.now)
    assert len(times) == 3
    assert all(b - a >= 1.1 for a, b in itertools.pairwise(times))


def test_429_storm_backs_off_then_succeeds(db):
    _add(db, "k1", "Title One")
    calls = []

    def get(path, params):
        calls.append(1)
        if len(calls) <= 5:
            return 429, None, {}
        return 200, _hit("Title One", pid="z"), {}

    _, c = _run(db, get)
    assert c.sleeps == [2, 4, 8, 16, 32]
    assert _row(db, "k1")["s2_status"] == "ok"


def test_network_error_and_retry_after(db):
    _add(db, "k1", "Title One")
    seq = iter([(0, None, {}), (429, None, {"Retry-After": "7"})])

    def get(path, params):
        return next(seq, None) or (200, _hit("Title One", pid="z"), {})

    _, c = _run(db, get)
    assert c.sleeps == [2, 7]
    assert _row(db, "k1")["s2_status"] == "ok"


def test_existing_cited_by_kept(db):
    _add(db, "k1", "Title One", cited=99)
    _run(db, lambda p, q: (200, _hit("Title One", pid="z", cites=5), {}))
    assert tuple(_row(db, "k1")) == ("z", "ok", 99)


def test_scope_and_order(db):
    _add(db, "has_doi", "A", doi="10.1/x")
    _add(db, "no_usenix", "B", ee='["https://doi.org/x"]', venue="SOSP")
    _add(db, "sec", "C", venue="USENIX Security", year=2022)
    _add(db, "fast", "D", venue="FAST", year=2019)
    _add(db, "osdi_new", "E", year=2023)
    _add(db, "osdi_old", "F", year=2018)
    seen = []

    def get(path, params):
        seen.append(params["query"])
        return 404, None, {}

    _run(db, get)
    assert seen == ["D", "E", "F", "C"]
    seen.clear()
    _add(db, "other", "G", ee="[]", venue="SOSP", year=2024)
    _run(db, get, usenix_only=False)
    assert seen == ["G", "B"]  # year desc; has_doi never


def test_limit(db):
    for i in range(3):
        _add(db, f"k{i}", f"T{i}")
    stats, _ = _run(db, lambda p, q: (404, None, {}), limit=2)
    assert stats.done == 2


def test_400_marks_error_and_continues(db):
    _add(db, "k1", "Bad Query", year=2021)
    _add(db, "k2", "Good One", year=2020)

    def get(path, params):
        if params["query"] == "Bad Query":
            return 400, None, {}
        return 200, _hit("Good One", pid="g"), {}

    _run(db, get)
    assert _row(db, "k1")["s2_status"] == "error"
    assert tuple(_row(db, "k2")) == ("g", "ok", 7)


@pytest.mark.parametrize("code", [401, 403])
def test_auth_error_raises_and_leaves_paper_unmarked(db, code):
    _add(db, "k1", "Title One")
    with pytest.raises(RuntimeError, match=f"HTTP {code}"):
        _run(db, lambda p, q: (code, None, {}))
    assert _row(db, "k1")["s2_status"] is None
