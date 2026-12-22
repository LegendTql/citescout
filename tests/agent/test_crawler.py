import json

import pytest
from fakes import FakeEmbedder, FakeLLM, FakeReranker, FakeSource

from citescout.agent.crawler import (
    Action,
    BudgetLeft,
    run_crawler,
    summarize_state,
)
from citescout.agent.tools import Candidate, CandidateBoard, Toolbox
from citescout.config import AgentBudget, Settings
from citescout.models import Claim, ClaimAnalysis, Paper, ToolCallTrace


def act(tool, why="", **args):
    return json.dumps({"tool": tool, "args": args, "why": why})


def scripted(*replies):
    it = iter(replies)
    return FakeLLM(lambda system, user, schema: next(it))


def analysis(*aspects, queries=("page replacement caching",)):
    return ClaimAnalysis(
        kind="topic",
        confidence=0.9,
        aspects=list(aspects) or ["page replacement"],
        queries=list(queries),
        hypothetical_abstract="",
    )


CLAIM = Claim(id="c1", text="page replacement caching policies", kind="topic")


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


async def crawl(index, llm, *, web=(), budget=None, board=None, claim=CLAIM, **kw):
    board = board if board is not None else CandidateBoard(200)
    tb = kw.pop("toolbox", None) or Toolbox(
        index, FakeEmbedder(), list(web), board=board
    )
    res = await run_crawler(
        claim,
        kw.pop("analysis", analysis()),
        tb,
        board,
        llm,
        kw.pop("reranker", FakeReranker()),
        budget or AgentBudget(),
        clock=kw.pop("clock", Clock()),
    )
    return res, board, tb


def tools_of(res):
    return [s.action["tool"] if s.action else None for s in res.steps]


async def test_search_expand_stop(tiny_index):
    llm = scripted(
        act("search_index", query="page replacement caching", k=3),
        act("expand", node="p:1", direction="refs"),
        act("stop"),
    )
    res, board, _ = await crawl(tiny_index, llm)
    assert res.stop_reason == "model"
    assert tools_of(res) == ["search_index", "expand", "stop"]
    assert res.steps[0].tool.tool == "search_index"
    assert res.steps[1].tool.args["node"] == "p:1"
    assert res.steps[2].tool is None
    assert {"p:1", "p:5", "x:W9"} <= {c.node for c in board.top(len(board))}
    # new candidates were reranked against the claim
    assert board.get("p:1").rerank == pytest.approx(0.75)
    assert all(c.rerank is not None for c in board.top(len(board)))
    # the model saw the state: the second prompt names p:1 and the search it ran
    second = llm.calls[1][1]
    assert "p:1" in second and "search_index" in second


async def test_stop_accepted_when_scores_good(tiny_index):
    llm = scripted(
        act("search_index", query="page replacement caching"),
        act("search_index", query="virtual memory paging"),
        act("stop"),
    )
    res, _, _ = await crawl(tiny_index, llm)
    assert res.stop_reason == "model"
    assert tools_of(res) == ["search_index", "search_index", "stop"]
    assert all(s.raw_error is None for s in res.steps)


async def test_invalid_action_repaired_once(tiny_index):
    llm = scripted(
        "this is not json",
        act("search_index", query="page replacement caching"),
        act("stop"),
    )
    res, board, _ = await crawl(tiny_index, llm)
    assert res.stop_reason == "model"
    assert tools_of(res) == ["search_index", "stop"]
    assert res.steps[0].raw_error  # the repaired error is kept in the trace
    assert len(board) > 0
    repair_prompt = llm.calls[1][1]
    assert "invalid" in repair_prompt.lower()


async def test_invalid_twice_stops(tiny_index):
    llm = scripted(
        act("search_index", query="page replacement caching"),
        "garbage",
        json.dumps({"tool": "fly", "args": {}}),
    )
    res, board, _ = await crawl(tiny_index, llm)
    assert res.stop_reason == "invalid_action"
    assert tools_of(res) == ["search_index", None]
    assert res.steps[-1].raw_error and res.steps[-1].tool is None
    assert len(board) > 0  # results so far are kept
    assert len(llm.calls) == 3


