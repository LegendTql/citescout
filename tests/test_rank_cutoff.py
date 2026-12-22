from datetime import date

from fakes import quoting_judge
from test_local_pipeline import CLAIM, make_deps

from citescout.agent.tools import Candidate, CandidateBoard
from citescout.config import RankingWeights, Settings
from citescout.models import ClaimAnalysis, ClaimTrace, Paper
from citescout.pipeline.local import shared_tail
from citescout.pipeline.rank import CUTOFF_COUNTS_NOTE, cutoff_weights


def test_cutoff_weights_moves_citation_weight_to_in_field():
    trace = ClaimTrace()
    w = RankingWeights(citations=0.2, in_field=0.25)
    out = cutoff_weights(w, trace)
    assert out.citations == 0.0
    assert out.in_field == 0.45
    cutoff_weights(out, trace)
    assert trace.notes.count(CUTOFF_COUNTS_NOTE) == 1


class FakeIndex:
    def __init__(self):
        self.calls = []

    def in_field_before(self, nodes, published_before, exclude):
        self.calls.append((list(nodes), published_before, set(exclude)))
        return {"p:1": 50, "p:2": 0}

    def scores(self, node):
        raise AssertionError("today's counts must not be read under a cutoff")


def _cand(i, hybrid=0.5):
    p = Paper(
        title=f"page replacement caching {i}",
        doi=f"10.9/{i}",
        abstract=f"We study page replacement caching {i}.",
        source="external",
        openalex_id=f"W{i}",
        year=2000 if i == 1 else 2020,  # p:2 is newer, p:1 is cited more
    )
    return Candidate(f"p:{i}", p, hybrid=hybrid)


async def test_shared_tail_uses_cutoff_counts():
    deps = make_deps(None, records=[_cand(1).paper, _cand(2).paper], reranker=False)
    deps.index = idx = FakeIndex()
    deps.judge_llm = quoting_judge()
    board = CandidateBoard(10)
    board.add([_cand(2, 0.51), _cand(1)], "search_index")
    trace = ClaimTrace()
    analysis = ClaimAnalysis(
        kind="topic", confidence=0.9, aspects=[], queries=[], hypothetical_abstract=""
    )
    recs = await shared_tail(
        CLAIM,
        analysis,
        board,
        deps,
        Settings(),
        trace,
        published_before=date(2020, 1, 1),
    )
    assert CUTOFF_COUNTS_NOTE in trace.notes
    assert idx.calls and idx.calls[0][1] == date(2020, 1, 1)
    assert [r.paper.doi for r in recs][:2] == ["10.9/1", "10.9/2"]
