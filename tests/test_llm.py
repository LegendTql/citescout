from types import SimpleNamespace

import pytest
from fakes import FakeEmbedder, FakeLLM, FakeSource

from citescout.config import LLMConfig
from citescout.llm import LLMOutputError, OpenAICompatEmbedder, OpenAICompatLLM, cosine
from citescout.models import Paper, QueryPlan
from citescout.sources.base import SourceError

CFG = LLMConfig(base_url="http://x", model="m", api_key_env="DEEPSEEK_API_KEY")
VALID = '{"queries": ["a"], "hypothetical_abstract": "b"}'


class StubChat:
    def __init__(self, replies, tokens=7):
        self.replies = list(replies)
        self.tokens = tokens
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def create(self, **kw):
        self.requests.append(kw)
        msg = SimpleNamespace(content=self.replies.pop(0))
        return SimpleNamespace(
            choices=[SimpleNamespace(message=msg)],
            usage=SimpleNamespace(total_tokens=self.tokens),
        )


async def test_complete_json_validates():
    c = StubChat([VALID])
    out = await OpenAICompatLLM(CFG, client=c).complete_json("sys", "usr", QueryPlan)
    assert isinstance(out, QueryPlan) and out.queries == ["a"]
    req = c.requests[0]
    assert req["response_format"] == {"type": "json_object"}
    assert req["temperature"] == 0
    assert "hypothetical_abstract" in req["messages"][0]["content"]
    assert req["messages"][0]["content"].startswith("sys")


async def test_strips_code_fence():
    c = StubChat(["```json\n" + VALID + "\n```"])
    out = await OpenAICompatLLM(CFG, client=c).complete_json("s", "u", QueryPlan)
    assert out.queries == ["a"]


async def test_strips_think_block():
    c = StubChat(["<think>plan {x}\nmore</think>" + VALID])
    out = await OpenAICompatLLM(CFG, client=c).complete_json("s", "u", QueryPlan)
    assert out.queries == ["a"]


async def test_strips_uppercase_think_and_fence():
    c = StubChat(["<THINK>x</THINK>\n```json\n" + VALID + "\n```"])
    out = await OpenAICompatLLM(CFG, client=c).complete_json("s", "u", QueryPlan)
    assert out.queries == ["a"]


async def test_strips_unterminated_think():
    c = StubChat(["<think>reasoning about it " + VALID])
    out = await OpenAICompatLLM(CFG, client=c).complete_json("s", "u", QueryPlan)
    assert out.queries == ["a"]


async def test_strips_think_on_retry_attempt():
    c = StubChat(["not json", "<think>again</think>" + VALID])
    out = await OpenAICompatLLM(CFG, client=c).complete_json("s", "u", QueryPlan)
    assert out.queries == ["a"]


async def test_complete_json_retries_once_on_invalid():
    c = StubChat(["not json", VALID])
    out = await OpenAICompatLLM(CFG, client=c).complete_json("s", "u", QueryPlan)
    assert out.hypothetical_abstract == "b"
    assert len(c.requests) == 2
    second = c.requests[1]["messages"]
    assert "not json" in second[-2]["content"]
    assert "valid" in second[-1]["content"].lower()
    assert "json" in second[-1]["content"].lower()


async def test_complete_json_raises_after_second_failure():
    c = StubChat(["not json", "still bad"])
    with pytest.raises(LLMOutputError):
        await OpenAICompatLLM(CFG, client=c).complete_json("s", "u", QueryPlan)
    assert len(c.requests) == 2


async def test_count_tokens_per_context_and_nested():
    import asyncio

    from citescout.llm import count_tokens

    llm = OpenAICompatLLM(CFG, client=StubChat([VALID] * 4, tokens=7))

    async def claim(n):
        with count_tokens() as c:
            for _ in range(n):
                await llm.complete_json("s", "u", QueryPlan)
                await asyncio.sleep(0)
            return c.tokens

    assert await asyncio.gather(claim(1), claim(2)) == [7, 14]
    assert llm.tokens_used == 21
    with count_tokens() as outer:
        with count_tokens() as inner:
            await llm.complete_json("s", "u", QueryPlan)
        assert (inner.tokens, outer.tokens) == (7, 7)


