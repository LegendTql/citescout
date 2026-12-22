"""Settings loading: TOML file plus environment overrides."""

from __future__ import annotations

import os
import tomllib
from datetime import date
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    PositiveFloat,
    PositiveInt,
    field_validator,
    model_validator,
)

from citescout.models import ClaimKind

# Unknown keys are errors: a typo in the config file must not be ignored silently.
_STRICT = ConfigDict(extra="forbid")


class LLMConfig(BaseModel):
    model_config = _STRICT

    base_url: str = ""  # unused by provider="local"
    model: str
    api_key_env: str | None = None  # None or "": keyless endpoint (local server)
    provider: Literal["openai", "local"] = "openai"  # "local": CPU embeddings only
    # embeddings only: model name served for search queries (e.g. Qwen3's query
    # instruction); documents and the vector manifest use `model`
    query_model: str | None = None
    # embeddings only: text put before every search query, for an API serving the
    # plain model (our GPU server adds Qwen3's instruction itself via `query_model`)
    query_prefix: str | None = None
    # embeddings only: the vector size to ask the API for (`dimensions` of the
    # OpenAI-style embeddings API). Needed when a provider serves the model at its
    # full size and the index holds shorter vectors: Qwen3-Embedding-8B gives 4,096
    # numbers, our index stores the first 1,024 (the model is trained to allow that
    # cut). None: whatever the endpoint returns (our own server already cuts)
    dimensions: PositiveInt | None = None
    # chat models: the model's context window and the room kept for its reply; the
    # prompt budget (context management, compaction) is the difference
    max_context_tokens: PositiveInt = 1_000_000  # deepseek-flash (DeepSeek-V4.1-Flash)
    reserve_output_tokens: PositiveInt = 32_000
    # requests to this model in flight at once (the paper session fans out spots)
    max_concurrency: PositiveInt = 16
    # how long calls wait for an unreachable server (the embedding server, a model's
    # host) to come back, retrying every few seconds, before they fail. 0: fail at
    # once (interactive use). `citescout cite` sets at least 300 s, so a short outage
    # pauses a run instead of silently weakening its answers, and a long one stops it
    # with everything kept
    wait_seconds: float = 0.0

    @property
    def prompt_budget(self) -> int:
        """Prompt tokens a call may use: the context window less the reply's room."""
        return max(1, self.max_context_tokens - self.reserve_output_tokens)

    @model_validator(mode="after")
    def _need_base_url(self) -> LLMConfig:
        if self.provider == "openai" and not self.base_url:
            raise ValueError("base_url is required for OpenAI-compatible endpoints")
        return self


class Budget(BaseModel):
    model_config = _STRICT

    max_queries: PositiveInt = 4
    seeds_per_query: PositiveInt = 10
    hops: int = Field(default=1, ge=0)  # 0 disables graph expansion
    expand_top: PositiveInt = 5
    neighbors_per_seed: PositiveInt = 20
    max_candidates: PositiveInt = 50
    prefilter_top: PositiveInt = 20
    judge_batch: PositiveInt = 10


class RankingWeights(BaseModel):
    model_config = _STRICT

    recency: NonNegativeFloat = 0.30
    venue_kind: NonNegativeFloat = 0.20
    ccf_tier: NonNegativeFloat = 0.20
    citations: NonNegativeFloat = 0.15
    local_citations: NonNegativeFloat = 0.15
    in_field: NonNegativeFloat = 0.0
    co_citation: NonNegativeFloat = 0.0
    k: PositiveInt = 5
    recency_horizon_years: PositiveInt = 10


def _kind_weights() -> dict[ClaimKind, RankingWeights]:
    def w(**kw: float) -> RankingWeights:
        return RankingWeights(local_citations=0.0, **kw)

    return {
        "topic": w(
            recency=0.05,
            venue_kind=0.05,
            ccf_tier=0.15,
            citations=0.15,
            in_field=0.30,
            co_citation=0.30,
        ),
        "method": w(
            recency=0.10,
            venue_kind=0.15,
            ccf_tier=0.20,
            citations=0.15,
            in_field=0.25,
            co_citation=0.15,
        ),
        "fact": w(
            recency=0.30,
            venue_kind=0.15,
            ccf_tier=0.15,
            citations=0.10,
            in_field=0.15,
            co_citation=0.15,
        ),
    }


