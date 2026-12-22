import pytest
from fakes import FakeRecords
from pydantic import ValidationError
from test_mcp_server import _Search, make_deps

from citescout.api.schema import SearchRequest, VerifyRequest
from citescout.api.service import run_search, run_verify
from citescout.config import Settings
from citescout.models import Paper


async def test_verify_index_and_crossref(tiny_index):
    deps, s = make_deps(tiny_index), Settings()
    out = await run_verify(VerifyRequest(title="page replacement caching"), deps, s)
    assert out.status == "exists" and out.bibtex.startswith("@")
    assert out.matched.title == "page replacement caching"
    assert out.schema_version == "1" and len(out.request_id) == 32
    out = await run_verify(
        VerifyRequest(bibtex="@article{x, title={Virtual Memory Paging}, year={2020}}"),
        deps,
        s,
    )
    assert out.status == "exists"
    out = await run_verify(
        VerifyRequest(title="A Totally Unknown Paper Title"), deps, s
    )
    assert out.status == "not_found" and out.bibtex is None and out.matched is None
    ext = Paper(title="Crossref Only Paper On Things", year=2019, doi="10.9/z")
    out = await run_verify(VerifyRequest(doi="10.9/z"), make_deps(tiny_index, [ext]), s)
    assert out.status == "exists" and "10.9/z" in out.bibtex
    with pytest.raises(ValueError):
        await run_verify(VerifyRequest(), deps, s)


async def test_verify_crossref_failure_is_unverified(tiny_index):
    class Boom(FakeRecords):
        async def search_title(self, title, limit=3):
            raise RuntimeError("down")

    deps = make_deps(tiny_index, crossref=Boom([]))
    out = await run_verify(
        VerifyRequest(title="A Totally Unknown Paper Title"), deps, Settings()
    )
    assert out.status == "unverified" and out.notes


async def test_verify_doi_mismatch(tiny_index):
    s = Settings()
    out = await run_verify(
        VerifyRequest(doi="10.1/b", title="page replacement caching"),
        make_deps(tiny_index),
        s,
    )
    assert out.status == "mismatch" and out.bibtex is None
    assert out.matched.title == "Belady OPT"
    assert any("different paper" in n for n in out.notes)
    ext = Paper(title="Crossref Only Paper On Things", year=2019, doi="10.9/z")
    deps = make_deps(tiny_index, [ext])
    same = await run_verify(
        VerifyRequest(doi="10.9/z", title="Crossref only paper on things"), deps, s
    )
    assert same.status == "exists"


async def test_verify_fuzzy_only_is_unverified(tiny_index):
    rec = Paper(title="Crossref Only Paper On Things", year=2019)
    deps = make_deps(tiny_index, crossref=_Search([rec]))
    out = await run_verify(
        VerifyRequest(title="Crossref Only Paper On Things: Extended", year=2010),
        deps,
        Settings(),
    )
    assert out.status == "unverified" and out.bibtex is None
    assert any(n.startswith("closest record: ") for n in out.notes)


async def test_verify_doi_is_normalised(tiny_index):
    ext = Paper(title="Crossref Only Paper On Things", year=2019, doi="10.9/z")
    asked = []

    class Spy(FakeRecords):
        async def by_doi(self, doi):
            asked.append(doi)
            return await super().by_doi(doi)

    deps = make_deps(tiny_index, crossref=Spy([ext]))
    out = await run_verify(VerifyRequest(doi="  10.9/Z "), deps, Settings())
    assert out.status == "exists" and asked == ["10.9/z"]


async def test_search(tiny_index):
    deps = make_deps(tiny_index)
    out = await run_search(
        SearchRequest(query="page replacement caching", k=3), deps, Settings()
    )
    assert out.query == "page replacement caching"
    assert out.hits and out.hits[0].title
    assert len(out.hits) <= 3


async def test_search_without_index_raises(tiny_index):
    with pytest.raises(RuntimeError):
        await run_search(SearchRequest(query="x"), make_deps(None), Settings())


def test_search_request_bounds():
    with pytest.raises(ValidationError):
        SearchRequest(query="")
    with pytest.raises(ValidationError):
        SearchRequest(query="x", k=51)