async def test_unknown_node_rejected_by_validation(tiny_index):
    llm = scripted(
        act("search_index", query="page replacement caching", k=3),
        act("expand", node="p:999", direction="refs"),
        act("expand", node="p:1", direction="refs"),
        act("stop"),
    )
    res, _, tb = await crawl(tiny_index, llm)
    assert res.stop_reason == "model"
    assert tools_of(res) == ["search_index", "expand", "stop"]
    assert "p:999" in res.steps[1].raw_error
    repair_prompt = llm.calls[2][1]
    assert "p:999" in repair_prompt and "not on the board" in repair_prompt
    # the rejected action never reached the toolbox
    assert [c.args.get("node") for c in tb.calls if c.tool == "expand"] == ["p:1"]


def test_action_arg_validation():
    board = CandidateBoard(10)
    board.add([Candidate("p:1", Paper(title="A"))], "test")

    def check(tool, **args):
        return Action(tool=tool, args=args).checked_args(board)

    assert check("search_index", query="  q  ") == {
        "query": "q",
        "k": 20,
        "use_vector": True,
    }
    assert check("expand", node="p:1", direction="cited_by")["k"] == 20
    assert check("co_cited", nodes=["p:1", "p:1"])["nodes"] == ["p:1"]
    assert check("stop") == {}
    bad = [
        ("search_index", {"query": "   "}),
        ("search_index", {"query": "x" * 201}),
        ("web_search", {"query": ""}),
        ("expand", {"node": "p:1", "direction": "sideways"}),
        ("expand", {"node": "p:2", "direction": "refs"}),
        ("expand", {"direction": "refs"}),
        ("co_cited", {"nodes": []}),
        ("co_cited", {"nodes": ["p:1"] * 21}),
        ("co_cited", {"nodes": ["p:1", "p:7"]}),
        ("read_fulltext", {"node": "p:1", "question": ""}),
        ("search_index", {"query": "q", "k": "many"}),
    ]
    for tool, args in bad:
        with pytest.raises(ValueError):
            check(tool, **args)
    assert Action.model_validate({"tool": "stop", "args": None}).args == {}


async def test_step_budget(tiny_index):
    llm = scripted(
        act("search_index", query="page replacement caching"),
        act("search_index", query="virtual memory"),
        act("stop"),
    )
    res, _, _ = await crawl(tiny_index, llm, budget=AgentBudget(max_steps=2))
    assert res.stop_reason == "steps"
    assert len(res.steps) == 2 and len(llm.calls) == 2


async def test_time_budget(tiny_index):
    clock = Clock()
    board = CandidateBoard(200)
    tb = Toolbox(tiny_index, FakeEmbedder(), [], board=board)
    real = tb.search_index

    async def slow_search(*a, **kw):
        out = await real(*a, **kw)
        clock.t += 61.0
        return out

    tb.search_index = slow_search
    llm = scripted(
        act("search_index", query="page replacement caching"),
        act("search_index", query="virtual memory"),
    )
    res, board, _ = await crawl(tiny_index, llm, board=board, toolbox=tb, clock=clock)
    assert res.stop_reason == "time"
    assert len(res.steps) == 1 and len(llm.calls) == 1
    assert res.steps[0].tool.returned > 0
    assert board.get("p:1") is not None  # the crossing call's candidates are kept


async def test_token_budget(tiny_index):
    llm = scripted(  # FakeLLM counts 10 tokens per call
        act("search_index", query="page replacement caching"),
        act("search_index", query="virtual memory"),
        act("search_index", query="file system"),
    )
    res, board, _ = await crawl(tiny_index, llm, budget=AgentBudget(max_tokens=25))
    assert res.stop_reason == "tokens"
    # calls 1 and 2 (20 tokens) run their tools; call 3 crosses 25 -> not executed
    assert [s.tool is not None for s in res.steps] == [True, True, False]
    assert "tokens" in res.steps[2].raw_error
    assert res.tokens == 30 and len(board) > 0