def _deepseek() -> LLMConfig:
    return LLMConfig(
        base_url="https://api.deepseek.com",
        model="deepseek-flash",
        api_key_env="DEEPSEEK_API_KEY",
    )


def _qwen_embedding() -> LLMConfig:
    return LLMConfig(
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        model="text-embedding-v3",
        api_key_env="DASHSCOPE_API_KEY",
    )


def _default_cache_path() -> Path:
    return Path.home() / ".cache" / "citescout" / "cache.sqlite"


class IndexConfig(BaseModel):
    model_config = _STRICT

    path: Path = Path("data/index/papers.sqlite")
    vectors: Path = Path("data/index/vectors")
    snapshots: Path = Path("data/index/snapshots")
    # Non-main-track tiers that search covers (see index.db.searchable_sql).
    extra_tiers: list[str] = ["workshop", "preprint"]

    @field_validator("path", "vectors", "snapshots")
    @classmethod
    def _expand_user(cls, v: Path) -> Path:
        return v.expanduser()


class FullTextConfig(BaseModel):
    """Paper full text: cached plain text, PDFs kept on disk (see `citescout.fulltext`)."""

    model_config = _STRICT

    enabled: bool = True
    dir: Path = Path("data/fulltext")
    pdf_dir: Path = Path("data/pdfs/fetched")
    fetch_arxiv: bool = True
    fetch_open_access: bool = True
    # Keep a fetched PDF after its text is extracted and verified (default: delete it;
    # the compressed text and a `.src.json` record with the URL stay). PDFs already on
    # disk (`papers.pdf_path`) are never deleted.
    keep_pdfs: bool = False
    # total size of pdf_dir (temporary files unless keep_pdfs); no downloads beyond it
    max_disk_gb: PositiveFloat = 20.0
    max_papers: PositiveInt = 3  # papers read per slot
    passages: PositiveInt = 3  # passages returned per paper

    @field_validator("dir", "pdf_dir")
    @classmethod
    def _expand_user(cls, v: Path) -> Path:
        return v.expanduser()


class ToolsConfig(BaseModel):
    """Official pages and repositories of tools and documentation (Wikidata, GitHub).
    Not cutoff-aware: the evaluation turns it off."""

    model_config = _STRICT

    enabled: bool = True


class WebSearchConfig(BaseModel):
    """General web search, used to find the official page of a named tool, dataset
    or documentation when Wikidata and GitHub know none, and by the agent. On when
    its key is set (the same DeepSeek key as the default models); `provider = "off"`
    or `[tools] enabled = false` turns it off. Only the name of the thing (or the
    agent's short keyword query) is sent, never the sentence."""

    model_config = _STRICT

    provider: Literal["off", "deepseek", "tavily"] = "deepseek"
    # providers tried, in this order, when the one before cannot answer (rate limit,
    # used-up quota, outage, refused key). Each needs its own key; one without a key
    # is left out
    fallback: list[Literal["deepseek", "tavily"]] = []
    base_url: str = "https://api.deepseek.com"  # DeepSeek's Search API
    api_key_env: str = "DEEPSEEK_API_KEY"
    tavily_api_key_env: str = "TAVILY_API_KEY"
    lang: str = "en"  # language of the pages asked for ("" = any)
    count: PositiveInt = 10  # results one search asks for
    max_per_run: PositiveInt = 300  # searches one process may make
    usd_per_search: float = Field(default=0.00075, ge=0.0)  # DeepSeek
    # Tavily, one basic search; depends on your plan, check it
    tavily_usd_per_search: float = Field(default=0.008, ge=0.0)

    @property
    def order(self) -> list[str]:
        """The providers to use, first choice first (empty: web search is off)."""
        if self.provider == "off":
            return []
        return list(dict.fromkeys([self.provider, *self.fallback]))

    def price(self, name: str) -> float:
        return self.tavily_usd_per_search if name == "tavily" else self.usd_per_search