async def test_tokens_accumulate():
    c = StubChat([VALID, "bad", VALID], tokens=7)
    llm = OpenAICompatLLM(CFG, client=c)
    await llm.complete_json("s", "u", QueryPlan)
    assert llm.tokens_used == 7
    await llm.complete_json("s", "u", QueryPlan)
    assert llm.tokens_used == 21  # retry call counted too


class StubEmb:
    def __init__(self):
        self.calls = []
        self.embeddings = SimpleNamespace(create=self.create)

    async def create(self, **kw):
        self.calls.append(kw)
        data = [
            SimpleNamespace(embedding=[float(t)], index=i)
            for i, t in enumerate(kw["input"])
        ]
        return SimpleNamespace(data=list(reversed(data)))  # out of order on purpose


async def test_embedder_batches():
    c = StubEmb()
    emb = OpenAICompatEmbedder(CFG, batch_size=10, client=c)
    out = await emb.embed([str(i) for i in range(25)])
    assert len(c.calls) == 3
    assert out == [[float(i)] for i in range(25)]


def test_missing_key_message(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        OpenAICompatLLM(CFG)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        OpenAICompatEmbedder(CFG)


def test_key_present_constructs(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    OpenAICompatLLM(CFG)
    OpenAICompatEmbedder(CFG)


async def test_fake_llm_modes():
    llm = FakeLLM(lambda s, u, sch: VALID)
    out = await llm.complete_json("s", "u", QueryPlan)
    assert out.queries == ["a"] and llm.tokens_used == 10
    assert llm.calls == [("s", "u", QueryPlan)]
    plan = QueryPlan(queries=["z"], hypothetical_abstract="y")
    assert await FakeLLM(lambda *_: plan).complete_json("s", "u", QueryPlan) is plan
    with pytest.raises(LLMOutputError):
        await FakeLLM(lambda *_: "nope").complete_json("s", "u", QueryPlan)


async def test_fake_embedder_similarity():
    e = FakeEmbedder()
    a, b, c = await e.embed(
        ["graph neural networks", "neural networks survey", "protein folding"]
    )
    assert len(a) == 256
    assert cosine(a, b) > cosine(a, c)
    assert cosine(a, a) == pytest.approx(1.0)
    assert await e.embed(["graph neural networks"]) == [a]


async def test_fake_source():
    p = Paper(title="P", doi="10.1/x")
    q = Paper(title="Q")
    s = FakeSource("fake", {"q": [p, q]}, {p.key: [q, q]}, {p.key: [q]})
    assert await s.search("q", 1) == [p]
    assert await s.search("other", 5) == []
    assert await s.references(p, 1) == [q]
    assert await s.citations(p, 5) == [q]
    assert await s.citations(q, 5) == []
    bad = FakeSource("fake", {}, {}, {}, fail=True)
    with pytest.raises(SourceError):
        await bad.search("q", 1)


def test_openai_client_timeout_and_retries(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    for obj in (OpenAICompatLLM(CFG), OpenAICompatEmbedder(CFG)):
        assert obj.client.timeout == 90.0
        assert obj.client.max_retries == 2


def test_keyless_config_builds_llm_without_env(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    for key_env in (None, ""):
        cfg = LLMConfig(
            base_url="http://127.0.0.1:11434/v1", model="m", api_key_env=key_env
        )
        llm = OpenAICompatLLM(cfg)
        assert llm.client.api_key == "not-needed"
        OpenAICompatEmbedder(cfg)


def test_missing_key_still_raises_when_env_named(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        OpenAICompatLLM(CFG)


async def test_llm_cache_hit_makes_no_api_call(tmp_path):
    from citescout.cache import Cache

    cache = Cache(tmp_path / "c.sqlite")
    c = StubChat([VALID])
    llm = OpenAICompatLLM(CFG, client=c, cache=cache)
    first = await llm.complete_json("s", "u", QueryPlan)
    tokens = llm.tokens_used
    second = await llm.complete_json("s", "u", QueryPlan)
    assert second == first and len(c.requests) == 1 and llm.tokens_used == tokens
    # persisted: a fresh client on the same cache hits too
    c2 = StubChat([])
    again = await OpenAICompatLLM(CFG, client=c2, cache=cache).complete_json(
        "s", "u", QueryPlan
    )
    assert again == first and not c2.requests
    cache.close()


async def test_llm_cache_key_varies(tmp_path):
    from pydantic import BaseModel

    from citescout.cache import Cache

    class Other(BaseModel):
        queries: list[str]
        hypothetical_abstract: str

    cache = Cache(tmp_path / "c.sqlite")
    other_model = LLMConfig(
        base_url="http://x", model="m2", api_key_env="DEEPSEEK_API_KEY"
    )
    calls = [
        (CFG, "s", "u", QueryPlan),
        (CFG, "s2", "u", QueryPlan),
        (CFG, "s", "u2", QueryPlan),
        (CFG, "s", "u", Other),
        (other_model, "s", "u", QueryPlan),
    ]
    c = StubChat([VALID] * len(calls))
    for cfg, s, u, sch in calls:
        await OpenAICompatLLM(cfg, client=c, cache=cache).complete_json(s, u, sch)
    assert len(c.requests) == len(calls)  # every variant missed the cache
    cache.close()


async def test_llm_cache_skips_invalid_output(tmp_path):
    from citescout.cache import Cache

    cache = Cache(tmp_path / "c.sqlite")
    c = StubChat(["nope", "still nope"])
    llm = OpenAICompatLLM(CFG, client=c, cache=cache)
    with pytest.raises(LLMOutputError):
        await llm.complete_json("s", "u", QueryPlan)
    c.replies = [VALID]
    out = await llm.complete_json("s", "u", QueryPlan)  # not served from cache
    assert out.queries == ["a"] and len(c.requests) == 3
    cache.close()


def _fake_fastembed(monkeypatch):
    import fastembed

    seen = {}

    class FakeTE:
        def __init__(self, model_name, cache_dir=None, **kw):
            seen["model"], seen["cache_dir"] = model_name, cache_dir

        def embed(self, texts, batch_size=64):
            seen["batch_size"] = batch_size
            for t in texts:
                yield [float(len(t)), 1.0]

    monkeypatch.setattr(fastembed, "TextEmbedding", FakeTE)
    return seen


async def test_local_embedder_embeds_in_order(monkeypatch, tmp_path):
    from citescout.llm import LocalEmbedder

    seen = _fake_fastembed(monkeypatch)
    emb = LocalEmbedder(batch_size=8, cache_dir=tmp_path / "models")
    out = await emb.embed(["a", "bbb", "cc"])
    assert out == [[1.0, 1.0], [3.0, 1.0], [2.0, 1.0]]
    assert all(isinstance(v, float) for v in out[0])
    assert seen["model"] == "BAAI/bge-small-en-v1.5"
    assert seen["cache_dir"] == str(tmp_path / "models")
    assert seen["batch_size"] == 8
    assert await emb.embed([]) == []
    await emb.aclose()


def test_local_embedder_missing_fastembed(monkeypatch):
    import sys

    from citescout.llm import LocalEmbedder

    monkeypatch.setitem(sys.modules, "fastembed", None)
    with pytest.raises(RuntimeError, match=r"pip install 'citescout\[local\]'"):
        LocalEmbedder()


async def test_embed_query_uses_query_model():
    cfg = CFG.model_copy(
        update={
            "model": "qwen3-embedding-8b",
            "query_model": "qwen3-embedding-8b-query",
        }
    )
    c = StubEmb()
    emb = OpenAICompatEmbedder(cfg, client=c)
    await emb.embed(["1"])
    await emb.embed_query(["2"])
    assert [k["model"] for k in c.calls] == [
        "qwen3-embedding-8b",
        "qwen3-embedding-8b-query",
    ]


async def test_embed_query_defaults_to_document_model():
    c = StubEmb()
    emb = OpenAICompatEmbedder(CFG, client=c)
    await emb.embed_query(["2"])
    await emb.embed(["1"])
    assert {k["model"] for k in c.calls} == {CFG.model}


async def test_query_prefix_goes_before_queries_only():
    cfg = CFG.model_copy(update={"query_prefix": "1"})  # the stub embeds numbers
    c = StubEmb()
    emb = OpenAICompatEmbedder(cfg, client=c)
    await emb.embed_query(["2"])
    await emb.embed(["3"])
    assert c.calls[0]["input"] == ["12"]
    assert c.calls[1]["input"] == ["3"]


async def test_a_provider_is_asked_for_vectors_of_the_index_size():
    """A provider serves Qwen3-Embedding-8B at 4,096 numbers; the index stores the
    first 1,024. `dimensions` asks for that size, for documents and queries alike."""
    c = StubEmb()
    emb = OpenAICompatEmbedder(CFG.model_copy(update={"dimensions": 1024}), client=c)
    await emb.embed(["1"])
    await emb.embed_query(["2"])
    assert [k.get("dimensions") for k in c.calls] == [1024, 1024]
    # not set (our own server already cuts): the field is not sent at all
    c2 = StubEmb()
    await OpenAICompatEmbedder(CFG, client=c2).embed(["1"])
    assert "dimensions" not in c2.calls[0]


async def test_paper_prefix_goes_first_in_the_system_prompt_and_the_cache_key():
    from citescout.llm import paper_prefix

    c = StubChat([VALID, VALID])
    llm = OpenAICompatLLM(CFG, client=c)
    with paper_prefix("PAPER: LLM-42, determinism in LLM inference."):
        await llm.complete_json("Plan queries.", "claim", QueryPlan)
    await llm.complete_json("Plan queries.", "claim", QueryPlan)
    with_p, without = (r["messages"][0]["content"] for r in c.requests)
    assert with_p.startswith(
        "PAPER: LLM-42, determinism in LLM inference.\n\nPlan queries."
    )
    assert without.startswith("Plan queries.")
    k1 = llm._cache_key("Plan queries.", "claim", QueryPlan)
    with paper_prefix("PAPER: other"):
        k2 = llm._cache_key("Plan queries.", "claim", QueryPlan)
    assert k1 != k2  # a cached answer is never reused for another paper


async def test_prompt_cache_hits_are_counted():
    from citescout.llm import count_tokens

    c = StubChat([VALID])

    async def create(**kw):
        msg = SimpleNamespace(content=VALID)
        usage = SimpleNamespace(
            total_tokens=100, prompt_cache_hit_tokens=64, prompt_cache_miss_tokens=30
        )
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=usage)

    c.chat.completions.create = create
    llm = OpenAICompatLLM(CFG, client=c)
    with count_tokens() as outer, count_tokens() as inner:
        await llm.complete_json("s", "u", QueryPlan)
    assert (inner.tokens, inner.cache_hit, inner.cache_miss) == (100, 64, 30)
    assert (outer.cache_hit, outer.cache_miss) == (64, 30)


async def test_tool_turns_get_the_prefix_too():
    from citescout.llm import paper_prefix

    seen = []

    async def create(**kw):
        seen.append(kw["messages"])
        msg = SimpleNamespace(content="done", tool_calls=None)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=msg, finish_reason="stop")],
            usage=SimpleNamespace(total_tokens=5),
        )

    c = StubChat([])
    c.chat.completions.create = create
    llm = OpenAICompatLLM(CFG, client=c)
    msgs = [
        {"role": "system", "content": "You are an agent."},
        {"role": "user", "content": "go"},
    ]
    with paper_prefix("PAPER: X"):
        await llm.complete_tools(msgs, [])
    assert seen[0][0]["content"] == "PAPER: X\n\nYou are an agent."
    assert msgs[0]["content"] == "You are an agent."  # the caller's list is not changed


async def test_embedding_waits_for_an_unreachable_server_and_gives_up_after_the_wait():
    import httpx
    import openai

    from citescout.llm import _wait_for_server

    calls, naps = [], []

    def down():
        return openai.APIConnectionError(request=httpx.Request("POST", "http://x"))

    async def create():
        calls.append(1)
        if len(calls) < 3:
            raise down()
        return "vectors"

    async def nap(s):
        naps.append(s)

    assert await _wait_for_server(create, 60, sleep=nap) == "vectors"
    assert len(calls) == 3 and naps == [5.0, 5.0]

    async def always_down():
        raise down()

    with pytest.raises(openai.APIConnectionError):
        await _wait_for_server(always_down, 0, sleep=nap)  # interactive use: no waiting

    # a batch run that waited in vain stops the whole run, not just this search
    from citescout.llm import ServiceGone

    assert not issubclass(ServiceGone, Exception)
    with pytest.raises(ServiceGone, match="did not answer for 0 s"):
        await _wait_for_server(always_down, 0.01, sleep=nap)


def _down():
    import httpx
    import openai

    return openai.APIConnectionError(request=httpx.Request("POST", "http://x"))


async def test_outage_clock_is_shared_between_calls_and_cleared_when_it_answers(
    monkeypatch,
):
    import citescout.llm as llm_mod
    from citescout.llm import ServiceGone, _wait_for_server, reset_service_clocks

    reset_service_clocks()
    now = [1000.0]
    monkeypatch.setattr(llm_mod.time, "monotonic", lambda: now[0])

    async def nap(s):
        now[0] += s

    async def always_down():
        raise _down()

    class Cut(Exception):
        pass

    async def nap_then_cut(s):  # the spot's own time limit cuts the first caller off
        now[0] += s
        if now[0] >= 1000.0 + 150:
            raise Cut

    with pytest.raises(Cut):
        await _wait_for_server(always_down, 300, sleep=nap_then_cut, key="svc")
    assert now[0] == 1150.0
    # the next caller goes on waiting on the same clock: 150 s more, not 300
    with pytest.raises(ServiceGone, match="did not answer for 300 s"):
        await _wait_for_server(always_down, 300, sleep=nap, key="svc")
    assert now[0] == 1300.0

    # an answer ends the outage: a later failure starts a new wait
    async def up():
        return "ok"

    with pytest.raises(Cut):
        await _wait_for_server(
            always_down, 300, sleep=lambda s: (_ for _ in ()).throw(Cut()), key="svc"
        )
    assert await _wait_for_server(up, 300, sleep=nap, key="svc") == "ok"
    assert llm_mod._DOWN == {}

    # an outage nobody looked at for a while is over too
    with pytest.raises(Cut):
        await _wait_for_server(
            always_down, 300, sleep=lambda s: (_ for _ in ()).throw(Cut()), key="svc"
        )
    now[0] += 1000
    calls = []

    async def down_twice():
        calls.append(1)
        if len(calls) < 3:
            raise _down()
        return "back"

    assert await _wait_for_server(down_twice, 300, sleep=nap, key="svc") == "back"
    reset_service_clocks()


async def test_chat_waits_for_an_unreachable_model_but_not_on_a_timeout(monkeypatch):
    import httpx
    import openai

    import citescout.llm as llm_mod
    from citescout.llm import count_tokens, reset_service_clocks

    reset_service_clocks()
    naps = []

    async def nap(s):
        naps.append(s)

    monkeypatch.setattr(llm_mod, "_sleep", nap)
    script = [_down(), _down()]

    async def create(**kw):
        if script:
            raise script.pop(0)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))],
            usage=SimpleNamespace(total_tokens=5),
        )

    c = StubChat([])
    c.chat.completions.create = create
    waiting = OpenAICompatLLM(CFG.model_copy(update={"wait_seconds": 300.0}), client=c)
    with count_tokens() as spent:
        assert await waiting._chat([{"role": "user", "content": "x"}]) == '{"ok": true}'
    assert naps == [5.0, 5.0] and spent.failures == 0  # it came back: nothing failed

    # interactive use (no wait): the failure is raised and noted
    script[:] = [_down()]
    plain = OpenAICompatLLM(CFG, client=c)
    with count_tokens() as spent, pytest.raises(openai.APIConnectionError):
        await plain._chat([{"role": "user", "content": "x"}])
    assert spent.failures == 1

    # a timeout is not "unreachable": no waiting even in a batch run, but it is noted
    script[:] = [openai.APITimeoutError(request=httpx.Request("POST", "http://x"))]
    naps.clear()
    with count_tokens() as spent, pytest.raises(openai.APITimeoutError):
        await waiting._chat([{"role": "user", "content": "x"}])
    assert naps == [] and spent.failures == 1
    reset_service_clocks()


