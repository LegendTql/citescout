import json
import re

import pytest
from fakes import FakeEmbedder, FakeLLM, FakeSource

from citescout.config import LLMConfig, Settings
from citescout.models import Claim, ClaimResult, ClaimTrace, Paper, QueryPlan
from citescout.pipeline.claims import _ClaimItem, _ClaimsResponse
from citescout.pipeline.run import Deps, find_citations, find_for_claim
from citescout.sources.base import SourceError

ABSTRACT = "Graph neural networks classify nodes well in practice."


def mk(i: int, prefix: str = "Real", year: int = 2022) -> Paper:
    return Paper(
        title=f"{prefix} paper {i} on graph neural networks",
        authors=[f"Ann Author{i}"],
        year=year,
        abstract=ABSTRACT,
        doi=f"10.1/{prefix.lower()}{i}",
        venue="Conf",
        venue_kind="conference",
    )


class FakeRecordSource:
    """Stands in for crossref/arxiv/openalex: accepts papers titled 'Real...'."""

    def __init__(self, papers: list[Paper]) -> None:
        self.by = {p.doi: p for p in papers}

    async def by_doi(self, doi):
        p = self.by.get(doi)
        return p if p and p.title.startswith("Real") else None

    async def by_id(self, _):
        return None

    async def search_title(self, title, limit=3):
        return []


class FakeDblp:
    async def search_title(self, title, limit=3):
        return []

    async def bibtex(self, key):
        raise SourceError("dblp", 404)


def make_deps(papers: list[Paper], claims: list[str], sources=None, queries=("q1",)):
    def fast(system, user, schema):
        if schema is _ClaimsResponse:
            return _ClaimsResponse(
                claims=[_ClaimItem(text=c, kind="topic") for c in claims]
            )
        return QueryPlan(queries=list(queries), hypothetical_abstract=ABSTRACT)

    def judge(system, user, schema):
        items = []
        for pid, title in re.findall(r"^(P\d+)\nTitle: (.*)$", user, re.MULTILINE):
            if title.startswith("Skip"):
                items.append(
                    {"id": pid, "verdict": "no", "reason": "r", "evidence": ""}
                )
            else:
                items.append(
                    {
                        "id": pid,
                        "verdict": "supports",
                        "reason": "r",
                        "evidence": "classify nodes well",
                    }
                )
        return json.dumps({"judgments": items})

    src = (
        FakeSource("fake", {q: papers for q in queries}) if sources is None else sources
    )
    rec = FakeRecordSource(papers)
    return Deps(
        sources=[src] if not isinstance(src, list) else src,
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=FakeDblp(),
        fast_llm=FakeLLM(fast),
        judge_llm=FakeLLM(judge),
        embedder=FakeEmbedder(),
    )


CLAIM = Claim(id="c1", text="Graph neural networks classify nodes well.", kind="topic")


async def test_end_to_end_with_fakes():
    deps = make_deps([mk(1), mk(2), mk(3)], [CLAIM.text])
    res = await find_for_claim(CLAIM, deps, Settings(), this_year=2026)
    assert res.recommendations
    assert all(r.paper.title.startswith("Real") for r in res.recommendations)
    assert all(r.depth == "abstract" for r in res.recommendations)
    assert res.cite_command.startswith("\\cite{")
    assert [s.name for s in res.trace.stages] == [
        "queries",
        "seeds",
        "expand",
        "prefilter",
        "judge",
        "rank",
        "gate",
    ]
    assert res.trace.llm_tokens > 0


async def test_fabricated_candidate_dropped():
    fake = mk(9, "Fake")
    deps = make_deps([mk(1), fake], [CLAIM.text])
    res = await find_for_claim(CLAIM, deps, Settings(), this_year=2026)
    assert all(not r.paper.title.startswith("Fake") for r in res.recommendations)
    assert fake.key in res.trace.dropped_by_gate


