import subprocess
import sys

import pytest
from fakes import FakeEmbedder, FakeLLM, FakeRecords, FakeReranker, quoting_judge
from test_local_pipeline import analysis_llm
from test_scan import BIB, TEX

from citescout import mcp_server as m
from citescout.config import Settings
from citescout.models import Paper
from citescout.pipeline.claims import _ClaimItem, _ClaimsResponse
from citescout.pipeline.run import Deps


def make_deps(index, records=(), crossref=None):
    base = analysis_llm()

    def handler(system, user, schema):
        if schema is _ClaimsResponse:
            return _ClaimsResponse(
                claims=[
                    _ClaimItem(
                        text="Garbage collection latency matters a lot for interactive services",
                        kind="topic",
                    )
                ]
            )
        return base.handler(system, user, schema)

    rec = FakeRecords(list(records))
    return Deps(
        sources=[],
        openalex=rec,
        arxiv=rec,
        crossref=crossref or rec,
        dblp=rec,
        fast_llm=FakeLLM(handler),
        judge_llm=quoting_judge(),
        embedder=FakeEmbedder(),
        index=index,
        reranker=FakeReranker(),
    )


async def test_find(tiny_index):
    m.set_context(make_deps(tiny_index), Settings())
    out = await m.find_citations_tool(
        "Page replacement caching policies matter.", k=2, mode="pipeline"
    )
    assert "error" not in out
    assert out["schema_version"] == "1" and out["request_id"]
    (slot,) = out["slots"]
    assert slot["anchor_text"]
    assert 0 < len(slot["candidates"]) <= 2


async def test_verify_index_and_crossref(tiny_index):
    m.set_context(make_deps(tiny_index), Settings())
    out = await m.verify_reference_tool(title="page replacement caching")
    assert out["status"] == "exists" and out["bibtex"].startswith("@")
    assert out["matched"]["title"] == "page replacement caching"
    out = await m.verify_reference_tool(
        bibtex="@article{x, title={Virtual Memory Paging}, year={2020}}"
    )
    assert out["status"] == "exists"
    out = await m.verify_reference_tool(title="A Totally Unknown Paper Title")
    assert out["status"] == "not_found" and out["bibtex"] is None
    ext = Paper(title="Crossref Only Paper On Things", year=2019, doi="10.9/z")
    m.set_context(make_deps(tiny_index, [ext]), Settings())
    out = await m.verify_reference_tool(doi="10.9/z")
    assert out["status"] == "exists" and "10.9/z" in out["bibtex"]
    out = await m.verify_reference_tool()
    assert out["error"].startswith("ValueError")


async def test_verify_crossref_failure_is_unverified(tiny_index):
    class Boom(FakeRecords):
        async def search_title(self, title, limit=3):
            raise RuntimeError("down")

    m.set_context(make_deps(tiny_index, crossref=Boom([])), Settings())
    out = await m.verify_reference_tool(title="A Totally Unknown Paper Title")
    assert out["status"] == "unverified" and out["notes"]


async def test_search(tiny_index):
    m.set_context(make_deps(tiny_index), Settings())
    out = await m.search_papers_tool("page replacement caching", k=3, year_min=2000)
    assert out["schema_version"] == "1" and out["query"]
    assert out["hits"] and out["hits"][0]["title"]
    bad = await m.search_papers_tool("x", tiers=["Z"])
    assert "error" in bad


async def test_scan(tiny_index, tmp_path):
    (tmp_path / "main.tex").write_text(TEX)
    (tmp_path / "refs.bib").write_text(BIB)
    m.set_context(make_deps(tiny_index), Settings())
    out = await m.scan_latex_tool(str(tmp_path), max_claims=5)
    assert "error" not in out
    assert {"schema_version", "summary", "issues", "notes"} <= set(out)
    missing = await m.scan_latex_tool(str(tmp_path / "nope"))
    assert missing["error"].startswith("FileNotFoundError")


async def test_mcp_tool_error_is_json():
    m.set_context(make_deps(None), Settings())
    out = await m.search_papers_tool("anything")
    assert out["error"].startswith("RuntimeError") and "index" in out["error"]
    out = await m.find_citations_tool("Some claim about systems.", mode="bogus")
    assert out["error"].startswith("ValueError")


async def test_error_when_uninitialised(monkeypatch):
    monkeypatch.setattr(m, "_deps", None)
    out = await m.find_citations_tool("text")
    assert out["error"].startswith("RuntimeError")


async def test_build_server_registers_four_tools(tiny_index):
    pytest.importorskip("mcp")
    server = m.build_server(make_deps(tiny_index), Settings())
    tools = await server.list_tools()
    assert sorted(t.name for t in tools) == [
        "find_citations", "scan_latex", "search_papers", "verify_reference",
    ]  # fmt: skip


