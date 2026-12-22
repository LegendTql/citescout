import json

from agent.test_agent_run import CLAIM, act, fast_llm, make_deps

from citescout.agent.run import find_for_claim_agent
from citescout.config import Settings
from citescout.models import SelfCheck
from citescout.trace import write_trace


async def _agent_result(tiny_index):
    check = SelfCheck(missing_aspects=["paging"], issues=[], queries=["virtual memory"])
    fast = fast_llm(
        [
            act("search_index", query="page replacement caching"),
            act("stop"),
            act("stop"),
        ],
        [check],
    )
    deps = make_deps(tiny_index, fast)
    return await find_for_claim_agent(CLAIM, deps, Settings(), this_year=2026)


async def test_trace_files_written(tiny_index, tmp_path):
    res = await _agent_result(tiny_index)
    res.trace.topic = "page replacement"
    res.trace.synonyms = ["cache eviction", "paging"]
    path = tmp_path / "trace.md"
    write_trace([res], path)
    md = path.read_text()
    assert md.startswith("# CiteScout trace")
    assert "- topic: page replacement" in md
    assert "- synonyms: cache eviction, paging" in md
    for needle in (
        "type: topic (confidence 0.90)",
        "search_index(query=page replacement caching",
        "[round 1]",
        "[round 2]",
        "### Self-check",
        "missing aspects: paging",
        "stop reason: model; round 2: model",
        "| hybrid | rerank | co-cited |",
        "### Judgments",
        'evidence: "',
        "### Recommendations",
        "### Budgets used",
        "crawler steps: round 1 2/8, round 2 1/4",
        "candidates: ",
        "crawl tokens: ",
        "whole claim: ",
        "### Gate",
        "### Timings",
        "tokens:",
    ):
        assert needle in md, needle
    data = json.loads(path.with_suffix(".json").read_text())
    from citescout.models import ClaimResult

    back = [ClaimResult.model_validate(d) for d in data]
    assert back == [res]
    assert len(res.trace.board) <= 20 and res.trace.board
    assert res.trace.judged
    b = res.trace.budget
    assert (b.steps_round1, b.steps_round2, b.max_steps) == (2, 1, 8)
    assert b.max_candidates == 200 and b.max_seconds == 60 and b.max_tokens == 30000
    assert b.crawl_tokens > 0 and b.candidates > 0
    assert data[0]["trace"]["budget"]["max_tokens"] == 30000


async def test_trace_truncates_long_text(tiny_index, tmp_path):
    res = await _agent_result(tiny_index)
    res.trace.judged[0].reason = "word " * 500
    path = tmp_path / "t.md"
    write_trace([res], path)
    assert "word " * 100 not in path.read_text()
    assert "…" in path.read_text()


async def test_trace_for_claim_without_agent_data(tmp_path):
    from test_run import CLAIM as WEB_CLAIM
    from test_run import make_deps as web_deps
    from test_run import mk

    from citescout.pipeline.run import find_for_claim

    res = await find_for_claim(
        WEB_CLAIM, web_deps([mk(1)], [WEB_CLAIM.text]), Settings(), this_year=2026
    )
    write_trace([res], tmp_path / "w.md")
    assert "### Recommendations" in (tmp_path / "w.md").read_text()


async def test_trace_json_path_is_not_overwritten(tiny_index, tmp_path):
    """--trace out.json: JSON goes to out.json, Markdown to out.md (M9)."""
    res = await _agent_result(tiny_index)
    path = tmp_path / "out.json"
    write_trace([res], path)
    data = json.loads(path.read_text())
    assert data[0]["claim"]["text"] == res.claim.text
    assert (tmp_path / "out.md").read_text().startswith("# CiteScout trace")


async def test_trace_renders_suggest_line(tiny_index, tmp_path):
    from citescout.models import SuggestStats

    res = await _agent_result(tiny_index)
    res.trace.suggest = SuggestStats(proposed=10, matched=4, dropped=5, unverified=1)
    write_trace([res], tmp_path / "t.md")
    md = (tmp_path / "t.md").read_text()
    assert "- suggest: proposed 10, matched 4, dropped 5, unverified 1" in md
    data = json.loads((tmp_path / "t.json").read_text())
    assert data[0]["trace"]["suggest"]["matched"] == 4