async def test_k_limit_after_gate():
    papers = [mk(i, "Fake", 2025) for i in (1, 2)] + [
        mk(i, "Real", 2020) for i in range(3, 11)
    ]
    deps = make_deps(papers, [CLAIM.text])
    res = await find_for_claim(CLAIM, deps, Settings(), this_year=2026)
    assert len(res.recommendations) == 5
    assert not any(r.paper.title.startswith("Fake") for r in res.recommendations)
    assert len(res.trace.dropped_by_gate) == 2


async def test_degraded_source_reported():
    papers = [mk(1), mk(2)]
    good = FakeSource("good", {"q1": papers})
    bad = FakeSource("broken", fail=True)
    deps = make_deps(papers, [CLAIM.text], sources=[good, bad])
    res = await find_for_claim(CLAIM, deps, Settings(), this_year=2026)
    assert res.recommendations
    assert "broken" in res.trace.degraded_sources
    assert res.trace.degraded_sources.count("broken") == 1


async def test_cite_keys_unique_across_claims():
    shared, a, b = mk(1), mk(2), mk(3)
    # same first author/year/title word forces a collision between a and b
    a = a.model_copy(update={"authors": ["Ann Same"], "title": "Real alpha graph one"})
    b = b.model_copy(update={"authors": ["Bob Same"], "title": "Real alpha graph two"})
    papers = [shared, a, b]
    deps = make_deps(papers, ["Claim one about graphs.", "Claim two about graphs."])
    results = await find_citations(
        "Claim one about graphs. Claim two about graphs.", deps, Settings(), mode="web"
    )
    assert len(results) == 2
    keys: dict[str, str] = {}
    for r in results:
        for rec in r.recommendations:
            assert keys.setdefault(rec.paper.key, rec.cite_key) == rec.cite_key
    assert len(set(keys.values())) == len(keys)
    assert len(keys) == 3


async def test_on_result_called_per_claim():
    deps = make_deps([mk(1)], ["Claim one about graphs.", "Claim two about graphs."])
    seen = []
    results = await find_citations(
        "Claim one about graphs. Claim two about graphs.",
        deps,
        Settings(),
        on_result=seen.append,
        mode="web",
    )
    assert len(seen) == 2
    assert [r.claim.id for r in results] == ["c1", "c2"]
    assert {r.claim.id for r in seen} == {"c1", "c2"}


async def test_llm_failure_falls_back():
    from citescout.llm import LLMOutputError

    deps = make_deps([mk(1)], [CLAIM.text])

    def boom(system, user, schema):
        raise LLMOutputError("bad")

    deps.fast_llm = FakeLLM(boom)
    # query fallback uses the claim text as the only query
    deps.sources = [FakeSource("fake", {CLAIM.text: [mk(1)]})]
    results = await find_citations("Some text.", deps, Settings(), mode="web")
    assert len(results) == 1 and results[0].claim.kind == "topic"
    assert results[0].claim.text == "Some text."


async def test_deps_aclose_closes_each_once_and_is_idempotent():
    class Closable:
        def __init__(self):
            self.n = 0

        async def aclose(self):
            self.n += 1

    http, llm, emb = Closable(), Closable(), Closable()
    deps = make_deps([mk(1)], [CLAIM.text])
    deps.http, deps.fast_llm, deps.judge_llm, deps.embedder = http, llm, llm, emb
    await deps.aclose()
    await deps.aclose()
    assert (http.n, emb.n) == (1, 1)
    assert llm.n == 1  # shared instance closed once per call


async def test_claim_failure_cancels_siblings():
    import asyncio

    deps = make_deps([mk(1)], ["Claim one about graphs.", "Claim two about graphs."])
    cancelled = asyncio.Event()
    started = asyncio.Event()

    class BlockingEmbedder(FakeEmbedder):
        async def embed(self, texts):
            if any("Claim two" in t for t in texts):
                started.set()
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    cancelled.set()
                    raise
            await started.wait()
            raise RuntimeError("boom")

    deps.embedder = BlockingEmbedder()
    with pytest.raises(RuntimeError, match="boom"):
        await find_citations(
            "Claim one about graphs. Claim two about graphs.",
            deps,
            Settings(),
            mode="web",
        )
    assert cancelled.is_set()


