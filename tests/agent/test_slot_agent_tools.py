"""The slot agent on native tool calls (several calls per turn, run in parallel)."""

import asyncio

import pytest
from fakes import FakeEmbedder, FakeLLM, FakeSource
from test_slot_agent import _prior, _slot, idx  # noqa: F401

from citescout.agent import slot_agent
from citescout.agent.slot_agent import run_slot_agent
from citescout.agent.tools import Toolbox
from citescout.config import SlotsConfig
from citescout.llm import ToolCall, ToolsUnsupported, ToolTurn
from citescout.models import Paper
from citescout.pipeline.things import EmptyContextIndex


@pytest.fixture(autouse=True)
def _tools_on():
    slot_agent.reset_tools_fallback()
    yield
    slot_agent.reset_tools_fallback()


def _c(tool, id_=None, **args):
    return ToolCall(id=id_ or f"id_{tool}", name=tool, args=args)


def _turn(*calls, text=""):
    return ToolTurn(text=text, calls=list(calls))


def _json_llm(replies):
    it = iter(replies)
    return FakeLLM(lambda s, u, sc: next(it))


async def _run(
    turns,
    index,
    *,
    cfg=None,
    web=(),
    llm=None,
    tools=None,
    fulltext=None,
    page_lookup=None,
):
    tools = tools or Toolbox(index, FakeEmbedder(), list(web))
    llm = llm or FakeLLM(lambda s, u, sc: "", tool_turns=turns)
    out = await run_slot_agent(
        _slot(),
        "We use the Raft of Ongaro and Ousterhout.",
        tools,
        llm,
        EmptyContextIndex(),
        cfg or SlotsConfig(),
        prior=_prior(),
        fulltext=fulltext,
        page_lookup=page_lookup,
    )
    return out, llm, tools


