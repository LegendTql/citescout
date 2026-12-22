import httpx
import pytest

from citescout.config import Settings
from citescout.models import Paper
from citescout.pipeline.rerank import ApiReranker, CrossEncoderReranker
from citescout.pipeline.run import make_reranker

PAPERS = [Paper(title="a", abstract="x"), Paper(title="b"), Paper(title="c")]


class _Cpu:
    def __init__(self):
        self.calls = 0

    async def rerank(self, query, papers):
        self.calls += 1
        return [0.1] * len(papers)


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_scores_come_back_in_document_order():
    seen = {}

    def handler(req):
        import json

        body = json.loads(req.content)
        seen.update(body)
        return httpx.Response(
            200,
            json={
                "results": [
                    {"index": 2, "relevance_score": 0.9},
                    {"index": 0, "relevance_score": 0.5},
                    {"index": 1, "relevance_score": 0.1},
                ]
            },
        )

    r = ApiReranker("http://gpu/v1", "BAAI/bge-reranker-base", client=_client(handler))
    assert await r.rerank("q", PAPERS) == [0.5, 0.1, 0.9]
    assert seen["model"] == "BAAI/bge-reranker-base" and len(seen["documents"]) == 3
    assert await r.rerank("q", []) == []


async def test_failure_falls_back_and_waits_before_retrying():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        return httpx.Response(503)

    now = {"t": 0.0}
    cpu = _Cpu()
    r = ApiReranker(
        "http://gpu/v1",
        "m",
        fallback=cpu,
        retry_after=60,
        client=_client(handler),
        clock=lambda: now["t"],
    )
    assert await r.rerank("q", PAPERS) == [0.1, 0.1, 0.1]
    assert await r.rerank("q", PAPERS) == [0.1, 0.1, 0.1]
    assert calls["n"] == 1 and cpu.calls == 2  # the endpoint was not asked again
    now["t"] = 61.0
    await r.rerank("q", PAPERS)
    assert calls["n"] == 2


async def test_incomplete_answer_is_a_failure():
    def handler(req):
        return httpx.Response(
            200, json={"results": [{"index": 0, "relevance_score": 0.5}]}
        )

    with pytest.raises(ValueError):
        await ApiReranker("http://gpu/v1", "m", client=_client(handler)).rerank(
            "q", PAPERS
        )


def test_make_reranker_backends():
    s = Settings()
    assert isinstance(make_reranker(s), ApiReranker)  # default: the embedding endpoint
    local = Settings()
    local.reranker.backend = "local"
    assert isinstance(make_reranker(local), CrossEncoderReranker)
    off = Settings()
    off.reranker.enabled = False
    assert make_reranker(off) is None
    api = Settings()
    api.reranker.api_base_url = "https://api.example.com/v1"
    r = make_reranker(api)
    assert r.url == "https://api.example.com/v1/rerank"