async def test_paper_delta_goes_last_in_the_system_prompt_and_into_the_cache_key():
    seen = []

    async def create(**kw):
        seen.append(kw["messages"])
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content='{"ok": true}', tool_calls=None)
                )
            ],
            usage=SimpleNamespace(total_tokens=5),
        )

    from pydantic import BaseModel

    from citescout.llm import paper_prefix

    class Ok(BaseModel):
        ok: bool

    c = StubChat([])
    c.chat.completions.create = create
    llm = OpenAICompatLLM(CFG, client=c)
    with paper_prefix("PAPER: X"):
        await llm.complete_json("Judge it.", "claim", Ok)
        plain_key = llm._cache_key("Judge it.", "claim", Ok)
    with paper_prefix("PAPER: X", "SINCE THEN: [k] added"):
        await llm.complete_json("Judge it.", "claim", Ok)
        await llm.complete_tools(
            [
                {"role": "system", "content": "Agent."},
                {"role": "user", "content": "go"},
            ],
            [],
        )
        assert llm._cache_key("Judge it.", "claim", Ok) != plain_key
    without, with_json, with_tools = (m[0]["content"] for m in seen)
    assert without.startswith("PAPER: X\n\nJudge it.\n\nRespond with a single JSON")
    # everything sent before is the start of what is sent now; the delta is the end
    assert with_json == without + "\n\nSINCE THEN: [k] added"
    assert with_tools == "PAPER: X\n\nAgent.\n\nSINCE THEN: [k] added"
    # a delta without a prefix is not sent
    with paper_prefix("", "SINCE THEN: [k] added"):
        await llm.complete_json("Judge it.", "claim", Ok)
    assert "SINCE THEN" not in seen[-1][0]["content"]