async def test_aclose_closes_all_even_if_one_raises():
    class Bad:
        async def aclose(self):
            raise OSError("x")

    class Good:
        n = 0

        async def aclose(self):
            self.n += 1

    class Cache:
        n = 0

        def close(self):
            self.n += 1

    llm, emb, cache = Good(), Good(), Cache()
    deps = make_deps([mk(1)], [CLAIM.text])
    deps.http, deps.fast_llm, deps.judge_llm, deps.embedder, deps.cache = (
        Bad(),
        llm,
        llm,
        emb,
        cache,
    )
    with pytest.raises(OSError):
        await deps.aclose()
    assert (llm.n, emb.n, cache.n) == (1, 1, 1)


async def test_build_deps_with_dummy_keys(monkeypatch, tmp_path):
    from citescout.pipeline.run import build_deps

    monkeypatch.setenv("DEEPSEEK_API_KEY", "dummy")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "dummy")
    deps = build_deps(Settings(cache_path=tmp_path / "sub" / "c.sqlite"))
    try:
        assert [s.name for s in deps.sources] == [
            "openalex",
            "semantic_scholar",
            "arxiv",
        ]
        for obj in (
            deps.http,
            deps.cache,
            deps.crossref,
            deps.dblp,
            deps.arxiv,
            deps.openalex,
            deps.fast_llm,
            deps.judge_llm,
            deps.embedder,
        ):
            assert obj is not None
    finally:
        await deps.aclose()


def test_build_deps_missing_key_raises(monkeypatch, tmp_path):
    from citescout.pipeline.run import build_deps

    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("DASHSCOPE_API_KEY", "dummy")
    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        build_deps(Settings(cache_path=tmp_path / "c.sqlite"))


async def test_unverified_separate_from_rejected():
    fake = mk(9, "Fake")
    flaky = mk(8, "Flaky")
    deps = make_deps([mk(1), fake, flaky], [CLAIM.text])
    real_by_doi = deps.crossref.by_doi

    async def by_doi(doi):
        if doi == flaky.doi:
            raise SourceError("api.crossref.org", 503)
        return await real_by_doi(doi)

    deps.crossref.by_doi = by_doi
    res = await find_for_claim(CLAIM, deps, Settings(), this_year=2026)
    assert res.trace.dropped_by_gate == [fake.key]
    assert res.trace.unverified == [flaky.key]
    rec_keys = {r.paper.key for r in res.recommendations}
    assert fake.key not in rec_keys and flaky.key not in rec_keys


async def test_end_to_end_invariants_hold_for_every_recommendation(monkeypatch):
    """Gate-verified only; evidence inside the returned abstract; ids authoritative."""
    from citescout.pipeline.gate import check_existence as real_check
    from citescout.text import normalize_ws

    papers = [mk(i) for i in range(1, 6)] + [mk(9, "Fake")]
    # Candidates carry bogus DBLP keys; authoritative records differ in abstract.
    papers = [
        p.model_copy(update={"dblp_key": f"bogus/{i}"}) for i, p in enumerate(papers)
    ]
    deps = make_deps(papers, ["Claim one about graphs.", "Claim two about graphs."])
    records = {
        p.doi: p.model_copy(
            update={
                "abstract": "Authoritative abstract without the quote.",
                "dblp_key": None,
            }
        )
        for p in papers
    }

    async def by_doi(doi):
        r = records.get(doi)
        return r if r and r.title.startswith("Real") else None

    deps.crossref.by_doi = by_doi
    statuses: dict[str, str] = {}

    import citescout.pipeline.run as run_mod

    async def spy(paper, **kw):
        out = await real_check(paper, **kw)
        statuses[out.paper.key if out.paper else paper.key] = out.status
        return out

    monkeypatch.setattr(run_mod, "check_existence", spy)
    results = await find_citations(
        "Claim one about graphs. Claim two about graphs.", deps, Settings(), mode="web"
    )
    recs = [r for res in results for r in res.recommendations]
    assert recs
    for r in recs:
        assert statuses[r.paper.key] == "verified"
        assert r.paper.abstract and r.evidence
        assert normalize_ws(r.evidence) in normalize_ws(r.paper.abstract)
        assert r.paper.dblp_key is None  # never taken from the candidate
        assert r.paper.doi == records[r.paper.doi].doi
        assert not r.paper.title.startswith("Fake")


