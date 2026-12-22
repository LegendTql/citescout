import copy
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx

from citescout.cache import Cache
from citescout.http import HttpClient
from citescout.models import Paper
from citescout.sources.base import SourceError
from citescout.sources.openalex import OpenAlexSource

FIX = Path(__file__).parent / "fixtures"
BASE = "https://api.openalex.org"


def load(name):
    return json.loads((FIX / name).read_text())


@pytest.fixture
async def src(tmp_path):
    http = HttpClient(Cache(tmp_path / "c.db"), None)
    yield OpenAlexSource(http)
    await http.aclose()


def qs(request):
    return {k: v[0] for k, v in parse_qs(urlparse(str(request.url)).query).items()}


@respx.mock
async def test_search_maps_fields(src):
    data = load("openalex_search.json")
    data["results"][1]["primary_location"]["source"] = {
        "display_name": "SOSP",
        "type": "conference",
    }
    data["results"][0]["primary_location"]["source"]["type"] = "journal"
    route = respx.get(f"{BASE}/works").mock(return_value=httpx.Response(200, json=data))
    papers = await src.search("log-structured file system", 2)
    p = papers[0]
    assert p.title
    assert p.openalex_id.startswith("W") and "/" not in p.openalex_id
    assert p.abstract.split()[:8] == [
        "This",
        "paper",
        "presents",
        "a",
        "new",
        "technique",
        "for",
        "disk",
    ]
    assert "openalex" in p.found_by
    assert p.venue_kind == "journal"
    assert p.doi == "10.1145/146941.146943"
    assert p.year and p.authors and p.citation_count is not None
    assert papers[1].venue_kind == "conference"
    q = qs(route.calls[0].request)
    assert q["search"] == "log-structured file system" and q["per-page"] == "2"


@respx.mock
async def test_venue_kind_repository_is_preprint(src):
    data = load("openalex_search.json")
    data["results"][0]["primary_location"]["source"]["type"] = "repository"
    respx.get(f"{BASE}/works").mock(return_value=httpx.Response(200, json=data))
    assert (await src.search("x", 2))[0].venue_kind == "preprint"


@respx.mock
async def test_references_batches_ids(src):
    work = load("openalex_work.json")
    assert len(work["referenced_works"]) == 3
    paper = Paper(title="t", openalex_id="W2108183412")
    respx.get(f"{BASE}/works/W2108183412").mock(
        return_value=httpx.Response(200, json=work)
    )
    batch = load("openalex_search.json")
    batch["results"].append(copy.deepcopy(batch["results"][0]))
    route = respx.get(
        f"{BASE}/works",
        params={"filter": "openalex_id:W1973507662|W1984252352|W2012426216"},
    ).mock(return_value=httpx.Response(200, json=batch))
    refs = await src.references(paper, 10)
    assert route.call_count == 1
    assert len(refs) == 3


@respx.mock
async def test_references_batches_of_50(src):
    work = load("openalex_work.json")
    work["referenced_works"] = [f"https://openalex.org/W{i}" for i in range(120)]
    respx.get(f"{BASE}/works/W9").mock(return_value=httpx.Response(200, json=work))
    route = respx.get(f"{BASE}/works").mock(
        return_value=httpx.Response(200, json={"results": []})
    )
    await src.references(Paper(title="t", openalex_id="W9"), 120)
    assert route.call_count == 3
    assert qs(route.calls[0].request)["filter"].count("|") == 49


@respx.mock
async def test_citations_sorted_by_count(src):
    route = respx.get(f"{BASE}/works").mock(
        return_value=httpx.Response(200, json=load("openalex_cites.json"))
    )
    out = await src.citations(Paper(title="t", openalex_id="W2108183412"), 2)
    q = qs(route.calls[0].request)
    assert q["filter"] == "cites:W2108183412"
    assert q["sort"] == "cited_by_count:desc"
    assert q["per-page"] == "2"
    assert len(out) == 2


@respx.mock
async def test_resolve_by_arxiv_doi(src):
    route = respx.get(f"{BASE}/works/doi:10.48550/arxiv.2301.00001").mock(
        return_value=httpx.Response(200, json=load("openalex_work.json"))
    )
    got = await src.resolve(Paper(title="t", arxiv_id="2301.00001"))
    assert route.call_count == 1
    assert got.openalex_id == "W2108183412"


@respx.mock
async def test_resolve_404_returns_none(src):
    respx.get(f"{BASE}/works/doi:10.1/x").mock(return_value=httpx.Response(404))
    assert await src.resolve(Paper(title="t", doi="10.1/x")) is None


@respx.mock
async def test_by_id_other_errors_propagate(src):
    respx.get(f"{BASE}/works/W1").mock(return_value=httpx.Response(403))
    with pytest.raises(SourceError):
        await src.by_id("W1")


@respx.mock
async def test_mailto_sent_when_email_set(tmp_path):
    http = HttpClient(Cache(tmp_path / "c.db"), "me@example.com")
    route = respx.get(f"{BASE}/works").mock(
        return_value=httpx.Response(200, json={"results": []})
    )
    await OpenAlexSource(http).search("x", 5)
    assert qs(route.calls[0].request)["mailto"] == "me@example.com"
    await http.aclose()


@respx.mock
async def test_missing_abstract_is_none(src):
    data = load("openalex_search.json")
    data["results"][0]["abstract_inverted_index"] = None
    respx.get(f"{BASE}/works").mock(return_value=httpx.Response(200, json=data))
    assert (await src.search("x", 2))[0].abstract is None


@respx.mock
async def test_openalex_malformed_record_is_source_error(src):
    respx.get(f"{BASE}/works").mock(
        return_value=httpx.Response(200, json={"results": [{"title": "no id"}]})
    )
    with pytest.raises(SourceError):
        await src.search("x", 5)


def test_unmatched_authorships_and_the_biblio_are_kept():
    from citescout.sources.openalex import _to_paper

    work = {
        "id": "https://openalex.org/W1",
        "title": "A Method for the Construction of Minimum-Redundancy Codes",
        "authorships": [
            {"author": {"display_name": "David A. Huffman"}},
            {"author": {}, "raw_author_name": "  M.  Kucherawy "},
            {"author": {"display_name": None}, "raw_author_name": None},
        ],
        "biblio": {
            "volume": "40",
            "issue": "9",
            "first_page": "1098",
            "last_page": "1101",
        },
    }
    p = _to_paper(work)
    assert p.authors == ["David A. Huffman", "M. Kucherawy"]
    assert (p.volume, p.number, p.pages) == ("40", "9", "1098-1101")
    one = _to_paper({**work, "biblio": {"first_page": "7", "last_page": "7"}})
    assert (one.volume, one.number, one.pages) == (None, None, "7")
