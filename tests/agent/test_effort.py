"""Effort levels: the pick from the first route's result, turn limits, no-progress stop."""

import pytest
from fakes import FakeEmbedder, FakeLLM
from test_slot_agent import _act, _prior, _slot, idx  # noqa: F401

from citescout.agent import slot_agent
from citescout.agent.effort import EFFORT_TURNS, pick_effort
from citescout.agent.slot_agent import run_slot_agent
from citescout.agent.tools import Toolbox
from citescout.config import SlotsConfig
from citescout.llm import ToolCall, ToolTurn
from citescout.models import Paper
from citescout.pipeline.things import EmptyContextIndex
from citescout.slot_models import CiteSlot, PageSuggestion, SlotCandidate, SlotResult


@pytest.fixture(autouse=True)
def _no_last_step(monkeypatch):
    """These tests are about the turn budget and the no-progress rule themselves. The
    forced last step that follows a used-up budget (on by default, tested in
    test_slot_agent_tools.py) is switched off here."""
    from citescout.agent import slot_agent

    monkeypatch.setattr(slot_agent._Session, "wants_last_step", lambda self: False)


def _res(slot, cands=0, pages=0, status="none_found"):
    cs = [
        SlotCandidate.model_construct(
            rec=type("R", (), {"paper": Paper(title=f"T{i}")})()
        )
        for i in range(cands)
    ]
    ps = [
        PageSuggestion(
            title="p", url=f"http://x/{i}", raw_reference="r", times_cited=2, bibtex=""
        )
        for i in range(pages)
    ]
    return SlotResult(slot=slot, status=status, candidates=cs, pages=ps)


def _s(attaches, role="use", thing="Zorp"):
    return CiteSlot(
        id="s",
        anchor_text=thing,
        span=(0, 4),
        attaches_to=attaches,
        role=role,
        thing=thing,
        property="",
        form="single",
    )


OPEN = ("claim", "fact", "class", "described_work")
SENT = "We build on Zorp for logging."


@pytest.mark.parametrize(
    "attaches,cands,pages,want",
    [
        ("name", 0, 1, "low"),  # the first route already returned pages
        ("name", 2, 1, "low"),
        ("authors", 2, 0, "low"),  # one more look is enough
        ("authors", 0, 0, "high"),
        ("name", 0, 0, "high"),  # a name with nothing
        ("name", 3, 0, "medium"),
        ("term", 0, 0, "high"),
        ("claim", 0, 0, "high"),  # open-type, no candidate
        ("fact", 0, 0, "high"),
        ("class", 0, 0, "high"),
        ("described_work", 0, 0, "high"),
        ("claim", 0, 1, "high"),  # pages do not make an open-type slot easy
        ("claim", 2, 0, "medium"),
        ("fact", 1, 0, "medium"),
    ],
)
def test_pick_effort_table(attaches, cands, pages, want):
    slot = _s(attaches, role="background" if attaches in OPEN else "use")
    assert pick_effort(slot, _res(slot, cands, pages), SENT) == want


def test_pick_effort_never_low_without_candidate_and_page():
    for att in ("name", "authors", "term", *OPEN):
        slot = _s(att, role="background" if att in OPEN else "use")
        assert pick_effort(slot, _res(slot), SENT) != "low"


def test_levels_are_two_four_six():
    assert EFFORT_TURNS == {"low": 2, "medium": 4, "high": 6}


def test_agent_effort_config_default():
    assert SlotsConfig().agent_effort == "auto"
    with pytest.raises(ValueError):
        SlotsConfig(agent_effort="max")


# --- turn limits (both protocols) ------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset():
    slot_agent.reset_tools_fallback()
    yield
    slot_agent.reset_tools_fallback()


# by_authors results: Ongaro -> p:1, Ousterhout -> p:1 + p:2, Wang -> p:3
NEW = ["Ongaro", "Ousterhout", "Wang"]  # each shows a record not seen before
SAME = "Ongaro"  # after NEW, shows nothing new


def _tools_llm(surnames):
    return FakeLLM(
        lambda s, u, sc: "",
        tool_turns=[
            ToolTurn(
                text="",
                calls=[ToolCall(id=f"i{i}", name="by_authors", args={"surnames": [n]})],
            )
            for i, n in enumerate(surnames)
        ],
    )


def _json_llm(surnames):
    it = iter([_act("by_authors", surnames=[n]) for n in surnames])
    return FakeLLM(lambda s, u, sc: next(it))


async def _go(llm, index, effort=None, cfg=None, protocol="tools"):
    if protocol == "json":
        slot_agent._no_tools = True
    return await run_slot_agent(
        _slot(),
        "We use the Raft of Ongaro and Ousterhout.",
        Toolbox(index, FakeEmbedder(), []),
        llm,
        EmptyContextIndex(),
        cfg or SlotsConfig(),
        prior=_prior(),
        effort=effort,
    )