async def test_two_lookups_in_one_turn_then_answer(idx):  # noqa: F811
    out, llm, _ = await _run(
        [
            _turn(
                _c("by_authors", "a", surnames=["Ongaro"]),
                _c("lookup_name", "b", name="RAMCloud"),
                text="look",
            ),
            _turn(_c("answer", "c", nodes=["p:1"], why="w")),
        ],
        idx,
    )
    assert out.nodes == ["p:1"] and out.use.stopped == "answer"
    assert out.use.steps == 2
    assert out.use.tools == ["by_authors", "lookup_name", "answer"]
    assert [s.thought for s in out.steps] == ["look", "", ""]
    assert not llm.calls  # the JSON protocol was not used
    second = llm.tool_calls_seen[1]
    assistant = second[2]
    assert assistant["role"] == "assistant"
    assert [t["id"] for t in assistant["tool_calls"]] == ["a", "b"]
    assert assistant["tool_calls"][0]["function"]["name"] == "by_authors"
    tool_msgs = [m for m in second if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["a", "b"]
    assert "p:1" in tool_msgs[0]["content"]


async def test_at_most_three_calls_run(idx):  # noqa: F811
    calls = [_c("search", f"i{i}", query=f"q{i}") for i in range(5)]
    out, llm, _ = await _run([_turn(*calls), _turn(_c("give_up", "g", why="no"))], idx)
    assert out.use.tools == ["search"] * 3 + ["give_up"]
    msgs = [m for m in llm.tool_calls_seen[1] if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in msgs] == [f"i{i}" for i in range(5)]
    assert all("not run: at most 3 tools per turn" in m["content"] for m in msgs[3:])
    assert out.use.steps == 2 and len(out.steps) == 4


async def test_max_parallel_config(idx):  # noqa: F811
    calls = [_c("search", f"i{i}", query=f"q{i}") for i in range(3)]
    out, _, _ = await _run(
        [_turn(*calls), _turn(_c("give_up", "g"))],
        idx,
        cfg=SlotsConfig(agent_max_parallel=1),
    )
    assert out.use.tools == ["search", "give_up"]


async def test_answer_with_other_call_does_not_end(idx):  # noqa: F811
    out, llm, _ = await _run(
        [
            _turn(
                _c("by_authors", "a", surnames=["Ongaro"]),
                _c("answer", "b", nodes=["p:1"]),
            ),
            _turn(_c("answer", "c", nodes=["p:1"], why="w")),
        ],
        idx,
    )
    assert out.use.steps == 2 and out.nodes == ["p:1"]
    msgs = [m for m in llm.tool_calls_seen[1] if m["role"] == "tool"]
    assert "not run: call answer alone" in msgs[1]["content"]
    assert out.use.tools == ["by_authors", "answer"]


async def test_unseen_node_dropped(idx):  # noqa: F811
    out, llm, _ = await _run(
        [
            _turn(_c("answer", "a", nodes=["p:2"])),
            _turn(_c("give_up", "b", why="x")),
        ],
        idx,
    )
    # p:2 was never shown (the prior candidate has no index id): the step counts
    assert out.nodes == [] and out.use.steps == 2 and out.use.stopped == "give_up"
    tool_msg = next(m for m in llm.tool_calls_seen[1] if m["role"] == "tool")
    assert "not from a tool result: p:2" in tool_msg["content"]


async def test_unseen_dropped_from_answer_after_seen(idx):  # noqa: F811
    out, _, _ = await _run(
        [
            _turn(_c("by_authors", "a", surnames=["Ongaro"])),
            _turn(_c("answer", "b", nodes=["p:1", "p:99"], why="w")),
        ],
        idx,
    )
    assert out.nodes == ["p:1"]
    assert "dropped unseen: p:99" in out.steps[-1].observation


async def test_turn_budget(idx):  # noqa: F811
    turns = [_turn(_c("search", "i", query="raft"), _c("read", "r", node="p:1"))]
    out, llm, _ = await _run(turns * 5, idx, cfg=SlotsConfig(agent_max_steps=2))
    assert out.use.stopped == "steps" and out.use.steps == 2
    assert len(llm.tool_calls_seen) == 2


async def test_no_call_turn_costs_a_step(idx):  # noqa: F811
    out, llm, _ = await _run(
        [_turn(text="hmm"), _turn(_c("give_up", "g", why="x"))], idx
    )
    assert out.use.steps == 2 and out.use.stopped == "give_up"
    last = llm.tool_calls_seen[1][-1]
    assert last["role"] == "user" and "tool" in last["content"]


async def test_bad_args_and_unknown_tool(idx):  # noqa: F811
    _out, llm, _ = await _run(
        [
            _turn(
                ToolCall(id="a", name="search", bad_args="{oops"),
                _c("search", "b", query=""),
                _c("nope", "c"),
            ),
            _turn(_c("give_up", "g")),
        ],
        idx,
    )
    msgs = [m for m in llm.tool_calls_seen[1] if m["role"] == "tool"]
    assert len(msgs) == 3
    assert all(m["content"].startswith("invalid action") for m in msgs)


async def test_two_web_searches_in_one_turn(idx):  # noqa: F811
    p = Paper(title="Web Paper", doi="10.1/w", authors=["A B"])
    src = FakeSource("s", {"q": [p]})
    _out, llm, tools = await _run(
        [
            _turn(_c("web_search", "a", query="q"), _c("web_search", "b", query="q")),
            _turn(_c("give_up", "g")),
        ],
        idx,
        web=[src],
    )
    msgs = [m for m in llm.tool_calls_seen[1] if m["role"] == "tool"]
    obs = sorted(m["content"] for m in msgs)
    assert sum("web search already used" in o for o in obs) == 1
    assert tools.web_searches == 1


async def test_calls_run_concurrently(idx):  # noqa: F811
    tools = Toolbox(idx, FakeEmbedder(), [])
    running = 0
    peak = 0
    real = tools.search_index

    async def slow(*a, **k):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.01)
        running -= 1
        return await real(*a, **k)

    tools.search_index = slow
    await _run(
        [
            _turn(_c("search", "a", query="raft"), _c("search", "b", query="ram")),
            _turn(_c("give_up", "g")),
        ],
        idx,
        tools=tools,
    )
    assert peak == 2


async def test_tools_unsupported_falls_back_to_json(idx, caplog):  # noqa: F811
    llm = FakeLLM(
        lambda s, u, sc: next(replies),
        tool_turns=[ToolsUnsupported("no tools")],
    )
    replies = iter(
        [
            '{"thought":"t","tool":"by_authors","args":{"surnames":["Ongaro"]}}',
            '{"thought":"t","tool":"answer","args":{"nodes":["p:1"],"why":"w"}}',
        ]
    )
    out, llm, _ = await _run(None, idx, llm=llm)
    assert out.nodes == ["p:1"] and out.use.tools == ["by_authors", "answer"]
    assert len(llm.tool_calls_seen) == 1 and len(llm.calls) == 2
    # the rest of the process stays on the JSON protocol
    replies2 = iter(['{"thought":"t","tool":"give_up","args":{"why":"x"}}'])
    llm2 = FakeLLM(lambda s, u, sc: next(replies2))
    out2, llm2, _ = await _run(None, idx, llm=llm2)
    assert out2.use.stopped == "give_up" and not llm2.tool_calls_seen


async def test_other_errors_do_not_set_the_flag(idx):  # noqa: F811
    llm = FakeLLM(lambda s, u, sc: "", tool_turns=[RuntimeError("boom")])
    out, _, _ = await _run(None, idx, llm=llm)
    assert out.use.stopped == "error"
    assert slot_agent.tools_protocol_available() is True