async def test_skipped_judge_batches_in_trace_and_footer():
    from citescout.llm import LLMOutputError
    from citescout.render import claim_to_markdown

    deps = make_deps([mk(i) for i in range(1, 4)], [CLAIM.text])

    def judge_fail(system, user, schema):
        raise LLMOutputError("bad")

    deps.judge_llm = FakeLLM(judge_fail)
    res = await find_for_claim(CLAIM, deps, Settings(), this_year=2026)
    assert res.trace.skipped_batches == 1
    assert "skipped batches: 1" in claim_to_markdown(res)


async def test_fatal_llm_error_aborts_run():
    import httpx
    import openai

    deps = make_deps([mk(1)], [CLAIM.text])
    req = httpx.Request("POST", "http://x")
    err = openai.AuthenticationError(
        "bad key", response=httpx.Response(401, request=req), body=None
    )

    def judge_fail(system, user, schema):
        raise err

    deps.judge_llm = FakeLLM(judge_fail)
    with pytest.raises(openai.AuthenticationError):
        await find_citations(CLAIM.text, deps, Settings(), mode="web")


async def test_too_many_claims_rejected():
    claims = [f"Claim number {i} about graphs." for i in range(21)]
    deps = make_deps([mk(1)], claims)
    with pytest.raises(ValueError, match=r"too many claims \(21 > 20\)"):
        await find_citations(" ".join(claims), deps, Settings(), mode="web")


async def test_claim_concurrency_bounded(monkeypatch):
    import asyncio

    import citescout.pipeline.run as run_mod

    claims = [f"Claim number {i} about graphs." for i in range(10)]
    deps = make_deps([mk(1)], claims)
    active, peak = 0, 0

    async def fake_find_for_claim(claim, *a, **kw):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.01)
        active -= 1
        return run_mod.ClaimResult(
            claim=claim, recommendations=[], cite_command="", trace=run_mod.ClaimTrace()
        )

    monkeypatch.setattr(run_mod, "find_for_claim", fake_find_for_claim)
    results = await find_citations(" ".join(claims), deps, Settings(), mode="web")
    assert len(results) == 10
    assert peak == run_mod.CLAIM_CONCURRENCY == 8


async def test_same_verified_record_recommended_once(monkeypatch):
    """M1: two candidates resolving to one record must not yield \\cite{a,a}."""
    import citescout.pipeline.run as run_mod
    from citescout.pipeline.gate import GateOutcome

    one = mk(1)

    async def same_record(paper, **kw):
        return GateOutcome(status="verified", paper=one, reason="verified")

    monkeypatch.setattr(run_mod, "check_existence", same_record)
    deps = make_deps([mk(1), mk(2), mk(3)], [CLAIM.text])
    res = await find_for_claim(CLAIM, deps, Settings(), this_year=2026)
    assert [r.paper.key for r in res.recommendations] == [one.key]
    assert res.cite_command.count(",") == 0


async def test_dblp_enrichment_failure_marks_degraded_once():
    """M5: DBLP failures during gate enrichment show up in degraded_sources."""

    class BrokenDblp(FakeDblp):
        async def search_title(self, title, limit=3):
            raise SourceError("dblp.org", None, "circuit open")

    deps = make_deps([mk(1), mk(2), mk(3)], [CLAIM.text])
    deps.dblp = BrokenDblp()
    res = await find_for_claim(CLAIM, deps, Settings(), this_year=2026)
    assert res.recommendations
    assert res.trace.degraded_sources.count("dblp") == 1