class RerankerConfig(BaseModel):
    model_config = _STRICT

    enabled: bool = True
    # topic claims: places of the reranked selection kept for candidates that at least
    # two of the top `consensus_voters` candidates cite (0 turns it off)
    consensus_reserve: int = Field(default=20, ge=0)
    consensus_voters: PositiveInt = 50
    model: str = "BAAI/bge-reranker-base"
    # "api": a /rerank endpoint (Jina / Cohere style: our GPU embedding server, or a
    # provider's reranker API), with the CPU model as the fallback when it fails;
    # "local": the CPU model only
    backend: Literal["api", "local"] = "api"
    api_base_url: str | None = (
        None  # None: the embedding endpoint (`embedding.base_url`)
    )
    api_model: str | None = None  # None: `model`
    api_key_env: str | None = None  # None with api_base_url None: the embedding's key
    api_timeout: PositiveFloat = 10.0
    max_candidates: PositiveInt = 50  # sent on to the judge
    # topic claims: how many candidates the cross-encoder scores (locally, no LLM
    # cost) before the best `max_candidates` go to the judge; at most max_candidates
    # means no larger pool
    rerank_pool_topic: PositiveInt = 80
    # places among `max_candidates` for candidates in, or citation-linked to, the
    # draft's bibliography (`slots.use_bib`)
    bib_reserve: int = Field(default=20, ge=0)


PreferenceCriterion = Literal["co_cited", "ccf_a", "cited", "recent", "classic"]
PreferencePreset = Literal["default", "recent_top", "classic", "custom"]
# weight of the criterion at each position of an order (1st, 2nd, ...)
POSITION_WEIGHTS: tuple[float, ...] = (1.0, 0.6, 0.35, 0.2, 0.1)
# preset "default": the order depends on what the spot asks for (claim kind); from
# what authors cite (dev set, 2026-12-19): related-work lists lean on co-cited, top
# venue and recent work; support for a claim on established, cited work; facts on
# recent sources
DEFAULT_ORDERS: dict[str, tuple[PreferenceCriterion, ...]] = {
    "topic": ("co_cited", "ccf_a", "recent", "cited"),
    "method": ("cited", "co_cited", "ccf_a"),
    "fact": ("recent", "cited"),
}
PRESET_ORDERS: dict[str, tuple[PreferenceCriterion, ...]] = {
    "recent_top": ("ccf_a", "recent", "co_cited", "cited"),
    "classic": ("cited", "classic", "ccf_a"),
}


class PreferenceConfig(BaseModel):
    """A reader's preference among relevant references (off by default). Criteria, in
    the order of the preset (or `order` for "custom"), weigh POSITION_WEIGHTS:
    co_cited (cited together with the strongest candidates or the draft's
    bibliography), ccf_a (a venue in `ccf_tiers`), cited (citations a year since
    publication, up to `min_cites_per_year`), recent (within `recent_years`), classic
    (older than `classic_years` and well cited). Preferred papers get selection
    places and a ranking bonus; relevance still comes first, nothing is filtered."""

    model_config = _STRICT

    enabled: bool = False
    preset: PreferencePreset = "default"
    order: list[PreferenceCriterion] = []  # preset "custom"
    ccf_tiers: list[Literal["A", "B", "C"]] = ["A"]
    recent_years: int = Field(default=3, ge=0)
    classic_years: int = Field(default=10, ge=0)
    min_cites_per_year: float = Field(default=20.0, gt=0)
    # places among the reranker's `max_candidates` for candidates whose preference
    # score is at least MIN_PREFERENCE
    reserve: int = Field(default=10, ge=0)
    # final ranking: + bonus x preference score (0..1)
    bonus: NonNegativeFloat = 0.15

    def order_for(self, kind: str) -> tuple[PreferenceCriterion, ...]:
        """The criteria, most important first, for a claim of `kind`."""
        if self.preset == "custom":
            return tuple(dict.fromkeys(self.order))
        if self.preset in PRESET_ORDERS:
            return PRESET_ORDERS[self.preset]
        return DEFAULT_ORDERS.get(kind, DEFAULT_ORDERS["topic"])