async def test_llm_without_complete_tools_uses_json(idx):  # noqa: F811
    class Plain:
        tokens_used = 0

        async def complete_json(self, system, user, schema):
            return schema.model_validate_json(
                '{"thought":"t","tool":"give_up","args":{"why":"x"}}'
            )

    out, _, _ = await _run(None, idx, llm=Plain())
    assert out.use.stopped == "give_up"


async def test_json_protocol_never_calls_complete_tools(idx):  # noqa: F811
    llm = _json_llm(['{"thought":"t","tool":"give_up","args":{"why":"x"}}'])
    llm.tool_turns = [_turn(_c("give_up"))]
    out, llm, _ = await _run(None, idx, llm=llm, cfg=SlotsConfig(agent_protocol="json"))
    assert out.use.stopped == "give_up" and not llm.tool_calls_seen


async def test_bad_args_are_not_echoed_in_history(idx):  # noqa: F811
    raw = "{oops " + "x" * 400
    _out, llm, _ = await _run(
        [
            _turn(ToolCall(id="a", name="search", bad_args=raw)),
            _turn(_c("give_up", "g")),
        ],
        idx,
    )
    second = llm.tool_calls_seen[1]
    assistant = next(m for m in second if m["role"] == "assistant")
    assert assistant["tool_calls"][0]["function"]["arguments"] == "{}"
    tool_msg = next(m for m in second if m["role"] == "tool")
    assert tool_msg["content"].startswith("invalid action")
    assert "{oops" in tool_msg["content"] and len(tool_msg["content"]) < 300


async def test_assertion_error_from_the_llm_propagates(idx):  # noqa: F811
    llm = FakeLLM(lambda s, u, sc: "", tool_turns=[])  # exhausted: AssertionError
    with pytest.raises(AssertionError):
        await _run(None, idx, llm=llm)
    jllm = FakeLLM(lambda s, u, sc: (_ for _ in ()).throw(AssertionError("x")))
    with pytest.raises(AssertionError):
        await _run(None, idx, llm=jllm, cfg=SlotsConfig(agent_protocol="json"))


async def test_read_with_question_in_the_tools_protocol(idx):  # noqa: F811
    class Store:
        async def text(self, paper):
            return "Intro. " + "Leader election in Raft uses randomized timeouts. " * 30

    out, _, _ = await _run(
        [
            _turn(_c("by_authors", "a", surnames=["Ongaro"])),
            _turn(_c("read", "r", node="p:1", question="leader election")),
            _turn(_c("read", "r2", node="p:1")),
            _turn(_c("give_up", "g", why="x")),
        ],
        idx,
        fulltext=Store(),
    )
    assert "passage 1: " in out.steps[1].observation
    assert "abstract: AAAA" in out.steps[2].observation


async def test_find_page_native_call_and_answer(idx):  # noqa: F811
    from test_slot_agent import _Pages, _tool_page

    out, llm, _ = await _run(
        [
            _turn(_c("find_page", "a", name="Nginx")),
            _turn(_c("answer", "b", pages=["https://nginx.org/"], why="site")),
        ],
        idx,
        page_lookup=_Pages([_tool_page()]),
    )
    assert out.use.stopped == "answer" and out.use.tools == ["find_page", "answer"]
    assert [p.url for p in out.pages] == ["https://nginx.org/"]
    assert not llm.calls
    bad, _, _ = await _run(
        [_turn(_c("find_page", "a", name="")), _turn(_c("give_up", "b"))], idx
    )
    assert "invalid action" in bad.steps[0].observation


# -- the forced last step (`agent_last_step`) --------------------------------------


def _last(**kw):
    return SlotsConfig(agent_max_steps=2, agent_last_step=True, **kw)


async def test_last_step_switched_off_drops_what_was_found(idx):  # noqa: F811
    assert SlotsConfig().agent_last_step is True  # on by default
    turns = [_turn(_c("by_authors", surnames=["Ongaro", "Ousterhout"]))] * 2 + [
        _turn(_c("answer", nodes=["p:1"], why="it fits"))
    ]
    off = SlotsConfig(agent_max_steps=2, agent_last_step=False)
    out, llm, _ = await _run(turns, idx, cfg=off)
    assert out.nodes == [] and out.use.stopped == "steps" and not out.use.last_step
    assert len(llm.tool_calls_seen) == 2


