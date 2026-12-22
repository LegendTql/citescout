import pytest
from fakes import FakeReranker

from citescout.config import RerankerConfig, Settings
from citescout.models import Paper
from citescout.pipeline.rerank import CrossEncoderReranker, Reranker


def _p(title: str, abstract: str | None = None) -> Paper:
    return Paper(title=title, abstract=abstract)


async def test_fake_reranker_orders_by_overlap():
    papers = [
        _p("Graph databases"),
        _p("Cache eviction policies", "FIFO queues for cache eviction"),
        _p("Cache design"),
    ]
    scores = await FakeReranker().rerank("cache eviction", papers)
    assert scores[1] > scores[2] > scores[0]


async def test_scores_in_unit_interval_and_aligned():
    r: Reranker = FakeReranker()
    papers = [_p("a b c"), _p("cache eviction"), _p("zzz")]
    scores = await r.rerank("cache eviction", papers)
    assert len(scores) == len(papers)
    assert all(0.0 <= s <= 1.0 for s in scores)
    assert scores == [0.0, 1.0, 0.0]
    assert await r.rerank("", papers) == [0.0, 0.0, 0.0]
    assert await r.rerank("x", []) == []


def test_config_defaults():
    c = RerankerConfig()
    assert (c.enabled, c.model, c.max_candidates) == (
        True,
        "BAAI/bge-reranker-base",
        50,
    )
    assert Settings().reranker == c


@pytest.mark.live
async def test_cross_encoder_live():
    r = CrossEncoderReranker()
    papers = [
        _p("FIFO queues are all you need for cache eviction"),
        _p("A survey of protein folding with deep learning"),
    ]
    scores = await r.rerank("cache eviction", papers)
    assert all(0.0 <= s <= 1.0 for s in scores)
    assert scores[0] > scores[1]


def test_cross_encoder_loads_once_under_concurrency(monkeypatch):
    """Four claims reranking at once must not load the model four times (M1)."""
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    import fastembed.rerank.cross_encoder as ce

    loads = []

    class SlowEncoder:
        def __init__(self, model_name, cache_dir=None):
            loads.append(model_name)
            time.sleep(0.05)  # a model load takes a while

        def rerank(self, query, docs):
            return [0.0 for _ in docs]

    monkeypatch.setattr(ce, "TextCrossEncoder", SlowEncoder)
    r = CrossEncoderReranker("m")
    start = threading.Barrier(4)

    def load():
        start.wait()
        return r._load()

    with ThreadPoolExecutor(4) as pool:
        encoders = list(pool.map(lambda _: load(), range(4)))
    assert loads == ["m"]
    assert all(e is encoders[0] for e in encoders)