def test_build_deps_closes_clients_when_cache_fails(monkeypatch, tmp_path):
    """M7: a failure after the LLM clients exist closes them."""
    import citescout.pipeline.run as run_mod

    monkeypatch.setenv("DEEPSEEK_API_KEY", "dummy")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "dummy")
    made = []
    real_llm, real_emb = run_mod.OpenAICompatLLM, run_mod.OpenAICompatEmbedder

    def track(cls):
        def make(*a, **kw):
            obj = cls(*a, **kw)
            made.append(obj)
            return obj

        return make

    monkeypatch.setattr(run_mod, "OpenAICompatLLM", track(real_llm))
    monkeypatch.setattr(run_mod, "OpenAICompatEmbedder", track(real_emb))
    blocker = tmp_path / "file"
    blocker.write_text("not a directory")
    with pytest.raises(OSError):
        run_mod.build_deps(Settings(cache_path=blocker / "sub" / "c.sqlite"))
    assert len(made) == 2 and all(o.client.is_closed() for o in made)


def test_build_deps_closes_llm_when_embedder_fails(monkeypatch, tmp_path):
    import citescout.pipeline.run as run_mod

    monkeypatch.setenv("DEEPSEEK_API_KEY", "dummy")
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    made = []
    real_llm = run_mod.OpenAICompatLLM

    def make(*a, **kw):
        obj = real_llm(*a, **kw)
        made.append(obj)
        return obj

    def broken_local(*a, **kw):
        raise RuntimeError("local embeddings need: pip install 'citescout[local]'")

    monkeypatch.setattr(run_mod, "OpenAICompatLLM", make)
    monkeypatch.setattr(run_mod, "LocalEmbedder", broken_local)
    with pytest.raises(RuntimeError, match="citescout\\[local\\]"):
        run_mod.build_deps(Settings(cache_path=tmp_path / "c.sqlite"))
    assert made and all(o.client.is_closed() for o in made)
    assert not (tmp_path / "c.sqlite").exists()


@pytest.fixture
def fake_fastembed(monkeypatch):
    import fastembed

    class FakeTE:
        def __init__(self, model_name, cache_dir=None, **kw):
            self.model_name, self.cache_dir = model_name, cache_dir

        def embed(self, texts, batch_size=64):
            for t in texts:
                yield [float(len(t)), 1.0]

    monkeypatch.setattr(fastembed, "TextEmbedding", FakeTE)


def _local_settings(tmp_path, **kw):
    local = LLMConfig(base_url="http://127.0.0.1:11434/v1", model="m", api_key_env=None)
    return Settings(
        cache_path=tmp_path / "c.sqlite",
        fast_llm=local,
        judge_llm=local,
        embedding=LLMConfig(provider="local", model="BAAI/bge-small-en-v1.5"),
        **kw,
    )


