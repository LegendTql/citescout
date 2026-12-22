import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx

from citescout.cache import Cache
from citescout.http import HttpClient
from citescout.sources.base import SourceError
from citescout.sources.dblp import Dblp

FIX = Path(__file__).parent / "fixtures"
SEARCH = "https://dblp.org/search/publ/api"


def data():
    return json.loads((FIX / "dblp_search.json").read_text())


@pytest.fixture
async def http(tmp_path):
    h = HttpClient(
        Cache(tmp_path / "c.db"), None, min_interval={"dblp.org": 0.0}, max_retries=0
    )
    yield h
    await h.aclose()


@respx.mock
async def test_dblp_search_strips_author_numbers(http):
    route = respx.get(SEARCH).mock(return_value=httpx.Response(200, json=data()))
    ps = await Dblp(http).search_title("attention", limit=2)
    p = ps[0]
    assert p.authors == ["Ashish Vaswani", "Wei Wang", "Niki Parmar"]
    assert p.title == "Attention is All you Need"
    assert (p.year, p.venue, p.dblp_key) == (2017, "NIPS", "conf/nips/VaswaniSPUJGKP17")
    assert "dblp" in p.found_by
    q = {
        k: v[0]
        for k, v in parse_qs(urlparse(str(route.calls[0].request.url)).query).items()
    }
    assert q["q"] == "attention" and q["format"] == "json" and q["h"] == "2"


@respx.mock
async def test_dblp_single_author_dict_and_venue_list_and_doi(http):
    respx.get(SEARCH).mock(return_value=httpx.Response(200, json=data()))
    p = (await Dblp(http).search_title("attention"))[1]
    assert p.authors == ["Some One"]
    assert p.venue == "CoRR"
    assert p.doi == "10.48550/arxiv.1706.03762"


@respx.mock
async def test_dblp_venue_kind_mapping(http):
    d = data()
    hits = d["result"]["hits"]["hit"]
    hits.append(json.loads(json.dumps(hits[0])))
    hits[2]["info"]["type"] = "Journal Articles"
    hits.append(json.loads(json.dumps(hits[0])))
    hits[3]["info"]["type"] = "Books and Theses"
    respx.get(SEARCH).mock(return_value=httpx.Response(200, json=d))
    ps = await Dblp(http).search_title("x", limit=4)
    assert [p.venue_kind for p in ps] == ["conference", "preprint", "journal", "other"]


@respx.mock
async def test_dblp_no_hits(http):
    respx.get(SEARCH).mock(
        return_value=httpx.Response(200, json={"result": {"hits": {"@total": "0"}}})
    )
    assert await Dblp(http).search_title("zzz") == []


@respx.mock
async def test_dblp_bibtex_returns_text(http):
    text = (FIX / "dblp_rec.bib").read_text()
    respx.get("https://dblp.org/rec/conf/nips/VaswaniSPUJGKP17.bib").mock(
        return_value=httpx.Response(200, text=text)
    )
    out = await Dblp(http).bibtex("conf/nips/VaswaniSPUJGKP17")
    assert out.startswith("@inproceedings{DBLP:")


@respx.mock
async def test_dblp_challenge_page_202_is_error(http):
    html = "<!doctype html><title>Making sure you're not a bot!</title>"
    respx.get("https://dblp.org/rec/a/b.bib").mock(
        return_value=httpx.Response(202, text=html)
    )
    respx.get(SEARCH).mock(return_value=httpx.Response(202, text=html))
    for call in (Dblp(http).bibtex("a/b"), Dblp(http).search_title("x")):
        with pytest.raises(SourceError) as ei:
            await call
        assert ei.value.status == 202


@respx.mock
async def test_dblp_bibtex_rejects_non_bibtex_200(http):
    respx.get("https://dblp.org/rec/a/b.bib").mock(
        return_value=httpx.Response(200, text="<html>")
    )
    with pytest.raises(SourceError):
        await Dblp(http).bibtex("a/b")


@respx.mock
async def test_dblp_calls_never_retry(tmp_path):
    h = HttpClient(
        Cache(tmp_path / "r.db"), None, min_interval={"dblp.org": 0.0}, max_retries=4
    )
    bib = respx.get("https://dblp.org/rec/a/b.bib").mock(
        return_value=httpx.Response(202, text="<html>")
    )
    search = respx.get(SEARCH).mock(return_value=httpx.Response(202, text="<html>"))
    try:
        with pytest.raises(SourceError):
            await Dblp(h).bibtex("a/b")
        with pytest.raises(SourceError):
            await Dblp(h).search_title("x")
        assert (bib.call_count, search.call_count) == (1, 1)
    finally:
        await h.aclose()


@respx.mock
async def test_dblp_malformed_hit_is_source_error(http):
    respx.get(SEARCH).mock(
        return_value=httpx.Response(200, json={"result": {"hits": {"hit": ["x"]}}})
    )
    with pytest.raises(SourceError):
        await Dblp(http).search_title("x")