class AgentBudget(BaseModel):
    """Per-claim limits of the Crawler loop (workflow B)."""

    model_config = _STRICT

    max_steps: PositiveInt = 8
    max_candidates: PositiveInt = 200
    max_seconds: PositiveFloat = 60.0
    max_tokens: PositiveInt = 30_000
    low_score: float = Field(default=0.3, ge=0.0, le=1.0)  # corrective-rule threshold


class ClosureConfig(BaseModel):
    """Citation closure for topic claims (`shared_tail`): the works co-cited by up to
    `max_accepted` accepted papers (top `k`) are judged and ranked with the rest."""

    model_config = _STRICT

    enabled: bool = True
    max_accepted: PositiveInt = 15
    k: PositiveInt = 10


class EvalConfig(BaseModel):
    """Evaluation harness settings (`citescout eval`)."""

    model_config = _STRICT

    heldout_after: date = date(2025, 7, 1)  # source papers on/after this are `heldout`
    # USD per million tokens (cost estimates; deepseek-flash, peak rates, 2026-12):
    # input on a prompt-cache miss, input on a hit, output
    price_per_mtok_in: float = 0.30
    price_per_mtok_in_hit: float = 0.006
    price_per_mtok_out: float = 1.20
    judge_concurrency: PositiveInt = 4
    # title table (`citescout eval build-titles`) for the L0 / audit existence check
    titles_path: Path = Path("data/index/titles.sqlite")


class AblationConfig(BaseModel):
    """Switches for the evaluation ablations (spec §7 rows A1-A5, B+).

    Read where each stage lives: `Toolbox` (vectors, graph), `rerank_top` and the
    Crawler's reranker (reranker), `shared_tail` / judging / ranking (claim types: off
    means every claim is a `topic` judged with the v1 rules and `Settings.ranking`),
    `find_for_claim_agent` (self-check), `shared_tail` (citation closure). They travel
    in `Settings.ablation`.
    """

    model_config = _STRICT

    use_vectors: bool = True
    use_graph: bool = True
    use_reranker: bool = True
    use_claim_types: bool = True
    use_selfcheck: bool = True
    use_closure: bool = True
    use_extra_tiers: bool = True  # False: workshop/preprint rows are not searchable
    use_cited_like: bool = True  # candidates from contexts that read like the claim
    use_suggest: bool = True  # on since Phase 4b re-measurement (docs/superpowers/decisions/2026-12-14-phase4b-results.md)


