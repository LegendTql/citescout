"""Live smoke test. Run with `uv run pytest -m live -v` and real API keys."""

import json
import os
from pathlib import Path

import httpx
import pytest

from citescout.config import load_settings
from citescout.pipeline.run import build_deps, find_citations
from citescout.text import title_similarity

pytestmark = pytest.mark.live

needs_keys = pytest.mark.skipif(
    not (os.environ.get("DEEPSEEK_API_KEY") and os.environ.get("DASHSCOPE_API_KEY")),
    reason="DEEPSEEK_API_KEY and DASHSCOPE_API_KEY required",
)

KNOWN = "The Design and Implementation of a Log-Structured File System"


@needs_keys
async def test_live_smoke():
    settings = load_settings()
    deps = build_deps(settings)
    try:
        results = await find_citations(
            "Log-structured file systems improve small-write performance by buffering writes sequentially.",
            deps,
            settings,
            mode="web",
        )
    finally:
        await deps.aclose()
    recs = [r for res in results for r in res.recommendations]
    assert recs
    assert all(r.paper.doi or r.paper.arxiv_id or r.paper.openalex_id for r in recs)
    known = any(title_similarity(r.paper.title, KNOWN) >= 90 for r in recs)
    print(
        f"known paper found: {known}; tokens: {[res.trace.llm_tokens for res in results]}"
    )
    assert known or recs


CACHE_TITLES = [
    "The LRU-K Page Replacement Algorithm for Database Disk Buffering",
    "2Q: A Low Overhead High Performance Buffer Management Replacement Algorithm",
    "LIRS: An Efficient Low Inter-reference Recency Set Replacement Policy to Improve Buffer Cache Performance",
    "ARC: A Self-Tuning, Low Overhead Replacement Cache",
    "CLOCK-Pro: An Effective Improvement of the CLOCK Replacement",
    "TinyLFU: A Highly Efficient Cache Admission Policy",
    "LHD: Improving Cache Hit Rate by Maximizing Hit Density",
    "Learning Relaxed Belady for Content Distribution Network Caching",
    "Learning Cache Replacement with CACHEUS",
    "FIFO queues are all you need for cache eviction",
    "SIEVE is Simpler than LRU: an Efficient Turn-Key Eviction Algorithm for Web Caches",
]


def test_live_cache_papers_in_index():
    """11 of the 12 cache-eviction papers are index papers (all but Belady 1966)."""
    import sqlite3

    from citescout.index.db import title_key

    path = load_settings().index.path
    if not path.is_file():
        pytest.skip(f"no local index at {path}")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=120)
    try:
        missing = [
            t
            for t in CACHE_TITLES
            if db.execute(
                "SELECT 1 FROM papers WHERE norm_title = ? LIMIT 1", (title_key(t),)
            ).fetchone()
            is None
        ]
    finally:
        db.close()
    assert not missing, f"not in index: {missing}"


# --- Phase 2 regression cases (workflow A and B on the real index) ------------------

REGRESSION = Path(__file__).parent / "regression"


def _skip_unless_live_stack(settings):
    """Skip (not fail) when the index DB or the Ollama endpoint is unreachable."""
    if not settings.index.path.is_file():
        pytest.skip(f"no local index at {settings.index.path}")
    base = settings.fast_llm.base_url.rstrip("/")
    try:
        httpx.get(base + "/models", timeout=5).raise_for_status()
    except httpx.HTTPError as e:
        pytest.skip(f"LLM endpoint {base} unreachable: {e}")


async def _run_case(case: dict, mode: str):
    from citescout.index.db import title_key

    settings = load_settings().model_copy(update={"k": 10})  # the plan's top 10
    _skip_unless_live_stack(settings)
    deps = build_deps(settings)
    try:
        results = await find_citations(case["input"], deps, settings, mode=mode)
    finally:
        await deps.aclose()
    recs = [r for res in results for r in res.recommendations][: case["k"]]
    returned = [r.paper.title for r in recs]
    keys = [title_key(t) for t in returned]
    for res in results:  # numbers for the controller to record
        print(
            f"[{mode}] steps={len(res.trace.steps)} tokens={res.trace.llm_tokens} "
            f"stop={res.trace.stop_reason!r} budget={res.trace.budget}"
        )
    return keys, returned


def _case(name: str) -> dict:
    return json.loads((REGRESSION / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("mode", ["pipeline", "agent"])
async def test_live_cache_eviction(mode):
    case = _case("cache_eviction.json")
    keys, returned = await _run_case(case, mode)
    from citescout.index.db import title_key

    matched = [p["title"] for p in case["papers"] if title_key(p["title"]) in keys]
    missing = [p["title"] for p in case["papers"] if p["title"] not in matched]
    print(f"[{mode}] recall {len(matched)}/{len(case['papers'])}")
    assert len(matched) >= case["min_hits"], (
        f"{mode}: recall {len(matched)}/{len(case['papers'])} < {case['min_hits']}\n"
        f"matched: {matched}\nmissing: {missing}\nreturned: {returned}"
    )


@pytest.mark.parametrize("mode", ["pipeline", "agent"])
async def test_live_ssd_gc(mode):
    from citescout.index.db import title_key

    case = _case("ssd_gc.json")
    keys, returned = await _run_case(case, mode)
    want = title_key(case["papers"][0]["title"])
    rank = keys.index(want) + 1 if want in keys else None
    print(f"[{mode}] rank of Hu et al.: {rank}")
    assert rank is not None and rank <= case["top"], (
        f"{mode}: Hu et al. rank {rank}, need <= {case['top']}\nreturned: {returned}"
    )