async def test_concurrent_crawls_count_own_tokens(tiny_index):
    import asyncio

    plans = {
        "claim one about page replacement": [
            act("search_index", query="page replacement"),
            act("search_index", query="caching"),
            act("search_index", query="virtual memory"),
        ],
        "claim two about file systems": [
            act("search_index", query="file system journaling"),
            act("search_index", query="flash storage"),
            act("search_index", query="garbage collection"),
        ],
    }
    queues = {k: iter(v) for k, v in plans.items()}

    def handler(system, user, schema):
        claim = user.split("\n")[0].removeprefix("Claim: ")
        return next(queues[claim])

    llm = FakeLLM(handler)

    async def one(text):
        return await crawl(
            tiny_index,
            llm,
            claim=Claim(id=text, text=text, kind="topic"),
            budget=AgentBudget(max_tokens=25),
        )

    (r1, _, _), (r2, _, _) = await asyncio.gather(*(one(t) for t in plans))
    for r in (r1, r2):  # each crawl sees only its own 10 tokens per call
        assert r.stop_reason == "tokens" and r.tokens == 30
        assert [s.tool is not None for s in r.steps] == [True, True, False]
    assert llm.tokens_used == 60


async def test_budget_checked_between_decision_and_tool(tiny_index):
    clock = Clock()
    replies = iter([act("search_index", query="page replacement caching")])

    def slow_decision(system, user, schema):
        clock.t += 61.0
        return next(replies)

    res, board, tb = await crawl(tiny_index, FakeLLM(slow_decision), clock=clock)
    assert res.stop_reason == "time"
    assert len(res.steps) == 1 and res.steps[0].tool is None
    assert res.steps[0].action["tool"] == "search_index"
    assert tb.calls == [] and len(board) == 0


class ShortReranker:
    async def rerank(self, query, papers):
        return [0.9] if papers else []


async def test_wrong_length_reranker_treated_as_failure(tiny_index):
    llm = scripted(
        act("search_index", query="page replacement caching", k=5),
        act("stop"),
    )
    res, board, _ = await crawl(tiny_index, llm, reranker=ShortReranker())
    assert res.stop_reason == "model"
    assert all(c.rerank is None for c in board.top(len(board)))


async def test_toolbox_must_share_the_board(tiny_index):
    board = CandidateBoard(200)
    tb = Toolbox(tiny_index, FakeEmbedder(), [], board=CandidateBoard(200))
    with pytest.raises(ValueError, match="board"):
        await crawl(tiny_index, scripted(), board=board, toolbox=tb)
    with pytest.raises(ValueError, match="board"):
        await crawl(
            tiny_index,
            scripted(),
            board=board,
            toolbox=Toolbox(tiny_index, FakeEmbedder(), []),
        )


async def test_candidate_budget(tiny_index):
    llm = scripted(
        act("search_index", query="page replacement caching", k=5),
        act("stop"),
    )
    res, board, _ = await crawl(tiny_index, llm, budget=AgentBudget(max_candidates=3))
    assert res.stop_reason == "candidates"
    assert len(res.steps) == 1 and len(board) == 5


UNRELATED = Claim(id="c2", text="quantum annealing hardware", kind="topic")
WEB = Paper(title="Quantum annealing hardware", doi="10.1/qa", year=2019)


