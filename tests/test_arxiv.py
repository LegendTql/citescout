from pathlib import Path

import httpx
import pytest
import respx

from citescout.cache import Cache
from citescout.http import HttpClient
from citescout.models import Paper
from citescout.sources.arxiv import ArxivSource
from citescout.sources.base import SourceError

FIX = Path(__file__).parent / "fixtures"
URL = "https://export.arxiv.org/api/query"
EMPTY_FEED = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<feed xmlns="http://www.w3.org/2005/Atom"></feed>'
)
ERROR_FEED = (
    '<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom">'
    "<entry><id>http://arxiv.org/api/errors#incorrect_id_format_for_foo</id>"
    "<title>Error</title><summary>incorrect id format</summary></entry></feed>"
)


@pytest.fixture
async def http(tmp_path):
    h = HttpClient(Cache(tmp_path / "c.db"), None, min_interval={"export.arxiv.org": 0})
    yield h
    await h.aclose()


def fixture_text():
    return (FIX / "arxiv_search.xml").read_text()


@respx.mock
async def test_search_parses_atom(http):
    route = respx.get(URL).mock(return_value=httpx.Response(200, text=fixture_text()))
    a, b = await ArxivSource(http).search("attention", 2)
    req = route.calls[0].request
    assert req.url.params["search_query"] == "all:attention"
    assert req.url.params["max_results"] == "2"
    assert a.title == "Visual Attention Network"
    assert a.arxiv_id == "2202.09741"
    assert a.authors[:2] == ["Meng-Hao Guo", "Cheng-Ze Lu"]
    assert a.year == 2022 and a.publication_date.isoformat() == "2022-02-20"
    assert a.abstract and a.abstract.startswith("While originally designed")
    assert a.venue_kind == "preprint"
    assert a.doi == "10.48550/arxiv.2202.09741"
    assert "arxiv" in a.found_by
    assert b.arxiv_id == "2303.17696"


@respx.mock
async def test_published_doi_preferred(http):
    respx.get(URL).mock(return_value=httpx.Response(200, text=fixture_text()))
    _, b = await ArxivSource(http).search("attention", 2)
    assert b.doi == "10.1016/j.engappai.2023.107139"


@respx.mock
async def test_whitespace_collapsed_and_untitled_skipped(http):
    text = (
        fixture_text()
        .replace(
            "<title>Visual Attention Network</title>",
            "<title>Visual\n    Attention   Network</title>",
        )
        .replace(
            "<title>Dual Cross-Attention for Medical Image Segmentation</title>",
            "<title> </title>",
        )
    )
    respx.get(URL).mock(return_value=httpx.Response(200, text=text))
    papers = await ArxivSource(http).search("x", 2)
    assert [p.title for p in papers] == ["Visual Attention Network"]


@respx.mock
async def test_by_id(http):
    route = respx.get(URL).mock(return_value=httpx.Response(200, text=fixture_text()))
    p = await ArxivSource(http).by_id("2202.09741v5")
    assert p is not None and p.arxiv_id == "2202.09741"
    assert route.calls[0].request.url.params["id_list"] == "2202.09741"


@respx.mock
@pytest.mark.parametrize("body", [EMPTY_FEED, ERROR_FEED])
async def test_by_id_missing_returns_none(http, body):
    respx.get(URL).mock(return_value=httpx.Response(200, text=body))
    assert await ArxivSource(http).by_id("0000.00000") is None


@respx.mock
async def test_graph_methods_empty(http):
    route = respx.get(URL).mock(return_value=httpx.Response(500))
    src = ArxivSource(http)
    p = Paper(title="x")
    assert await src.references(p, 5) == []
    assert await src.citations(p, 5) == []
    assert not route.called


@respx.mock
async def test_multiword_query_is_anded_and_sanitized(http):
    route = respx.get(URL).mock(return_value=httpx.Response(200, text=fixture_text()))
    await ArxivSource(http).search(
        'log-structured "file system" OR ti:write (and) performance', 2
    )
    assert route.calls[0].request.url.params["search_query"] == (
        "all:log-structured AND all:file AND all:system AND all:write AND all:performance"
    )


@respx.mock
async def test_empty_terms_no_request(http):
    route = respx.get(URL).mock(return_value=httpx.Response(200, text=fixture_text()))
    assert await ArxivSource(http).search('AND "" ()', 2) == []
    assert not route.called


@respx.mock
async def test_search_error_feed_raises(http):
    respx.get(URL).mock(return_value=httpx.Response(200, text=ERROR_FEED))
    with pytest.raises(SourceError) as ei:
        await ArxivSource(http).search("x", 2)
    assert ei.value.source == "arxiv" and ei.value.status == 200


@respx.mock
@pytest.mark.parametrize(
    "given",
    [
        "arXiv:2202.09741",
        "https://arxiv.org/abs/2202.09741v2",
        "https://arxiv.org/pdf/2202.09741v2",
        "https://arxiv.org/pdf/2202.09741v2.pdf",
    ],
)
async def test_by_id_accepts_forms(http, given):
    route = respx.get(URL).mock(return_value=httpx.Response(200, text=fixture_text()))
    await ArxivSource(http).by_id(given)
    assert route.calls[0].request.url.params["id_list"] == "2202.09741"


@respx.mock
async def test_arxiv_malformed_xml_is_source_error(http):
    respx.get(URL).mock(return_value=httpx.Response(200, text="<feed><entry>"))
    with pytest.raises(SourceError):
        await ArxivSource(http).search("log structured", 5)
    with pytest.raises(SourceError):
        await ArxivSource(http).by_id("2301.00001")


def test_a_bare_mark_is_not_an_author():
    from citescout.sources.arxiv import _parse

    xml = (
        '<feed xmlns="http://www.w3.org/2005/Atom"><entry>'
        "<id>http://arxiv.org/abs/2412.15115v2</id><title>Qwen2.5 Technical Report</title>"
        "<published>2024-12-19T00:00:00Z</published>"
        "<author><name>Qwen</name></author><author><name>:</name></author>"
        "<author><name>An Yang</name></author></entry></feed>"
    )
    [p] = _parse(xml)
    assert p.authors == ["Qwen", "An Yang"]  # the label goes when it is written
