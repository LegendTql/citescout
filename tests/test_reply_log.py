"""The reply log of experiments (`cite --record` / `--replay`): a replay of unchanged
calls asks the model nothing, a changed call is asked and added, and the parts of a
prompt that depend on the order in which spots finish stay out of the key."""

from test_llm import CFG, VALID, StubChat
from test_llm_tools import TOOLS, StubTools, _call

from citescout.llm import (
    OpenAICompatLLM,
    ReplyLog,
    count_tokens,
    paper_prefix,
    task_context,
)
from citescout.models import QueryPlan


async def test_recording_reuses_nothing_and_replay_asks_nothing(tmp_path):
    path = tmp_path / "replies.sqlite"
    rec = ReplyLog(path, reuse=False)
    c = StubChat([VALID, VALID])
    llm = OpenAICompatLLM(CFG, client=c)
    llm.replies = rec
    await llm.complete_json("s", "u", QueryPlan)
    await llm.complete_json("s", "u", QueryPlan)  # recording: asked again
    assert len(c.requests) == 2 and rec.asked == 2 and rec.reused == 0
    rec.close()

    play = ReplyLog(path, reuse=True)
    c2 = StubChat([])
    llm2 = OpenAICompatLLM(CFG, client=c2)
    llm2.replies = play
    with count_tokens() as counter:
        got = await llm2.complete_json("s", "u", QueryPlan)
    assert got.queries == ["a"] and not c2.requests
    assert play.reused == 1 and play.asked == 0 and counter.tokens == 0
    assert play.summary() == "model replies: 1 reused, 0 asked"
    play.close()


async def test_a_changed_call_is_asked_and_added(tmp_path):
    path = tmp_path / "replies.sqlite"
    rec = ReplyLog(path, reuse=False)
    llm = OpenAICompatLLM(CFG, client=StubChat([VALID]))
    llm.replies = rec
    await llm.complete_json("s", "u", QueryPlan)
    rec.close()

    play = ReplyLog(path, reuse=True)
    other = '{"queries": ["b"], "hypothetical_abstract": "c"}'
    c = StubChat([other])
    llm2 = OpenAICompatLLM(CFG, client=c)
    llm2.replies = play
    got = await llm2.complete_json("s", "a changed task", QueryPlan)
    assert got.queries == ["b"] and len(c.requests) == 1 and play.asked == 1
    # added: the next replay finds it
    llm3 = OpenAICompatLLM(CFG, client=StubChat([]))
    llm3.replies = play
    assert (await llm3.complete_json("s", "a changed task", QueryPlan)).queries == ["b"]
    play.close()


async def test_the_session_view_and_the_bibliography_delta_are_not_in_the_key(
    tmp_path,
):
    path = tmp_path / "replies.sqlite"
    rec = ReplyLog(path, reuse=False)
    llm = OpenAICompatLLM(CFG, client=StubChat([VALID]))
    llm.replies = rec
    with paper_prefix("the paper", "delta one"), task_context("spots done: A, B"):
        await llm.complete_json("s", "u", QueryPlan)
    rec.close()

    play = ReplyLog(path, reuse=True)
    c = StubChat([])
    llm2 = OpenAICompatLLM(CFG, client=c)
    llm2.replies = play
    with paper_prefix("the paper", "delta two"), task_context("spots done: B, C"):
        await llm2.complete_json("s", "u", QueryPlan)
    assert not c.requests and play.reused == 1
    # the paper context itself is in the key
    c3 = StubChat([VALID])
    llm3 = OpenAICompatLLM(CFG, client=c3)
    llm3.replies = play
    with paper_prefix("another paper"):
        await llm3.complete_json("s", "u", QueryPlan)
    assert len(c3.requests) == 1
    play.close()


async def test_tool_turns_are_recorded_and_replayed(tmp_path):
    path = tmp_path / "replies.sqlite"
    rec = ReplyLog(path, reuse=False)
    c = StubTools(content="", tool_calls=[_call("a", "f", '{"q": 1}')])
    llm = OpenAICompatLLM(CFG, client=c)
    llm.replies = rec
    msgs = [{"role": "system", "content": "agent"}, {"role": "user", "content": "go"}]
    first = await llm.complete_tools(msgs, TOOLS)
    rec.close()

    play = ReplyLog(path, reuse=True)
    c2 = StubTools(error=AssertionError("must not be asked"))
    llm2 = OpenAICompatLLM(CFG, client=c2)
    llm2.replies = play
    with task_context("a view that differs"):
        again = await llm2.complete_tools(msgs, TOOLS)
    assert again == first and not c2.requests and play.reused == 1
    play.close()


async def test_without_a_log_nothing_changes():
    c = StubChat([VALID])
    llm = OpenAICompatLLM(CFG, client=c)
    assert llm.replies is None
    await llm.complete_json("s", "u", QueryPlan)
    assert len(c.requests) == 1