@pytest.mark.parametrize("protocol", ["tools", "json"])
@pytest.mark.parametrize("effort,turns", [("low", 2), ("medium", 4), ("high", 6)])
async def test_turn_limit_per_level(idx, protocol, effort, turns):  # noqa: F811
    seq = [*NEW, SAME, SAME, SAME, SAME]
    llm = _tools_llm(seq) if protocol == "tools" else _json_llm(seq)
    out = await _go(llm, idx, effort, protocol=protocol)
    assert out.use.steps == turns and out.use.stopped == "steps"
    assert out.use.effort == effort
    first = (
        llm.tool_calls_seen[0][1]["content"] if protocol == "tools" else llm.calls[0][1]
    )
    assert f"You have {turns} turns." in first


async def test_none_effort_uses_max_steps_and_ceiling(idx):  # noqa: F811
    out = await _go(
        _tools_llm([*NEW, SAME, SAME, SAME]), idx, None, SlotsConfig(agent_max_steps=3)
    )
    assert out.use.steps == 3 and out.use.effort == ""
    out = await _go(
        _tools_llm([*NEW, SAME, SAME, SAME]),
        idx,
        "high",
        SlotsConfig(agent_max_steps=3),
    )
    assert out.use.steps == 3  # min(6, 3)


# --- no-progress stop -------------------------------------------------------------------


async def test_no_progress_tools_hint_then_stop(idx):  # noqa: F811
    # turn 1 shows a record; turns 2-3 repeat it (hint), turn 4 too (stop)
    llm = _tools_llm([SAME] * 7)
    out = await _go(llm, idx, "high")
    assert out.use.stopped == "no_progress"
    assert out.use.steps == 4 and len(llm.tool_calls_seen) == 4
    hint = "nothing new in the last two turns: answer with what you have or give up"
    assert not any(hint in str(m.get("content")) for m in llm.tool_calls_seen[2])
    assert hint in str(llm.tool_calls_seen[3][-1]["content"])
    assert llm.tool_calls_seen[3][-1]["role"] == "user"


async def test_no_progress_json_hint_then_stop(idx):  # noqa: F811
    llm = _json_llm([SAME] * 7)
    out = await _go(llm, idx, "high", protocol="json")
    assert out.use.stopped == "no_progress" and out.use.steps == 4
    hint = "nothing new in the last two turns: answer with what you have or give up"
    assert hint not in llm.calls[2][1] and hint in llm.calls[3][1]


async def test_new_result_resets_the_count(idx):  # noqa: F811
    seq = ["Ongaro", "Ongaro", "Ousterhout", "Ongaro", "Ongaro", "Wang"]
    out = await _go(_json_llm(seq), idx, "high", protocol="json")
    assert out.use.stopped == "steps" and out.use.steps == 6


async def test_read_of_a_seen_record_shows_nothing_new(idx):  # noqa: F811
    it = iter(
        [_act("by_authors", surnames=["Ongaro"])] + [_act("read", node="p:1")] * 6
    )
    out = await _go(FakeLLM(lambda s, u, sc: next(it)), idx, "high", protocol="json")
    assert out.use.stopped == "no_progress" and out.use.steps == 4


async def test_limit_reached_is_steps_not_no_progress(idx):  # noqa: F811
    out = await _go(_tools_llm([SAME] * 7), idx, "low")
    assert out.use.stopped == "steps" and out.use.steps == 2


async def test_rejected_answer_alone_is_not_a_stale_turn(idx):  # noqa: F811
    """Verifier rejections leave the count unchanged (they are not 'nothing new')."""
    from citescout.agent.slot_agent import Verdict

    async def reject(slot, sentence, papers, pages=()):
        return Verdict(accept=False, reason="no")

    seq = [
        _act("by_authors", surnames=["Ongaro"]),
        _act("answer", nodes=["p:1"], why="w"),  # rejected
        _act("answer", nodes=["p:1"], why="w"),  # rejected
        _act("by_authors", surnames=["Ongaro"]),
        _act("give_up", why="x"),
    ]
    it = iter(seq)
    slot_agent._no_tools = True
    out = await run_slot_agent(
        _slot(),
        "s",
        Toolbox(idx, FakeEmbedder(), []),
        FakeLLM(lambda s, u, sc: next(it)),
        EmptyContextIndex(),
        SlotsConfig(),
        prior=_prior(),
        verifier=reject,
        effort="high",
    )
    # stale: 0, (rejected: unchanged) x2, 1 -> never reaches 3
    assert out.use.stopped == "give_up" and out.use.rejections == 2


def test_a_term_no_earlier_paper_cites_gets_a_short_look():
    term = _s("term")
    assert pick_effort(term, _res(term), SENT, cited=False) == "low"
    assert pick_effort(term, _res(term), SENT, cited=True) == "high"
    assert pick_effort(term, _res(term), SENT) == "high"  # not known
    name = _s("name")
    assert pick_effort(name, _res(name), SENT, cited=False) == "high"
