from citescout.config import load_settings


def test_load_settings_defaults(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CITESCOUT_EMAIL", raising=False)
    s = load_settings()
    assert s.fast_llm.model == "deepseek-flash"
    assert s.embedding.model == "text-embedding-v3"
    assert s.budget.hops == 1
    assert s.ranking.recency == 0.30
    assert s.ranking.k == 5
    assert s.contact_email is None


def test_load_settings_toml_and_env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    cfg = tmp_path / "c.toml"
    cfg.write_text("[budget]\nhops = 2\n")
    monkeypatch.setenv("CITESCOUT_EMAIL", "a@b.c")
    s = load_settings(cfg)
    assert s.budget.hops == 2
    assert s.contact_email == "a@b.c"


import pytest
from pydantic import ValidationError

from citescout.config import Budget, LLMConfig, RankingWeights, Settings


def test_example_config_loads(monkeypatch):
    from pathlib import Path

    monkeypatch.delenv("CITESCOUT_EMAIL", raising=False)
    example = Path(__file__).parent.parent / "env" / "config.example.toml"
    s = load_settings(example)
    d = Settings(cache_path=s.cache_path)
    # relative index paths are taken from the config file's folder
    root = example.parent.resolve()
    assert s.index.path == root / d.index.path
    assert s.index.vectors == root / d.index.vectors
    assert s.index.snapshots == root / d.index.snapshots
    same = s.index.model_copy(
        update={
            "path": d.index.path,
            "vectors": d.index.vectors,
            "snapshots": d.index.snapshots,
        }
    )
    assert s.model_copy(update={"index": same}) == d


@pytest.mark.parametrize(
    "model,kwargs",
    [
        (Settings, {"contact_emial": "x"}),
        (Budget, {"max_querys": 3}),
        (RankingWeights, {"recncy": 0.3}),
        (LLMConfig, {"base_url": "u", "model": "m", "api_key_env": "K", "extra": 1}),
    ],
)
def test_unknown_keys_rejected(model, kwargs):
    with pytest.raises(ValidationError):
        model(**kwargs)


@pytest.mark.parametrize(
    "model,kwargs",
    [
        (Budget, {"max_queries": 0}),
        (Budget, {"seeds_per_query": -1}),
        (Budget, {"max_candidates": 0}),
        (Budget, {"judge_batch": 0}),
        (Budget, {"hops": -1}),
        (RankingWeights, {"k": 0}),
        (RankingWeights, {"recency_horizon_years": 0}),
        (RankingWeights, {"recency": -0.1}),
        (RankingWeights, {"local_citations": -1}),
    ],
)
def test_out_of_range_values_rejected(model, kwargs):
    with pytest.raises(ValidationError):
        model(**kwargs)


def test_hops_zero_allowed():
    assert Budget(hops=0).hops == 0


def test_llm_config_keyless_and_provider_defaults():
    c = LLMConfig(base_url="http://127.0.0.1:11434/v1", model="m", api_key_env=None)
    assert c.api_key_env is None and c.provider == "openai"
    assert LLMConfig(base_url="u", model="m", api_key_env="").api_key_env == ""
    assert Settings().llm_cache is True
    with pytest.raises(ValidationError):
        LLMConfig(base_url="u", model="m", provider="cloud")


def test_local_example_block_loads(tmp_path, monkeypatch):
    """The commented 'local GPU server' block in the example config is valid."""
    from pathlib import Path

    monkeypatch.delenv("CITESCOUT_EMAIL", raising=False)
    text = (Path(__file__).parent.parent / "env" / "config.example.toml").read_text()
    start = text.index("# Local GPU server")
    end = text.find("# ------", start)
    block = text[start : end if end != -1 else None]
    body = "\n".join(
        ln[2:]
        for ln in block.splitlines()[1:]
        if ln.startswith("# ") and "=" in ln or ln.startswith("# [")
    )
    p = tmp_path / "c.toml"
    p.write_text(body)
    s = load_settings(p)
    assert s.fast_llm.api_key_env == "" and s.judge_llm == s.fast_llm
    assert s.fast_llm.model == "qwen2.5:14b-instruct"
    assert s.embedding.model == "bge-m3" and s.embedding.api_key_env == ""


def test_partial_llm_section_rejected(tmp_path, monkeypatch):
    monkeypatch.delenv("CITESCOUT_EMAIL", raising=False)
    p = tmp_path / "c.toml"
    p.write_text('[fast_llm]\nmodel = "x"\n')
    with pytest.raises(ValidationError, match="base_url is required"):
        load_settings(p)
    assert LLMConfig(provider="local", model="m").base_url == ""


def test_index_config_defaults():
    from pathlib import Path

    from citescout.config import IndexConfig, Settings

    c = Settings().index
    assert c == IndexConfig()
    assert c.path == Path("data/index/papers.sqlite")
    assert c.vectors == Path("data/index/vectors")
    assert c.snapshots == Path("data/index/snapshots")


def test_index_config_rejects_unknown_key():
    from citescout.config import IndexConfig

    with pytest.raises(ValidationError):
        IndexConfig(pth="x")


def test_partial_ranking_by_kind_override_keeps_other_kinds(tmp_path):
    from citescout.config import load_settings

    cfg = tmp_path / "c.toml"
    cfg.write_text("[ranking_by_kind.topic]\nrecency = 0.5\n")
    s = load_settings(cfg)
    assert set(s.ranking_by_kind) == {"topic", "method", "fact"}
    assert s.ranking_by_kind["topic"].recency == 0.5
    assert s.ranking_by_kind["fact"].recency == 0.30  # default kept
    # the overridden kind keeps its own defaults for the fields not given
    assert s.ranking_by_kind["topic"].co_citation == 0.30
    assert s.ranking_by_kind["topic"].in_field == 0.30
    assert s.ranking_by_kind["method"] == Settings().ranking_by_kind["method"]


def test_full_example_config_loads(monkeypatch):
    """The whole env/config.example.toml (uncommented sections) is valid."""
    from pathlib import Path

    monkeypatch.delenv("CITESCOUT_EMAIL", raising=False)
    s = load_settings(Path(__file__).parent.parent / "env" / "config.example.toml")
    assert s.agent.max_steps == 8 and s.reranker.enabled and s.ablation.use_graph


def test_settings_k_defaults_to_none_and_must_be_positive():
    from citescout.config import Settings

    assert Settings().k is None
    assert Settings(k=10).k == 10
    with pytest.raises(ValidationError):
        Settings(k=0)


def test_topic_defaults_updated():
    by = Settings().ranking_by_kind
    t = by["topic"]
    assert (t.recency, t.venue_kind, t.ccf_tier) == (0.05, 0.05, 0.15)
    assert (t.citations, t.in_field, t.co_citation) == (0.15, 0.30, 0.30)
    m, f = by["method"], by["fact"]
    assert (m.recency, m.venue_kind, m.ccf_tier) == (0.10, 0.15, 0.20)
    assert (m.citations, m.in_field, m.co_citation) == (0.15, 0.25, 0.15)
    assert (f.recency, f.venue_kind, f.ccf_tier) == (0.30, 0.15, 0.15)
    assert (f.citations, f.in_field, f.co_citation) == (0.10, 0.15, 0.15)


def test_tools_config_default_on_and_strict():
    from citescout.config import Settings, ToolsConfig

    assert Settings().tools == ToolsConfig(enabled=True)
    with pytest.raises(ValidationError):
        ToolsConfig(enabld=False)


def _uncomment(block: str) -> str:
    return "\n".join(
        ln[2:]
        for ln in block.splitlines()
        if (ln.startswith("# ") and "=" in ln) or ln.startswith("# [")
    )


def test_gpu_server_and_provider_embedding_blocks_load(tmp_path, monkeypatch):
    """The two commented [embedding] alternatives in the example config are valid."""
    from pathlib import Path

    monkeypatch.delenv("CITESCOUT_EMAIL", raising=False)
    text = (Path(__file__).parent.parent / "env" / "config.example.toml").read_text()
    section = text[text.index("# Our GPU server") :]
    gpu, provider = section.split("# A provider serving the same model", 1)
    provider = provider.split("# Keys:", 1)[0]
    for block, check in (
        (gpu, lambda s: s.embedding.query_model == "qwen3-embedding-8b-query"),
        (provider, lambda s: s.embedding.query_prefix.startswith("Instruct:")),
    ):
        p = tmp_path / "c.toml"
        p.write_text(_uncomment(block))
        assert check(load_settings(p))


def test_prompt_budget_follows_the_model_window():
    s = Settings()
    assert s.fast_llm.model == "deepseek-flash"
    assert s.fast_llm.prompt_budget == 1_000_000 - 32_000
    small = s.fast_llm.model_copy(
        update={"max_context_tokens": 128_000, "reserve_output_tokens": 8_000}
    )
    assert small.prompt_budget == 120_000


def test_cost_uses_the_cache_split_when_known():
    from citescout.evaluation.slots_eval import estimate_usd

    s = Settings()
    # 1M prompt tokens all from cache + 0 output: the hit price only
    assert estimate_usd(1_000_000, s, cache_hit=1_000_000) == pytest.approx(0.006)
    split = estimate_usd(1_000_000, s, cache_hit=500_000, cache_miss=400_000)
    assert split == pytest.approx(0.5 * 0.006 + 0.4 * 0.30 + 0.1 * 1.20)
    assert estimate_usd(1_000_000, s) == pytest.approx(0.85 * 0.30 + 0.15 * 1.20)
