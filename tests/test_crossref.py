import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx

from citescout.cache import Cache
from citescout.http import HttpClient
from citescout.sources.base import SourceError
from citescout.sources.crossref import Crossref

FIX = Path(__file__).parent / "fixtures"
BASE = "https://api.crossref.org"


def work():
    return json.loads((FIX / "crossref_work.json").read_text())["message"]


def make(tmp_path, email=None):
    return HttpClient(
        Cache(tmp_path / "c.db"),
        email,
        min_interval={"api.crossref.org": 0.0},
        max_retries=0,
    )


@pytest.fixture
async def http(tmp_path):
    h = make(tmp_path)
    yield h
    await h.aclose()


@respx.mock
async def test_crossref_by_doi_maps_fields(http):
    respx.get(f"{BASE}/works/10.1145/146941.146943").mock(
        return_value=httpx.Response(200, json={"message": work()})
    )
    p = await Crossref(http).by_doi("10.1145/146941.146943")
    assert p.title == "The design and implementation of a log-structured file system"
    assert p.authors == ["Mendel Rosenblum", "John K. Ousterhout"]
    assert p.year == 1992
    assert p.venue == "ACM Transactions on Computer Systems"
    assert p.venue_kind == "journal"
    assert p.doi == "10.1145/146941.146943"
    assert p.citation_count == 957
    assert "<" not in p.abstract and p.abstract.startswith(
        "This paper presents a new technique"
    )
    assert "log-structured file system" in p.abstract
    assert "crossref" in p.found_by


@respx.mock
async def test_crossref_404_returns_none(http):
    respx.get(f"{BASE}/works/10.1/nope").mock(return_value=httpx.Response(404))
    assert await Crossref(http).by_doi("10.1/nope") is None


@respx.mock
async def test_crossref_other_errors_propagate(http):
    respx.get(f"{BASE}/works/10.1/x").mock(return_value=httpx.Response(500))
    with pytest.raises(SourceError):
        await Crossref(http).by_doi("10.1/x")


@respx.mock
async def test_crossref_doi_is_percent_encoded_keeping_slash(http):
    route = respx.get(url__regex=r"https://api\.crossref\.org/works/.*").mock(
        return_value=httpx.Response(200, json={"message": work()})
    )
    await Crossref(http).by_doi("10.1002/(SICI)1097?a#b;c/d")
    assert route.calls[0].request.url.raw_path.split(b"?")[0] == (
        b"/works/10.1002/%28SICI%291097%3Fa%23b%3Bc/d"
    )


@respx.mock
async def test_crossref_venue_kinds_and_year_fallback(http):
    items = []
    for t in (
        "proceedings-article",
        "journal-article",
        "posted-content",
        "book-chapter",
    ):
        w = work()
        w["type"] = t
        w["title"] = [t]
        items.append(w)
    w = items[0]
    del w["issued"]
    w["published-online"] = {"date-parts": [[2001]]}
    del w["published-print"]
    route = respx.get(f"{BASE}/works").mock(
        return_value=httpx.Response(200, json={"message": {"items": items}})
    )
    ps = await Crossref(http).search_title("x", limit=4)
    # M9: unknown types (book-chapter outside proceedings) have no venue kind
    assert [p.venue_kind for p in ps] == ["conference", "journal", "preprint", None]
    assert ps[0].year == 2001
    q = {
        k: v[0]
        for k, v in parse_qs(urlparse(str(route.calls[0].request.url)).query).items()
    }
    assert q["query.bibliographic"] == "x" and q["rows"] == "4"


@respx.mock
async def test_crossref_search_skips_untitled(http):
    w = work()
    w["title"] = []
    respx.get(f"{BASE}/works").mock(
        return_value=httpx.Response(200, json={"message": {"items": [w, work()]}})
    )
    assert len(await Crossref(http).search_title("x")) == 1


