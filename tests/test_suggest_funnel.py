import re

from fakes import FakeReranker, quoting_judge
from test_local_pipeline import BELADY, CLAIM, make_deps

from citescout.agent.tools import Candidate, CandidateBoard
from citescout.config import Settings
from citescout.models import ClaimAnalysis, ClaimTrace, Paper
from citescout.pipeline.local import shared_tail

ANALYSIS = ClaimAnalysis(
    kind="topic", confidence=0.9, aspects=[], queries=[], hypothetical_abstract=""
)


def paper(i, text="page replacement caching"):
    return Paper(
        title=f"{text} {i}",
        doi=f"10.9/{i}",
        abstract=f"We study {text} {i} in systems.",
        source="external",
        year=2020,
        openalex_id=f"W{i}",
    )


def cand(i, hybrid=0.0, found_by=(), text="page replacement caching"):
    return Candidate(f"x:W{i}", paper(i, text), found_by=set(found_by), hybrid=hybrid)


class SuggestLowReranker(FakeReranker):
    async def rerank(self, query, papers):
        return [0.0 if "zzz" in p.title else 0.9 for p in papers]


def judged_titles(judge):
    return [
        t
        for _, u, _ in judge.calls
        for t in re.findall(r"^P\d+\nTitle: (.*)$", u, re.MULTILINE)
    ]


def test_board_never_evicts_suggested_first():
    board = CandidateBoard(3)
    board.add([cand(0, 0.0, {"suggest"}, "zzz")], "suggest")
    for i in range(1, 6):
        board.add([cand(i, i / 10)], "search_index")
    assert "x:W0" in {c.node for c in board.all()}
    assert len(board) == 3


async def run(board, records, reranker=None, max_candidates=2):
    deps = make_deps(None, records=records)
    deps.reranker = reranker or SuggestLowReranker()
    deps.judge_llm = quoting_judge()
    s = Settings()
    s.reranker.max_candidates = max_candidates
    trace = ClaimTrace()
    recs = await shared_tail(CLAIM, ANALYSIS, board, deps, s, trace)
    return recs, trace, deps.judge_llm


async def test_shared_tail_judges_suggested_outside_rerank_top():
    board = CandidateBoard(20)
    board.add([cand(i, 0.5) for i in range(1, 5)], "search_index")
    board.add([cand(i, 0.0, {"suggest"}, "zzz") for i in (7, 8)], "suggest")
    _, trace, judge = await run(board, [paper(7, "zzz"), paper(8, "zzz")])
    titles = judged_titles(judge)
    assert "zzz 7" in titles and "zzz 8" in titles
    assert trace.suggest_funnel.matched == 2
    assert trace.suggest_funnel.judged == 2


async def test_suggested_duplicate_of_search_hit_judged_once():
    board = CandidateBoard(20)
    board.add([cand(1, 0.5)], "search_index")
    board.add([cand(1, 0.0)], "suggest")
    board.add([cand(2, 0.4)], "search_index")
    _, trace, judge = await run(board, [paper(1)])
    assert judged_titles(judge).count(paper(1).title) == 1
    assert trace.suggest_funnel.judged == 1


async def test_funnel_counts_recommended():
    board = CandidateBoard(20)
    board.add([cand(1, 0.5), cand(2, 0.4)], "search_index")
    board.add([cand(7, 0.0, {"suggest"}, "zzz")], "suggest")
    recs, trace, _ = await run(board, [paper(7, "zzz"), BELADY])
    f = trace.suggest_funnel
    assert (f.matched, f.judged, f.accepted, f.recommended) == (1, 1, 1, 1)
    assert f.recommended_nodes == ["x:W7"]
    assert [r.paper.key for r in recs] == ["doi:10.9/7"]


async def test_no_funnel_without_suggestions():
    board = CandidateBoard(20)
    board.add([cand(1, 0.5)], "search_index")
    _, trace, _ = await run(board, [])
    assert trace.suggest_funnel is None
