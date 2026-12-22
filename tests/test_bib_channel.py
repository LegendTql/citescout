"""The draft's bibliography as a search channel (slots.use_bib)."""

from fakes import FakeEmbedder

from citescout.agent.tools import Candidate, CandidateBoard, Toolbox
from citescout.config import Settings
from citescout.models import Paper
from citescout.pipeline.context import ProjectContext
from citescout.pipeline.local import BIB_IN, _select
from citescout.pipeline.open_slots import bib_nodes


def test_resolve_entries_by_title(tiny_index):
    entries = {
        "a": {"title": "Kernel bypass IO", "year": "2020"},
        "b": {"title": "{Flash Storage Wear}"},
        "c": {"title": "A Paper That Is Not There At All"},
        "d": {"title": "kernel bypass io"},  # same paper again
    }
    assert tiny_index.resolve_entries(entries) == ["p:9", "p:7"]


def test_rank_within_keeps_to_the_given_nodes(tiny_index):
    got = tiny_index.rank_within("flash wear in storage", ["p:7", "p:9", "p:3"], 5)
    assert got[0] == "p:7" and set(got) <= {"p:7", "p:9", "p:3"}
    assert tiny_index.rank_within("flash", [], 5) == []


def test_bib_links_both_directions(tiny_index):
    # p1 and p2 cite p5; p5 cites p6
    links = tiny_index.bib_links(["p:5"], ["p:1", "p:2", "p:6", "p:7"])
    assert links == {"p:1": 1, "p:2": 1, "p:6": 1}


async def test_search_bib_returns_matching_bibliography_papers(tiny_index):
    tb = Toolbox(tiny_index, FakeEmbedder(), [], board=CandidateBoard(50))
    res = await tb.search_bib("flash storage wear", ["p:7", "p:9"], 1)
    assert [c.node for c in res.candidates] == ["p:7"]
    assert all("bib" in c.found_by for c in res.candidates)
    excl = Toolbox(
        tiny_index, FakeEmbedder(), [], exclude={"p:7"}, board=CandidateBoard(50)
    )
    assert "p:7" not in [
        c.node
        for c in (
            await excl.search_bib("flash storage wear", ["p:7", "p:9"], 2)
        ).candidates
    ]


def test_select_reserves_places_for_bibliography_papers():
    def c(node, hybrid, bib=0):
        x = Candidate(node, Paper(title=node), hybrid=hybrid)
        x.bib = bib
        return x

    cands = [c(f"h{i}", 1.0 - i / 100) for i in range(10)] + [
        c("in_bib", 0.01, bib=BIB_IN),
        c("linked", 0.02, bib=1),
    ]
    picked = [x.node for x in _select(cands, 5, bib_reserve=1)]
    assert "in_bib" in picked and "linked" not in picked and len(picked) == 5
    picked = [x.node for x in _select(cands, 5, bib_reserve=2)]
    assert {"in_bib", "linked"} <= set(picked)
    assert "in_bib" not in [x.node for x in _select(cands, 5)]


class _Deps:
    def __init__(self, index):
        self.index = index


async def test_bib_nodes_only_when_switched_on(tiny_index):
    ctx = ProjectContext(entries={"a": {"title": "Kernel bypass IO", "year": "2020"}})
    on = Settings()
    on.slots.use_bib = True
    off = Settings()
    off.slots.use_bib = False
    assert await bib_nodes(ctx, _Deps(tiny_index), off) == ()
    assert await bib_nodes(None, _Deps(tiny_index), on) == ()
    assert await bib_nodes(ctx, _Deps(tiny_index), on) == ("p:9",)
    assert await bib_nodes(ctx, _Deps(None), on) == ()
    assert await bib_nodes(ctx, None, on) == ()