@respx.mock
async def test_crossref_sends_mailto_when_email_set(tmp_path):
    h = make(tmp_path, "me@example.org")
    route = respx.get(f"{BASE}/works").mock(
        return_value=httpx.Response(200, json={"message": {"items": []}})
    )
    await Crossref(h).search_title("x")
    assert "mailto=me%40example.org" in str(route.calls[0].request.url)
    await h.aclose()


@respx.mock
@pytest.mark.parametrize(
    "title,subtitle,expected",
    [
        (
            "Spanner",
            ["Google’s Globally-Distributed Database"],
            "Spanner: Google’s Globally-Distributed Database",
        ),
        (
            "F2FS",
            ["A New File System for Flash Storage"],
            "F2FS: A New File System for Flash Storage",
        ),
        ("Plain Title", [], "Plain Title"),
        (
            "Spanner: Google's Globally-Distributed Database",
            ["Google's Globally-Distributed Database"],
            "Spanner: Google's Globally-Distributed Database",
        ),
    ],
)
async def test_crossref_subtitle_appended(http, title, subtitle, expected):
    w = work()
    w["title"] = [title]
    w["subtitle"] = subtitle
    respx.get(f"{BASE}/works/10.1/s").mock(
        return_value=httpx.Response(200, json={"message": w})
    )
    p = await Crossref(http).by_doi("10.1/s")
    assert p.title == expected


@respx.mock
async def test_crossref_malformed_record_is_source_error(http):
    respx.get(f"{BASE}/works").mock(
        return_value=httpx.Response(200, json={"message": {"items": ["x"]}})
    )
    with pytest.raises(SourceError):
        await Crossref(http).search_title("x")
    w = work()
    w["author"] = [{"given": 5, "family": ["x"]}]
    respx.get(f"{BASE}/works/10.1/bad").mock(
        return_value=httpx.Response(200, json={"message": w})
    )
    with pytest.raises(SourceError):
        await Crossref(http).by_doi("10.1/bad")


@respx.mock
async def test_crossref_unknown_type_and_proceedings_chapter(http):
    items = []
    for t, container in (
        (
            "book-chapter",
            "Proceedings of the 29th Symposium on Operating Systems Principles",
        ),
        ("book-chapter", "Lecture Notes in Computer Science"),
        ("dataset", "Some Repository"),
    ):
        w = work()
        w["type"], w["title"], w["container-title"] = (
            t,
            [f"{t} {container}"],
            [container],
        )
        items.append(w)
    respx.get(f"{BASE}/works").mock(
        return_value=httpx.Response(200, json={"message": {"items": items}})
    )
    ps = await Crossref(http).search_title("x", limit=3)
    assert [p.venue_kind for p in ps] == ["conference", None, None]


def test_a_standalone_documents_editor_is_its_author_and_locators_are_read():
    from citescout.sources.crossref import _to_paper

    rfc = {
        "DOI": "10.17487/rfc8478",
        "type": "report",
        "title": ["Zstandard Compression and the application/zstd Media Type"],
        "author": [{"given": "Y.", "family": "Collet", "sequence": "first"}],
        "editor": [{"given": "M.", "family": "Kucherawy", "sequence": "additional"}],
        "issued": {"date-parts": [[2018, 10]]},
    }
    assert _to_paper(rfc).authors == ["Y. Collet", "M. Kucherawy"]
    # an RFC DOI under another type, too
    assert _to_paper({**rfc, "type": "other"}).authors == ["Y. Collet", "M. Kucherawy"]
    # a proceedings paper's editors edited the proceedings: never its authors
    conf = {
        **rfc,
        "DOI": "10.1145/1.2",
        "type": "proceedings-article",
        "container-title": ["Proc. X"],
        "volume": "40",
        "issue": " 9 ",
        "page": "1098-1101",
    }
    p = _to_paper(conf)
    assert p.authors == ["Y. Collet"]
    assert (p.volume, p.number, p.pages) == ("40", "9", "1098-1101")