class SlotsConfig(BaseModel):
    """The slots engine: open-search text and list length, escalation, agent budget."""

    model_config = _STRICT

    # what an open spot is searched and judged on: its property (what the cited work
    # must be or state), not the whole sentence. Run 2 (2026-12-21): judged on the
    # whole sentence, 33 of 67 written papers stated the spot's claim; on the spot's
    # own words (list items), 31 of 32
    open_query: Literal["sentence", "property", "both"] = "property"
    # the vector query of an open slot starts with the document title and the
    # sentence's section when known ("<title>. <section>: <query>"); keyword search
    # keeps the plain query. Off: on the dev spots the title lowered the gold in the
    # vector top 50 from 106 to 98 (329 gold; 2026-12-19)
    query_context: bool = False
    # class-of-work slots ("prior systems for X"): the model is asked for the class's
    # representative papers, classic and recent, instead of papers for a claim.
    # use_bib, category_suggest and reranker.rerank_pool_topic=80 on since the dev
    # comparison of 2026-12-19 (32 broad spots: 24 -> 29 of 97 author citations,
    # 5 spots better, none worse; docs/superpowers/decisions/2026-12-19-recall-diagnosis.md)
    category_suggest: bool = True
    # the draft's bibliography as a search channel for open slots: its papers that
    # match the query (`bib_k`) join the candidates, and candidates linked to it by
    # citations get `reranker.bib_reserve` selection places
    use_bib: bool = True
    # the paper being written (title, abstract, authors, .bib, the authors' own papers)
    # goes first in every prompt of a request and feeds the own-work channel
    paper_memory: bool = True
    # with a paper session, keep the paper context at the start of the prompts as the
    # text first sent and put later bibliography changes at the end of the system
    # prompt (`paper_memory.frozen`), so an inserted reference does not make the
    # provider's prefix cache miss. False: the context is written anew every time
    freeze_prefix: bool = True
    # the most one citation spot may take, model calls and the agent included; a spot
    # that runs out returns "check needed: timed out" (and is done again on a re-run)
    spot_max_seconds: PositiveFloat = 150.0
    # the most one sentence analysis may take
    analysis_max_seconds: PositiveFloat = 90.0
    # one-click citing: every result carries the keys the engine would write without
    # review (keys already in the .bib, verified named things, official tool pages,
    # every paper rated as supporting an open claim); see `pipeline.auto`
    auto_cite: bool = False
    # a paper session per paper (API and CLI scans): history, answered claims and the
    # user's decisions kept across Finds and scans (see citescout.session)
    session: bool = True
    own_k: PositiveInt = 3  # the authors' own papers matching a claim, as candidates
    bib_k: PositiveInt = 10
    open_k: PositiveInt = 10
    escalate: bool = True
    # a body-of-work slot whose results look weak also goes to the agent: no result
    # confirmed to fit, or the newest result `stale_years` or more before the cutoff
    # (0 turns the age test off)
    escalate_weak: bool = True
    stale_years: int = Field(default=5, ge=0)
    agent_mode: Literal["single", "pair"] = "single"
    agent_max_steps: PositiveInt = 6  # ceiling; the effort level gives 2 / 4 / 6 turns
    agent_effort: Literal["auto", "low", "medium", "high"] = "auto"
    agent_max_tokens: PositiveInt = 15_000
    agent_max_seconds: PositiveFloat = 45.0
    agent_protocol: Literal["tools", "json"] = (
        "tools"  # native tool calls, or JSON actions
    )
    agent_max_parallel: PositiveInt = 3  # tool calls run per model turn
    # when the agent runs out of turns, tokens or time with results on its table, give
    # it one last turn in which only `answer` and `give_up` run, instead of dropping
    # what it found. On by the user's decision (2026-12-21); not measured yet, so
    # evaluation rows record it (`agent_last_step`) for an on / off comparison
    agent_last_step: bool = True
    # a model check that a named result fits what the sentence says about it
    content_check: bool = True
    # one-click citing: a named thing is written only when the judge chose its paper
    # as THE reference for it among the top candidates (one model call per named
    # spot). false: the name standing in the title or abstract is enough
    origin_check: bool = True
    # a name resolved once in a paper is reused by its later spots
    memory: bool = True


class Settings(BaseModel):
    model_config = _STRICT

    contact_email: str | None = None
    fast_llm: LLMConfig = Field(default_factory=_deepseek)
    judge_llm: LLMConfig = Field(default_factory=_deepseek)
    embedding: LLMConfig = Field(default_factory=_qwen_embedding)
    # A second place to embed search queries, used only while the first cannot be
    # reached: typically `embedding` is your own GPU server and this a provider's API
    # serving the SAME model (the query must be embedded by the model that built the
    # index). The first is tried again every minute. Papers are never embedded here
    # (building the index is a bulk job: it must not move to a paid API by itself).
    embedding_fallback: LLMConfig | None = None
    s2_api_key_env: str = "S2_API_KEY"
    cache_path: Path = Field(default_factory=_default_cache_path)
    llm_cache: bool = True
    budget: Budget = Field(default_factory=Budget)
    ranking: RankingWeights = Field(default_factory=RankingWeights)
    ranking_by_kind: dict[ClaimKind, RankingWeights] = Field(
        default_factory=_kind_weights
    )
    index: IndexConfig = Field(default_factory=IndexConfig)
    reranker: RerankerConfig = Field(default_factory=RerankerConfig)
    fulltext: FullTextConfig = Field(default_factory=FullTextConfig)
    tools: ToolsConfig = Field(default_factory=ToolsConfig)
    web_search: WebSearchConfig = Field(default_factory=WebSearchConfig)
    agent: AgentBudget = Field(default_factory=AgentBudget)
    ablation: AblationConfig = Field(default_factory=AblationConfig)
    closure: ClosureConfig = Field(default_factory=ClosureConfig)
    slots: SlotsConfig = Field(default_factory=SlotsConfig)
    preferences: PreferenceConfig = Field(default_factory=PreferenceConfig)
    eval: EvalConfig = Field(default_factory=EvalConfig)
    max_paid_claims: PositiveInt = 200  # cap for runs on a paid LLM endpoint
    # References per claim in every mode; when set it overrides `ranking.k` (web) and
    # `ranking_by_kind.<kind>.k` (pipeline, agent). CLI: --k.
    k: PositiveInt | None = None

    @field_validator("ranking_by_kind", mode="before")
    @classmethod
    def _merge_kind_defaults(cls, v: object) -> object:
        """A partial override (e.g. only `[ranking_by_kind.topic]`) keeps the other kinds."""
        if isinstance(v, dict):
            defaults = _kind_weights()
            merged: dict = dict(defaults)
            for kind, entry in v.items():
                if isinstance(entry, dict) and kind in defaults:
                    merged[kind] = {**defaults[kind].model_dump(), **entry}
                else:
                    merged[kind] = entry
            return merged
        return v

    def is_paid(self) -> bool:
        """True when a configured LLM endpoint is not on this machine."""
        return any(
            _is_paid_url(c.base_url)
            for c in (self.fast_llm, self.judge_llm)
            if c.provider == "openai"
        )


