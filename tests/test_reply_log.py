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


def _judge_reply(*items):
    import json

    return json.dumps(
        {
            "judgments": [
                {"id": i, "verdict": v, "reason": "r", "evidence": e}
                for i, v, e in items
            ]
        }
    )


async def test_the_judge_keeps_each_verdict_so_a_moved_batch_asks_only_new_papers(
    tmp_path,
):
    from citescout.models import Claim, Paper
    from citescout.pipeline.relevance import _judge_batch

    claim = Claim(id="c", text="delta compression of model weights", kind="method")

    def paper(i, text):
        return Paper(title=f"Paper {i}", doi=f"10.1/{i}", abstract=text)

    a = paper(1, "We compress model weights as deltas against a base model.")
    b = paper(2, "A study of garbage collection pauses in managed runtimes.")
    c = paper(3, "Delta compression of fine-tuned model weights saves storage.")
    path = tmp_path / "replies.sqlite"
    rec = ReplyLog(path, reuse=False)
    llm = OpenAICompatLLM(
        CFG,
        client=StubChat(
            [
                _judge_reply(
                    ("P1", "supports", "We compress model weights as deltas"),
                    ("P2", "no", ""),
                )
            ]
        ),
    )
    llm.replies = rec
    first = await _judge_batch(claim, [a, b], llm)
    assert [j.verdict for j in first] == ["supports", "no"]
    rec.close()

    # a replay where the claim's batch moved: b is found again, only c is asked
    play = ReplyLog(path, reuse=True)
    chat = StubChat(
        [_judge_reply(("P1", "supports", "Delta compression of fine-tuned"))]
    )
    llm2 = OpenAICompatLLM(CFG, client=chat)
    llm2.replies = play
    got = await _judge_batch(claim, [b, c], llm2)
    assert {j.paper_key: j.verdict for j in got} == {b.key: "no", c.key: "supports"}
    assert len(chat.requests) == 1
    asked = chat.requests[0]["messages"][-1]["content"]
    assert "Paper 3" in asked and "Paper 2" not in asked
    # without a reply log the batch is asked as one call, as in a normal run
    chat3 = StubChat([_judge_reply(("P1", "no", ""), ("P2", "no", ""))])
    await _judge_batch(claim, [b, c], OpenAICompatLLM(CFG, client=chat3))
    assert len(chat3.requests) == 1
    play.close()


async def test_recorded_query_vectors_are_reused_by_a_replay(tmp_path):
    from citescout.llm import RecordedEmbedder

    class Drifting:  # the provider: a little different on every call
        model = "emb"

        def __init__(self):
            self.calls = 0

        async def embed_query(self, texts):
            self.calls += 1
            return [[0.1 + self.calls * 1e-3, 0.2] for _ in texts]

    path = tmp_path / "replies.sqlite"
    rec = ReplyLog(path, reuse=False)
    inner = Drifting()
    recorded = await RecordedEmbedder(inner, rec).embed_query(["q1", "q2"])
    rec.close()

    play = ReplyLog(path, reuse=True)
    inner2 = Drifting()
    emb = RecordedEmbedder(inner2, play)
    assert await emb.embed_query(["q2", "q1"]) == recorded[::-1]
    assert inner2.calls == 0
    # a new query is embedded and kept; the order of the answer is the asked order
    mixed = await emb.embed_query(["q3", "q1"])
    assert inner2.calls == 1 and mixed[1] == recorded[0]
    assert emb.model == "emb"  # the wrapped embedder's attributes stay visible
    play.close()


async def test_recorded_reranker_scores_are_reused_by_a_replay(tmp_path):
    from citescout.models import Paper
    from citescout.pipeline.rerank import RecordedReranker

    class Counting:
        model = "rr"

        def __init__(self):
            self.pairs = 0

        async def rerank(self, query, papers):
            self.pairs += len(papers)
            return [0.5 + 0.1 * len(p.title) / 100 for p in papers]

    a, b, c = (Paper(title=t, abstract="x") for t in ("Alpha", "Beta paper", "Gamma"))
    path = tmp_path / "replies.sqlite"
    rec = ReplyLog(path, reuse=False)
    first = await RecordedReranker(Counting(), rec).rerank("q", [a, b])
    rec.close()

    play = ReplyLog(path, reuse=True)
    inner = Counting()
    rr = RecordedReranker(inner, play)
    assert await rr.rerank("q", [b, a]) == first[::-1] and inner.pairs == 0
    got = await rr.rerank("q", [c, a])  # only the new pair is scored
    assert inner.pairs == 1 and got[1] == first[0]
    assert await rr.rerank("another query", [a]) and inner.pairs == 2
    play.close()