async def test_build_deps_keyless_llm_and_local_embedder(
    monkeypatch, tmp_path, fake_fastembed
):
    from citescout.llm import LocalEmbedder
    from citescout.pipeline.run import build_deps

    for var in ("DEEPSEEK_API_KEY", "DASHSCOPE_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    deps = build_deps(_local_settings(tmp_path))
    try:
        assert isinstance(deps.embedder, LocalEmbedder)
        assert deps.fast_llm.cache is deps.cache
    finally:
        await deps.aclose()


async def test_build_deps_llm_cache_disabled(monkeypatch, tmp_path, fake_fastembed):
    from citescout.pipeline.run import build_deps

    deps = build_deps(_local_settings(tmp_path, llm_cache=False))
    try:
        assert deps.fast_llm.cache is None
    finally:
        await deps.aclose()


async def test_build_deps_falls_back_to_local_embeddings(
    monkeypatch, tmp_path, fake_fastembed, caplog
):
    import logging

    from citescout.llm import LocalEmbedder
    from citescout.pipeline.run import build_deps

    monkeypatch.setenv("DEEPSEEK_API_KEY", "dummy")
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    with caplog.at_level(logging.INFO, logger="citescout"):
        deps = build_deps(Settings(cache_path=tmp_path / "c.sqlite"))
    try:
        assert isinstance(deps.embedder, LocalEmbedder)
    finally:
        await deps.aclose()
    msgs = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
    assert (
        msgs.count(
            "embedding API key not set; using local CPU embeddings (BAAI/bge-small-en-v1.5)"
        )
        == 1
    )


async def test_llm_tokens_are_per_claim_under_concurrency():
    import asyncio

    class SlowLLM(FakeLLM):
        async def complete_json(self, system, user, schema):
            await asyncio.sleep(0)  # let the other claim run in between
            return await super().complete_json(system, user, schema)

    def deps():
        d = make_deps([mk(1), mk(2), mk(3)], [CLAIM.text])
        d.fast_llm = SlowLLM(d.fast_llm.handler)
        d.judge_llm = SlowLLM(d.judge_llm.handler)
        return d

    alone = await find_for_claim(CLAIM, deps(), Settings(), this_year=2026)
    shared = deps()
    both = await asyncio.gather(
        *(find_for_claim(CLAIM, shared, Settings(), this_year=2026) for _ in "ab")
    )
    assert alone.trace.llm_tokens > 0
    assert [r.trace.llm_tokens for r in both] == [alone.trace.llm_tokens] * 2


async def test_mode_dispatch(monkeypatch):
    import citescout.agent.run as agent_run
    from citescout.pipeline import local, run

    calls = []

    def stub(name):
        async def fn(claim, deps, settings, published_before=None, *, cite_keys=None):
            calls.append(name)
            return ClaimResult(
                claim=claim,
                recommendations=[],
                cite_command="",
                trace=ClaimTrace(),
            )

        return fn

    monkeypatch.setattr(run, "find_for_claim", stub("web"))
    monkeypatch.setattr(local, "find_for_claim_local", stub("pipeline"))
    monkeypatch.setattr(agent_run, "find_for_claim_agent", stub("agent"))
    deps = make_deps([mk(1)], [CLAIM.text])
    for mode in ("web", "pipeline", "agent"):
        await find_citations(CLAIM.text, deps, Settings(), mode=mode)
    await find_citations(CLAIM.text, deps, Settings())  # default
    assert calls == ["web", "pipeline", "agent", "agent"]


async def test_paid_claims_cap():
    from citescout.config import LLMConfig
    from citescout.pipeline.run import PaidClaimsCapError

    text = "Claim one about graphs. Claim two about graphs."
    deps = make_deps([mk(1)], ["Claim one about graphs.", "Claim two about graphs."])
    paid = Settings(max_paid_claims=1)  # default endpoints are DeepSeek: paid
    with pytest.raises(PaidClaimsCapError, match="max_paid_claims=1"):
        await find_citations(text, deps, paid, mode="web")
    local = LLMConfig(base_url="http://localhost:11434/v1", model="qwen")
    free = Settings(max_paid_claims=1, fast_llm=local, judge_llm=local)
    assert not free.is_paid()
    ok = await find_citations(text, deps, free, mode="web")
    assert len(ok) == 2


async def test_settings_k_overrides_ranking_k_in_web_mode():
    papers = [mk(i) for i in range(1, 9)]
    deps = make_deps(papers, [CLAIM.text])
    res = await find_for_claim(CLAIM, deps, Settings(k=7), this_year=2026)
    assert len(res.recommendations) == 7
    res = await find_for_claim(CLAIM, deps, Settings(k=2), this_year=2026)
    assert len(res.recommendations) == 2


async def test_paid_claims_cap_is_cumulative_per_run():
    """The cap counts every find_citations call on the same deps (one run), P2."""
    from citescout.pipeline.run import PaidClaimsCapError

    text = "Claim one about graphs. Claim two about graphs."
    claims = ["Claim one about graphs.", "Claim two about graphs."]
    deps = make_deps([mk(1)], claims)
    paid = Settings(max_paid_claims=3)
    assert len(await find_citations(text, deps, paid, mode="web")) == 2
    with pytest.raises(PaidClaimsCapError, match="max_paid_claims=3") as err:
        await find_citations(text, deps, paid, mode="web")  # 2 + 2 > 3
    assert "2 already counted" in str(err.value)
    assert "already run" not in str(err.value)  # counts include reservations
    local = LLMConfig(base_url="http://localhost:11434/v1", model="qwen")
    free = Settings(max_paid_claims=3, fast_llm=local, judge_llm=local)
    again = await find_citations(text, make_deps([mk(1)], claims), free, mode="web")
    assert len(again) == 2