async def test_last_step_answer_is_kept(idx):  # noqa: F811
    turns = [_turn(_c("by_authors", surnames=["Ongaro", "Ousterhout"]))] * 2 + [
        _turn(_c("answer", nodes=["p:1"], why="it fits"))
    ]
    out, llm, _ = await _run(turns, idx, cfg=_last())
    assert out.nodes == ["p:1"] and out.use.stopped == "answer"
    assert out.use.last_step and out.use.steps == 3
    assert out.use.tools[-1] == "answer"
    # the tool list is the same as on every other turn (the cached prefix survives)
    # and the model was told that only answer / give_up run
    assert llm.tool_defs_seen[-1] == llm.tool_defs_seen[0]
    assert llm.tool_calls_seen[-1][-1] == {
        "role": "user",
        "content": slot_agent.LAST_STEP,
    }


async def test_last_step_give_up(idx):  # noqa: F811
    turns = [_turn(_c("by_authors", surnames=["Ongaro", "Ousterhout"]))] * 2 + [
        _turn(_c("give_up", why="none of them fits"))
    ]
    out, _, _ = await _run(turns, idx, cfg=_last())
    assert out.nodes == [] and out.use.stopped == "give_up" and out.use.last_step


async def test_last_step_other_tool_is_refused(idx):  # noqa: F811
    turns = [_turn(_c("by_authors", surnames=["Ongaro", "Ousterhout"]))] * 3 + [
        _turn(_c("answer", nodes=["p:1"], why="too late"))
    ]
    out, llm, _ = await _run(turns, idx, cfg=_last())
    assert out.nodes == [] and out.use.stopped == "steps" and out.use.last_step
    assert len(llm.tool_calls_seen) == 3  # one last turn, never a second
    assert out.steps[-1].observation == slot_agent.LAST_STEP_REFUSED


async def test_last_step_unseen_answer_is_not_taken(idx):  # noqa: F811
    turns = [_turn(_c("by_authors", surnames=["Ongaro", "Ousterhout"]))] * 2 + [
        _turn(_c("answer", nodes=["p:999"], why="made up"))
    ]
    out, _, _ = await _run(turns, idx, cfg=_last())
    assert out.nodes == [] and out.use.stopped == "steps" and out.use.last_step


async def test_no_last_step_with_nothing_on_the_table(idx):  # noqa: F811
    # nothing was shown (the prior has no candidates, the searches found nothing)
    turns = [_turn(_c("search", query="zzzz qqqq"))] * 2 + [
        _turn(_c("give_up", why="x"))
    ]
    out, llm, _ = await _run(turns, idx, cfg=_last())
    assert out.use.stopped == "steps" and not out.use.last_step
    assert len(llm.tool_calls_seen) == 2


async def test_last_step_is_bounded_in_time(idx, monkeypatch):  # noqa: F811
    monkeypatch.setattr(slot_agent, "LAST_STEP_SECONDS", 0.05)
    monkeypatch.setattr(slot_agent, "LAST_STEP_MIN", 0.0)
    turns = [_turn(_c("by_authors", surnames=["Ongaro", "Ousterhout"]))] * 2

    class Slow(FakeLLM):
        async def complete_tools(self, messages, tools):
            if messages[-1].get("content") == slot_agent.LAST_STEP:
                await asyncio.sleep(5)
            return await super().complete_tools(messages, tools)

    llm = Slow(lambda s, u, sc: "", tool_turns=turns)
    out, _, _ = await _run(turns, idx, cfg=_last(), llm=llm)
    assert out.nodes == [] and out.use.stopped == "steps" and out.use.last_step


async def test_last_step_fatal_error_propagates(idx):  # noqa: F811
    import httpx
    import openai

    boom = openai.AuthenticationError(
        "bad key",
        response=httpx.Response(401, request=httpx.Request("POST", "http://x")),
        body=None,
    )
    turns = [_turn(_c("by_authors", surnames=["Ongaro", "Ousterhout"]))] * 2 + [boom]
    with pytest.raises(openai.AuthenticationError):
        await _run(turns, idx, cfg=_last())


async def test_last_step_fits_into_the_spots_own_deadline(idx):  # noqa: F811
    import time

    from citescout.agent.effort import SPOT_DEADLINE

    turns = [_turn(_c("by_authors", surnames=["Ongaro", "Ousterhout"]))] * 2 + [
        _turn(_c("answer", nodes=["p:1"], why="it fits"))
    ]
    # the spot is cut off in 4 s: too little for a last step, so none is taken
    token = SPOT_DEADLINE.set(time.monotonic() + 4)
    try:
        out, llm, _ = await _run(list(turns), idx, cfg=_last())
    finally:
        SPOT_DEADLINE.reset(token)
    assert out.use.stopped == "steps" and not out.use.last_step
    assert len(llm.tool_calls_seen) == 2
    # with time left it is taken
    token = SPOT_DEADLINE.set(time.monotonic() + 60)
    try:
        out, _, _ = await _run(list(turns), idx, cfg=_last())
    finally:
        SPOT_DEADLINE.reset(token)
    assert out.nodes == ["p:1"] and out.use.last_step
