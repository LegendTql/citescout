from fakes import FakeEmbedder
from test_agent_run import BELADY, CLAIM, COVERED, act, fast_llm, make_deps

from citescout.agent.run import find_for_claim_agent
from citescout.agent.tools import CandidateBoard, Toolbox
from citescout.config import AblationConfig, Settings
from citescout.pipeline.local import find_for_claim_local


def _settings(**off) -> Settings:
    return Settings(ablation=AblationConfig(**{k: False for k in off}))


async def test_ablation_switches(tiny_index):
    # use_vectors off: keyword-only search, no vector rank on any hit
    emb = FakeEmbedder()
    calls = []
    orig = emb.embed

    async def counting(texts):
        calls.append(texts)
        return await orig(texts)

    emb.embed = counting
    box = Toolbox(
        tiny_index,
        emb,
        [],
        board=CandidateBoard(50),
        ablation=AblationConfig(use_vectors=False),
    )
    res = await box.search_index("page replacement caching")
    assert calls == []  # the embedder is never called
    assert res.candidates and "vectors disabled" in res.note
    hits = tiny_index.hybrid_search(
        "page replacement caching", None, 5, allow_missing_vectors=True
    )
    assert all("vector" not in h.ranks for h in hits)
    on = Toolbox(tiny_index, FakeEmbedder(), [], board=CandidateBoard(50))
    assert "disabled" not in (await on.search_index("page replacement caching")).note

    # use_graph off: both graph tools return the disabled note and nothing else
    box = Toolbox(
        tiny_index,
        FakeEmbedder(),
        [],
        board=CandidateBoard(50),
        ablation=AblationConfig(use_graph=False),
    )
    for r in (await box.expand("p:1", "refs"), await box.co_cited(["p:1", "p:2"])):
        assert r.candidates == [] and "graph tools disabled" in r.note

    # use_reranker off: no rerank scores, hybrid order
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop")]
    )
    deps = make_deps(tiny_index, fast)
    res = await find_for_claim_agent(
        CLAIM, deps, _settings(use_reranker=False), this_year=2026
    )
    assert res.recommendations
    assert all(b.rerank is None for b in res.trace.board) and res.trace.board
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop")]
    )
    res = await find_for_claim_agent(
        CLAIM, make_deps(tiny_index, fast), Settings(), this_year=2026
    )
    assert any(b.rerank is not None for b in res.trace.board)

    # use_selfcheck off: no self-check call, no round 2, no preview judge
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop")]
    )
    res = await find_for_claim_agent(
        CLAIM,
        make_deps(tiny_index, fast),
        _settings(use_selfcheck=False),
        this_year=2026,
    )
    assert res.trace.selfcheck is None
    assert "selfcheck" not in [s.name for s in res.trace.stages]
    assert all(s.round == 1 for s in res.trace.steps)

    # use_claim_types off: judged as v1 `topic` (no kind line), result kind topic
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop")],
        [COVERED],
        kind="method",
    )
    judge_deps = make_deps(tiny_index, fast)
    res = await find_for_claim_agent(
        CLAIM, judge_deps, _settings(use_claim_types=False), this_year=2026
    )
    assert res.kind == "topic"
    system = judge_deps.judge_llm.calls[0][0]
    assert "Claim kind: method" not in system
    fast = fast_llm(
        [act("search_index", query="page replacement caching"), act("stop")],
        [COVERED],
        kind="method",
    )
    on_deps = make_deps(tiny_index, fast)
    res = await find_for_claim_agent(CLAIM, on_deps, Settings(), this_year=2026)
    assert res.kind == "method"
    assert "Claim kind: method" in on_deps.judge_llm.calls[0][0]


async def test_pipeline_mode_respects_claim_types_off(tiny_index):
    from test_local_pipeline import analysis_llm
    from test_local_pipeline import make_deps as local_deps

    deps = local_deps(
        tiny_index, records=[BELADY], fast=analysis_llm(0.4, kind="method")
    )
    res = await find_for_claim_local(
        CLAIM, deps, _settings(use_claim_types=False), this_year=2026
    )
    assert res.kind == "topic"
    assert all("Claim kind: method" not in c[0] for c in deps.judge_llm.calls)
    assert deps.judge_llm.calls


async def test_graph_off_removes_graph_signals_from_ranking(tiny_index):
    script = [
        act("search_index", query="page replacement caching"),
        act("co_cited", nodes=["p:1", "p:2", "p:3", "p:4"], k=5),
        act("stop"),
    ]
    res = await find_for_claim_agent(
        CLAIM, make_deps(tiny_index, fast_llm(script)), Settings(), this_year=2026
    )
    scores = [r.score for r in res.recommendations]
    assert any(s.in_field > 0 for s in scores) and any(
        s.co_citation > 0 for s in scores
    )

    res = await find_for_claim_agent(
        CLAIM,
        make_deps(tiny_index, fast_llm(script)),
        _settings(use_graph=False),
        this_year=2026,
    )
    assert res.recommendations
    assert all(
        r.score.in_field == 0 and r.score.co_citation == 0 for r in res.recommendations
    )
    assert all(c.tool != "co_cited" or c.returned == 0 for c in res.trace.tool_calls)