def test_cli_imports_without_mcp():
    code = (
        "import sys; sys.modules['mcp'] = None; import citescout.cli;"
        "from typer.testing import CliRunner;"
        "r = CliRunner().invoke(citescout.cli.app, ['mcp']);"
        "print(r.exit_code, r.output)"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout
    assert out.startswith("2") and "citescout[mcp]" in out


async def test_scan_max_claims_zero_skips_detection(tiny_index, tmp_path):
    (tmp_path / "main.tex").write_text(TEX)
    (tmp_path / "refs.bib").write_text(BIB)
    deps = make_deps(tiny_index)
    m.set_context(deps, Settings())
    out = await m.scan_latex_tool(str(tmp_path), max_claims=0)
    assert "error" not in out
    assert not any(c[2] is _ClaimsResponse for c in deps.fast_llm.calls)
    assert out["summary"]["detection_chunks_skipped"] == 1


async def test_each_call_gets_its_own_paid_budget(tiny_index, tmp_path):
    (tmp_path / "main.tex").write_text(TEX)
    (tmp_path / "refs.bib").write_text(BIB)
    deps = make_deps(tiny_index)
    # default endpoints are DeepSeek (paid); one scan here reserves
    # 1 detection + 2 audits + 20 claims = 23 calls
    paid = Settings(max_paid_claims=23)
    assert paid.is_paid()
    m.set_context(deps, paid)
    for _ in range(2):
        out = await m.scan_latex_tool(str(tmp_path), mode="pipeline")
        assert "error" not in out, out
        assert deps.paid_claims == 0
    found = await m.find_citations_tool(
        "Page replacement caching policies matter.", mode="pipeline"
    )
    assert "error" not in found, found
    assert deps.paid_claims == 0
    m.set_context(deps, Settings(max_paid_claims=22))  # one call too big
    out = await m.scan_latex_tool(str(tmp_path), mode="pipeline")
    assert out["error"].startswith("PaidClaimsCapError")
    assert "already run" not in out["error"] and deps.paid_claims == 0


# --- final review W5: verify_reference catches DOI/title mismatches -------------


class _Search(FakeRecords):
    """Crossref whose title search returns fixed records."""

    def __init__(self, found):
        super().__init__(found)
        self.found = found

    async def search_title(self, title, limit=3):
        return list(self.found)


async def test_verify_doi_pointing_to_another_title_is_mismatch(tiny_index):
    m.set_context(make_deps(tiny_index), Settings())
    out = await m.verify_reference_tool(doi="10.1/b", title="page replacement caching")
    assert out["status"] == "mismatch"
    assert out["matched"]["title"] == "Belady OPT"
    assert any("different paper" in n for n in out["notes"])
    ext = Paper(title="Crossref Only Paper On Things", year=2019, doi="10.9/z")
    m.set_context(make_deps(tiny_index, [ext]), Settings())
    out = await m.verify_reference_tool(
        bibtex="@article{x, title={Something Else Entirely Different}, doi={10.9/z}}"
    )
    assert out["status"] == "mismatch"
    assert out["matched"]["title"] == "Crossref Only Paper On Things"
    same = await m.verify_reference_tool(
        doi="10.9/z", title="Crossref only paper on things"
    )
    assert same["status"] == "exists"


async def test_verify_crossref_fuzzy_only_is_unverified(tiny_index):
    rec = Paper(title="Crossref Only Paper On Things", year=2019)
    m.set_context(make_deps(tiny_index, crossref=_Search([rec])), Settings())
    out = await m.verify_reference_tool(
        bibtex="@article{x, title={Crossref Only Paper On Things: Extended},"
        " year={2010}}"
    )  # title head matches, year nine apart: not accepted by the shared rules
    assert out["status"] == "unverified" and out["bibtex"] is None
    assert any(n.startswith("closest record: ") for n in out["notes"])
    assert any("Crossref Only Paper On Things" in n for n in out["notes"])


async def test_verify_crossref_short_uncorroborated_is_unverified(tiny_index):
    rec = Paper(title="Fast Paxos", year=2006, authors=["Leslie Lamport"])
    m.set_context(make_deps(tiny_index, crossref=_Search([rec])), Settings())
    out = await m.verify_reference_tool(title="Fast Paxos")
    assert out["status"] == "unverified"
    assert any(n.startswith("closest record: ") for n in out["notes"])
    ok = await m.verify_reference_tool(
        bibtex="@article{x, title={Fast Paxos}, year={2006}, author={Lamport, L.}}"
    )
    assert ok["status"] == "exists"


async def test_verify_crossref_unrelated_result_is_not_found(tiny_index):
    rec = Paper(title="Completely Unrelated Record About Birds", year=2019)
    m.set_context(make_deps(tiny_index, crossref=_Search([rec])), Settings())
    out = await m.verify_reference_tool(title="A Totally Unknown Paper Title")
    assert out["status"] == "not_found" and out["matched"] is None


# --- final review W6 ---------------------------------------------------------


async def test_k_is_capped(tiny_index, monkeypatch):
    seen = {}

    async def fake_find(text, deps, settings, mode):
        seen["k"] = settings.k
        return []

    monkeypatch.setattr("citescout.api.service.find_citations", fake_find)
    m.set_context(make_deps(tiny_index), Settings())
    assert "error" not in await m.find_citations_tool("x", k=500, mode="pipeline")
    assert seen["k"] == 20
    monkeypatch.undo()
    out = await m.search_papers_tool("page replacement caching", k=500)
    assert "error" not in out
    from citescout.agent.tools import Toolbox

    asked = []
    orig = Toolbox.search_index

    async def spy(self, query, k=20, **kw):
        asked.append(k)
        return await orig(self, query, k=k, **kw)

    monkeypatch.setattr(Toolbox, "search_index", spy)
    await m.search_papers_tool("page replacement caching", k=500)
    assert asked == [50]


async def test_verify_doi_is_normalised(tiny_index):
    ext = Paper(title="Crossref Only Paper On Things", year=2019, doi="10.9/z")
    asked = []

    class Spy(FakeRecords):
        async def by_doi(self, doi):
            asked.append(doi)
            return await super().by_doi(doi)

    m.set_context(make_deps(tiny_index, crossref=Spy([ext])), Settings())
    out = await m.verify_reference_tool(doi="  10.9/Z ")
    assert out["status"] == "exists" and asked == ["10.9/z"]
    out = await m.verify_reference_tool(doi=" 10.1/B ")  # external work in the index
    assert out["status"] == "exists" and out["matched"]["title"] == "Belady OPT"