async def test_corrective_rule_refuses_early_stop(tiny_index):
    llm = scripted(
        act("search_index", query="quantum annealing"),
        act("search_index", query="annealing hardware"),
        act("stop"),
        act("web_search", query="quantum annealing hardware"),
        act("stop"),
    )
    web = FakeSource("openalex", {"quantum annealing hardware": [WEB]})
    res, board, _ = await crawl(
        tiny_index,
        llm,
        web=[web],
        claim=UNRELATED,
        analysis=analysis("quantum annealing", queries=("quantum annealing",)),
    )
    assert res.stop_reason == "model"
    assert tools_of(res) == [
        "search_index",
        "search_index",
        "stop",
        "web_search",
        "stop",
    ]
    assert "refused" in res.steps[2].raw_error
    assert res.steps[2].tool is None
    assert "refused" in llm.calls[3][1].lower()  # the model was told why
    assert res.steps[3].tool.tool == "web_search" and res.steps[3].tool.new == 1
    assert board.get("w:doi:10.1/qa").rerank == pytest.approx(1.0)


async def test_corrective_rule_forces_web_search_on_second_stop(tiny_index):
    llm = scripted(
        act("search_index", query="quantum annealing"),
        act("search_index", query="annealing hardware"),
        act("stop"),
        act("stop"),
    )
    web = FakeSource("openalex", {"quantum annealing": [WEB]})
    res, board, _ = await crawl(
        tiny_index,
        llm,
        web=[web],
        claim=UNRELATED,
        analysis=analysis("quantum annealing", queries=("quantum annealing",)),
    )
    assert res.stop_reason == "model"
    assert tools_of(res) == ["search_index", "search_index", "stop", "web_search"]
    assert res.steps[-1].tool.tool == "web_search"
    assert "forced" in res.steps[-1].raw_error
    assert board.get("w:doi:10.1/qa") is not None


async def test_forced_web_search_falls_back_to_claim_text(tiny_index):
    llm = scripted(
        act("search_index", query="quantum annealing"),
        act("search_index", query="annealing hardware"),
        act("stop"),
        act("stop"),
    )
    web = FakeSource("openalex", {UNRELATED.text: [WEB]})
    res, board, _ = await crawl(
        tiny_index,
        llm,
        web=[web],
        claim=UNRELATED,
        analysis=analysis("quantum annealing", queries=("   ",)),
    )
    assert res.steps[-1].tool.args["query"] == UNRELATED.text
    assert board.get("w:doi:10.1/qa") is not None


async def test_rewritten_query_satisfies_corrective_rule(tiny_index):
    llm = scripted(
        act("search_index", query="quantum annealing"),
        act("search_index", query="annealing hardware"),
        act("search_index", query="adiabatic qubit processor"),
        act("stop"),
    )
    res, _, _ = await crawl(
        tiny_index,
        llm,
        claim=UNRELATED,
        analysis=analysis("quantum annealing", queries=("quantum annealing",)),
    )
    assert res.stop_reason == "model"
    assert tools_of(res)[-1] == "stop" and res.steps[-1].raw_error is None


async def test_no_reranker_runs(tiny_index):
    llm = scripted(act("search_index", query="page replacement caching"), act("stop"))
    res, board, _ = await crawl(tiny_index, llm, reranker=None)
    assert res.stop_reason == "model"
    assert all(c.rerank is None for c in board.top(len(board)))


def test_summary_length_bound():
    board = CandidateBoard(200)
    long = "A very long title about cache eviction policies and their tail latency " * 3
    board.add(
        [
            Candidate(
                f"p:{100000 + i}",
                Paper(title=f"{long} {i}"),
                hybrid=i / 200,
                rerank=i / 200,
            )
            for i in range(200)
        ],
        "search_index",
    )
    a = analysis(*(f"aspect number {i} " * 6 for i in range(4)))
    calls = [
        ToolCallTrace(
            tool="search_index",
            args={"query": "q" * 200, "k": 20},
            returned=20,
            new=20,
            note="vectors missing; keyword search only",
        ),
        ToolCallTrace(
            tool="co_cited", args={"nodes": [f"p:{i}" for i in range(20)]}, new=3
        ),
        ToolCallTrace(tool="expand", args={"node": "p:1", "direction": "refs"}),
        ToolCallTrace(tool="web_search", args={"query": "w" * 200}, new=9),
    ]
    scores = {
        asp: {f"p:{100000 + i}": i / 200 for i in range(200)} for asp in a.aspects
    }
    s = summarize_state(board, a, calls, BudgetLeft(6, 42.0, 21000), scores)
    assert len(s) <= 1500
    assert "200" in s and "p:100199" in s  # count and the best node
    assert "co_cited" in s and "web_search" in s and "expand" in s
    assert "q" * 30 not in s  # only the last 3 calls are listed
    assert "credits" in s
    assert "21000" in s and "42" in s