def _is_paid_url(base_url: str) -> bool:
    host = (urlparse(base_url).hostname or "").lower()
    return host not in {"localhost", "127.0.0.1", "::1"}


def config_dir() -> Path:
    """The user's CiteScout config directory (holds config.toml and serve_token)."""
    return Path.home() / ".config" / "citescout"


def _find_config(path: Path | None) -> Path | None:
    if path is not None:
        return path
    for cand in (
        Path.cwd() / "env" / "config.toml",
        config_dir() / "config.toml",
    ):
        if cand.is_file():
            return cand
    return None


class ConfigError(tomllib.TOMLDecodeError):
    """A config file the TOML parser accepts but CiteScout cannot use (the CLI reports
    it like a TOML error: exit code 2)."""

    def __init__(self, msg: str) -> None:
        ValueError.__init__(self, msg)


def export_keys(keys: object) -> list[str]:
    """Put the `[keys]` table of a config file into the environment, without replacing
    a variable that is already set (the environment wins). Empty values are skipped.
    Returns the names set (never values); the keys are not kept in the settings."""
    if keys is None:
        return []
    if not isinstance(keys, dict):
        raise ConfigError('[keys] must be a table of NAME = "value" lines')
    names: list[str] = []
    for name, value in keys.items():
        if not (isinstance(name, str) and name.isidentifier()):
            raise ConfigError(f"[keys]: {name!r} is not a variable name")
        if not isinstance(value, str):
            raise ConfigError(f"[keys] {name}: the value must be a string")
        if value and name not in os.environ:
            os.environ[name] = value
            names.append(name)
    return names


def load_settings(path: Path | None = None) -> Settings:
    """Load settings from an explicit path, env/config.toml, or the user config.

    The file's `[keys]` table goes into the environment (a variable already set wins)
    and is not kept in the settings. Relative index paths are taken from the config
    file's folder."""
    found = _find_config(path)
    data: dict = {}
    if found is not None:
        with open(found, "rb") as f:
            data = tomllib.load(f)
        export_keys(data.pop("keys", None))
        idx = data.get("index")
        if isinstance(idx, dict):
            for k in ("path", "vectors", "snapshots"):
                v = idx.get(k)
                if isinstance(v, str) and v and not Path(v).expanduser().is_absolute():
                    idx[k] = str((found.parent / v).resolve())
    if "cache_path" in data:
        data["cache_path"] = Path(str(data["cache_path"])).expanduser()
    email = os.environ.get("CITESCOUT_EMAIL")
    if email:
        data["contact_email"] = email
    return Settings(**data)


def effective_tiers(settings: Settings) -> list[str]:
    """Extra tiers search covers: the configured ones unless the ablation turns them off."""
    return list(settings.index.extra_tiers) if settings.ablation.use_extra_tiers else []
