import json
from pathlib import Path

import httpx
import pytest
import respx

from citescout.cache import Cache
from citescout.http import HttpClient
from citescout.models import Paper
from citescout.sources.base import SourceError
from citescout.sources.semantic_scholar import FIELDS, SemanticScholarSource

FIX = Path(__file__).parent / "fixtures"
BASE = "https://api.semanticscholar.org/graph/v1"


def load(name):
    return json.loads((FIX / name).read_text())


@pytest.fixture
async def http(tmp_path):
    h = HttpClient(Cache(tmp_path / "c.db"), None)
    yield h
    await h.aclose()


@respx.mock
async def test_search_maps_external_ids(http):
    route = respx.get(f"{BASE}/paper/search").mock(
        return_value=httpx.Response(200, json=load("s2_search.json"))
    )
    papers = await SemanticScholarSource(http, None).search("log-structured", 2)
    a, b = papers
    assert a.doi == "10.1145/146941.146943"
    assert a.arxiv_id is None
    assert a.s2_id and a.citation_count == 3500
    assert a.venue_kind == "journal" and b.venue_kind == "conference"
    assert a.year == 1992 and a.authors[0] == "M. Rosenblum" and a.abstract
    assert "semantic_scholar" in a.found_by
    req = route.calls[0].request
    assert req.url.params["query"] == "log-structured"
    assert req.url.params["limit"] == "2"
    assert req.url.params["fields"] == FIELDS


@respx.mock
async def test_arxiv_id_and_missing_fields(http):
    data = load("s2_search.json")
    data["data"][0]["externalIds"] = {"ArXiv": "2301.00001"}
    data["data"][0]["abstract"] = None
    data["data"][0]["publicationTypes"] = None
    respx.get(f"{BASE}/paper/search").mock(return_value=httpx.Response(200, json=data))
    p = (await SemanticScholarSource(http, None).search("x", 2))[0]
    assert p.arxiv_id == "2301.00001" and p.doi is None
    assert p.abstract is None and p.venue_kind is None


@respx.mock
async def test_search_without_data_key(http):
    respx.get(f"{BASE}/paper/search").mock(
        return_value=httpx.Response(200, json={"total": 0, "offset": 0})
    )
    assert await SemanticScholarSource(http, None).search("x", 2) == []


@respx.mock
async def test_api_key_header_sent(http):
    route = respx.get(f"{BASE}/paper/search").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    await SemanticScholarSource(http, "k").search("x", 1)
    assert route.calls[0].request.headers["x-api-key"] == "k"
    await SemanticScholarSource(http, None).search("y", 1)
    assert "x-api-key" not in route.calls[1].request.headers


@respx.mock
async def test_references_unwraps_citedPaper(http):
    route = respx.get(f"{BASE}/paper/abc123/references").mock(
        return_value=httpx.Response(200, json=load("s2_refs.json"))
    )
    out = await SemanticScholarSource(http, "k").references(
        Paper(title="t", s2_id="abc123"), 2
    )
    assert [p.title for p in out][1] == "The Google file system"
    assert route.calls[0].request.url.params["limit"] == "2"
    assert route.calls[0].request.url.params["fields"] == FIELDS


@respx.mock
async def test_citations_unwraps_citingPaper(http):
    data = {
        "data": [{"citingPaper": e["citedPaper"]} for e in load("s2_refs.json")["data"]]
    }
    route = respx.get(f"{BASE}/paper/abc123/citations").mock(
        return_value=httpx.Response(200, json=data)
    )
    out = await SemanticScholarSource(http, "k").citations(
        Paper(title="t", s2_id="abc123"), 2
    )
    assert len(out) == 2 and out[0].doi == "10.1145/146941.146943"
    assert route.call_count == 1


@respx.mock
async def test_paper_id_fallback_order(http):
    src = SemanticScholarSource(http, "k")
    doi_route = respx.get(f"{BASE}/paper/DOI:10.1/x/references").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    await src.references(Paper(title="t", doi="10.1/x", arxiv_id="2301.00001"), 5)
    assert doi_route.call_count == 1
    ax_route = respx.get(f"{BASE}/paper/ARXIV:2301.00001/references").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    await src.references(Paper(title="t", arxiv_id="2301.00001"), 5)
    assert ax_route.call_count == 1
    s2_route = respx.get(f"{BASE}/paper/zz/references").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    await src.references(Paper(title="t", s2_id="zz", doi="10.1/x"), 5)
    assert s2_route.call_count == 1


async def test_no_identifier_returns_empty(http):
    src = SemanticScholarSource(http, "k")
    assert await src.references(Paper(title="t"), 5) == []
    assert await src.citations(Paper(title="t"), 5) == []


@respx.mock
@pytest.mark.parametrize(
    "venue,pv",
    [
        ("arXiv.org", None),
        ("", {"name": "arXiv", "type": "journal"}),
        ("X", {"type": "repository"}),
    ],
)
async def test_arxiv_venue_is_preprint(http, venue, pv):
    data = load("s2_search.json")
    rec = data["data"][0]
    rec.update(venue=venue, publicationVenue=pv, publicationTypes=["JournalArticle"])
    respx.get(f"{BASE}/paper/search").mock(return_value=httpx.Response(200, json=data))
    assert (await SemanticScholarSource(http, None).search("x", 2))[
        0
    ].venue_kind == "preprint"


@respx.mock
async def test_unresolved_references_skipped(http):
    data = load("s2_refs.json")
    data["data"].insert(0, {"citedPaper": {"paperId": None, "title": None}})
    data["data"].append({"citedPaper": None})
    respx.get(f"{BASE}/paper/abc/references").mock(
        return_value=httpx.Response(200, json=data)
    )
    out = await SemanticScholarSource(http, "k").references(
        Paper(title="t", s2_id="abc"), 5
    )
    assert len(out) == 2


@respx.mock
@pytest.mark.parametrize("edge", ["references", "citations"])
async def test_404_returns_empty_other_errors_propagate(http, edge):
    src = SemanticScholarSource(http, "k")
    method = getattr(src, edge)
    respx.get(f"{BASE}/paper/gone/{edge}").mock(return_value=httpx.Response(404))
    assert await method(Paper(title="t", s2_id="gone"), 5) == []
    respx.get(f"{BASE}/paper/bad/{edge}").mock(return_value=httpx.Response(403))
    with pytest.raises(SourceError):
        await method(Paper(title="t", s2_id="bad"), 5)


async def test_graph_skipped_without_api_key(http):
    # No route mocked: any request would fail under respx.
    with respx.mock(assert_all_called=False) as mock:
        src = SemanticScholarSource(http, None)
        p = Paper(title="t", s2_id="abc123")
        assert await src.references(p, 5) == []
        assert await src.citations(p, 5) == []
        assert mock.calls.call_count == 0


@respx.mock
async def test_s2_malformed_record_is_source_error(http):
    respx.get(f"{BASE}/paper/search").mock(
        return_value=httpx.Response(200, json={"data": ["not a record"]})
    )
    with pytest.raises(SourceError):
        await SemanticScholarSource(http, None).search("x", 2)
    respx.get(f"{BASE}/paper/abc/references").mock(
        return_value=httpx.Response(200, json={"data": [{"citedPaper": 5}]})
    )
    with pytest.raises(SourceError):
        await SemanticScholarSource(http, "k").references(
            Paper(title="t", s2_id="abc"), 5
        )