def test_summary_keeps_top_node_ids_intact():
    board = CandidateBoard(200)
    ids = [
        f"w:doi:10.1145/3600006.36131{i:02d}-a-very-long-doi-suffix-segment"
        for i in range(10)
    ]
    board.add(
        [
            Candidate(n, Paper(title="T " * 80, doi=f"10.1/{i}"), rerank=0.9 - i / 100)
            for i, n in enumerate(ids)
        ]
        + [Candidate(f"p:{i}", Paper(title="U " * 80), rerank=0.1) for i in range(150)],
        "web_search",
    )
    a = analysis(*("an extremely long aspect description " * 8 for _ in range(4)))
    calls = [
        ToolCallTrace(tool="co_cited", args={"nodes": ids}, note="n" * 300)
        for _ in range(3)
    ]
    scores = {asp: dict.fromkeys(ids, 0.5) for asp in a.aspects}
    s = summarize_state(board, a, calls, BudgetLeft(6, 42.0, 21000), scores)
    assert len(s) <= 1500
    lines = s.splitlines()
    for n in ids:
        assert any(line.startswith(n + " ") for line in lines), n


def test_agent_budget_defaults():
    b = Settings().agent
    assert (b.max_steps, b.max_candidates, b.max_seconds, b.max_tokens) == (
        8,
        200,
        60.0,
        30_000,
    )
    assert b.low_score == 0.3


async def test_corrective_rule_without_reranker(tiny_index):
    """No rerank scores (reranker missing or failing) count as low after two searches."""
    llm = scripted(
        act("search_index", query="page replacement caching"),
        act("search_index", query="virtual memory paging"),
        act("stop"),
        act("search_index", query="buffer cache eviction"),
        act("stop"),
    )
    res, board, _ = await crawl(tiny_index, llm, reranker=None)
    assert res.stop_reason == "model"
    assert tools_of(res) == [
        "search_index",
        "search_index",
        "stop",
        "search_index",
        "stop",
    ]
    assert "refused" in res.steps[2].raw_error
    assert all(c.rerank is None for c in board.top(len(board)))


def test_action_k_clamped_and_top_level_args_lifted():
    """Local models often put args at the top level or ask for k=50 (M6)."""
    board = CandidateBoard(10)
    board.add([Candidate("p:1", Paper(title="A"))], "test")

    def check(**data):
        return Action.model_validate(data).checked_args(board)

    assert check(tool="search_index", args={"query": "q", "k": 0})["k"] == 1
    assert check(tool="search_index", args={"query": "q", "k": 50})["k"] == 20
    assert check(tool="co_cited", args={"nodes": ["p:1"], "k": 99})["k"] == 20
    assert check(tool="suggest_papers", args={"k": 50})["k"] == 10
    assert check(tool="suggest_papers", args={"k": 3})["k"] == 3
    assert check(tool="search_index", query="cache admission") == {
        "query": "cache admission",
        "k": 20,
        "use_vector": True,
    }
    assert check(tool="expand", node="p:1", direction="refs", args={"k": 5}) == {
        "node": "p:1",
        "direction": "refs",
        "k": 5,
    }
    assert check(tool="co_cited", nodes=["p:1"])["nodes"] == ["p:1"]
    # args given in both places: the ones inside `args` win
    assert check(tool="web_search", query="top", args={"query": "inner"}) == {
        "query": "inner",
        "k": 10,
    }