def _unreachable():
    import httpx
    import openai

    return openai.APIConnectionError(request=httpx.Request("POST", "http://gpu"))


class _Emb:
    def __init__(self, name, fail=False):
        self.cfg = SimpleNamespace(model=name)
        self.fail, self.queries, self.docs = fail, 0, 0

    async def embed(self, texts):
        self.docs += 1
        if self.fail:
            raise _unreachable()
        return [[1.0] for _ in texts]

    async def embed_query(self, texts):
        self.queries += 1
        if self.fail:
            raise _unreachable()
        return [[float(len(self.cfg.model))] for _ in texts]


async def test_the_api_is_called_only_while_the_gpu_server_cannot_be_reached(
    monkeypatch, caplog
):
    import logging

    import citescout.llm as llm_mod
    from citescout.llm import FallbackEmbedder, embedder_model

    now = [100.0]
    monkeypatch.setattr(llm_mod.time, "monotonic", lambda: now[0])
    gpu, api = _Emb("qwen3-embedding-8b"), _Emb("Qwen/Qwen3-Embedding-8B")
    emb = FallbackEmbedder(gpu, api)
    assert (
        embedder_model(emb) == "qwen3-embedding-8b"
    )  # what the index is checked against

    # the GPU server answers: the API is never called
    await emb.embed_query(["q"])
    await emb.embed_query(["q"])
    assert (gpu.queries, api.queries, emb.fallback_calls) == (2, 0, 0)

    # it goes away: this very query is answered by the API, with one warning
    gpu.fail = True
    with caplog.at_level(logging.WARNING, logger="citescout.llm"):
        out = await emb.embed_query(["q"])
        assert out == [[float(len("Qwen/Qwen3-Embedding-8B"))]]
        # for the next minute the dead server is not asked again
        await emb.embed_query(["q"])
        await emb.embed_query(["q"])
    assert (gpu.queries, api.queries) == (3, 3) and emb.on_fallback
    assert caplog.text.count("cannot be reached") == 1

    # a minute later it is tried again; still down: the API goes on, no new warning
    now[0] += FallbackEmbedder.RETRY_PRIMARY + 1
    with caplog.at_level(logging.WARNING, logger="citescout.llm"):
        await emb.embed_query(["q"])
    assert (gpu.queries, api.queries) == (4, 4)
    assert caplog.text.count("cannot be reached") == 1

    # it is back: used again at the next try, and the API is left alone
    gpu.fail = False
    now[0] += FallbackEmbedder.RETRY_PRIMARY + 1
    with caplog.at_level(logging.WARNING, logger="citescout.llm"):
        await emb.embed_query(["q"])
        await emb.embed_query(["q"])
    assert (gpu.queries, api.queries) == (6, 4) and not emb.on_fallback
    assert "is back" in caplog.text


async def test_papers_are_never_embedded_by_the_fallback():
    import openai

    from citescout.llm import FallbackEmbedder

    gpu, api = _Emb("m", fail=True), _Emb("M")
    emb = FallbackEmbedder(gpu, api)
    with pytest.raises(openai.APIConnectionError):
        await emb.embed(["a paper"])  # building the index never moves to the API
    assert api.docs == 0


async def test_an_error_that_is_not_unreachable_does_not_switch():
    from citescout.llm import FallbackEmbedder

    class Bad(_Emb):
        async def embed_query(self, texts):
            raise ValueError("a bug")

    api = _Emb("M")
    with pytest.raises(ValueError):
        await FallbackEmbedder(Bad("m"), api).embed_query(["q"])
    assert api.queries == 0


def test_make_embedder_uses_the_fallback_only_when_it_is_configured(monkeypatch):
    from citescout.config import LLMConfig, Settings
    from citescout.llm import FallbackEmbedder
    from citescout.pipeline.run import make_embedder

    s = Settings()
    s.embedding = LLMConfig(
        base_url="http://127.0.0.1:8090/v1", model="qwen3-embedding-8b", api_key_env=""
    )
    s.embedding.wait_seconds = 300.0  # what `cite` sets
    assert isinstance(make_embedder(s), OpenAICompatEmbedder)
    s.embedding_fallback = LLMConfig(
        base_url="https://api.example/v1",
        model="Qwen/Qwen3-Embedding-8B",
        api_key_env="SOME_EMBED_KEY",
        dimensions=1024,
    )
    monkeypatch.delenv("SOME_EMBED_KEY", raising=False)
    assert isinstance(make_embedder(s), OpenAICompatEmbedder)  # no key: left out
    monkeypatch.setenv("SOME_EMBED_KEY", "k")
    emb = make_embedder(s)
    assert isinstance(emb, FallbackEmbedder)
    # the GPU server is not waited for (the API is right there); the patience of a
    # batch run moves to the fallback, for when neither answers
    assert (
        emb.primary.cfg.wait_seconds == 0.0 and emb.fallback.cfg.wait_seconds == 300.0
    )
    assert emb.fallback.cfg.dimensions == 1024
