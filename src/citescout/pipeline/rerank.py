"""Cross-encoder reranking of candidate papers against a query."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import threading
from pathlib import Path
from typing import Any, Protocol

from citescout.models import Paper
from citescout.text import paper_text

log = logging.getLogger(__name__)


class Reranker(Protocol):
    async def rerank(self, query: str, papers: list[Paper]) -> list[float]:
        """One relevance score in [0, 1] per paper, in the same order."""
        ...


def _sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


class CrossEncoderReranker:
    """fastembed TextCrossEncoder on CPU; the model loads once, on first use.

    Concurrent claims rerank from worker threads: a lock keeps the load single.
    """

    def __init__(
        self, model: str = "BAAI/bge-reranker-base", cache_dir: Path | None = None
    ) -> None:
        self.model = model
        self.cache_dir = cache_dir
        self._encoder = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._encoder is None:
                try:
                    from fastembed.rerank.cross_encoder import TextCrossEncoder
                except ImportError:
                    raise RuntimeError(
                        "the reranker needs: pip install 'citescout[local]'"
                    ) from None
                self._encoder = TextCrossEncoder(
                    model_name=self.model,
                    cache_dir=str(self.cache_dir) if self.cache_dir else None,
                )
            return self._encoder

    def _rerank_sync(self, query: str, docs: list[str]) -> list[float]:
        return [_sigmoid(float(s)) for s in self._load().rerank(query, docs)]

    async def rerank(self, query: str, papers: list[Paper]) -> list[float]:
        if not papers:
            return []
        docs = [paper_text(p.title, p.abstract) for p in papers]
        return await asyncio.to_thread(self._rerank_sync, query, docs)


class ApiReranker:
    """A /rerank endpoint (Jina / Cohere style: POST {model, query, documents} ->
    {results: [{index, relevance_score}]}): our GPU embedding server or a provider's
    reranker API. Scores are expected in [0, 1] (probabilities).

    On any failure the call goes to `fallback` (the CPU model) and the endpoint is not
    tried again for `retry_after` seconds; without a fallback the error propagates
    (the pipeline then keeps the first-stage order and notes "reranker").
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        fallback: Reranker | None = None,
        timeout: float = 10.0,
        retry_after: float = 300.0,
        client=None,
        clock=None,
    ) -> None:
        import time

        import httpx

        self.url = base_url.rstrip("/") + "/rerank"
        self.model = model
        self.fallback = fallback
        self.retry_after = retry_after
        self._clock = clock or time.monotonic
        self._down_until = float("-inf")
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        # local endpoints (127.0.0.1) bypass any proxy in the environment
        local = base_url.startswith(("http://127.0.0.1", "http://localhost"))
        self._client = client or httpx.AsyncClient(
            timeout=timeout, headers=headers, trust_env=not local
        )
        self.used_fallback = 0

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _remote(self, query: str, docs: list[str]) -> list[float]:
        r = await self._client.post(
            self.url,
            json={
                "model": self.model,
                "query": query,
                "documents": docs,
                "return_documents": False,
            },
        )
        r.raise_for_status()
        scores = [0.0] * len(docs)
        seen = 0
        for item in r.json()["results"]:
            scores[int(item["index"])] = float(item["relevance_score"])
            seen += 1
        if seen != len(docs):
            raise ValueError(f"rerank answered {seen} of {len(docs)} documents")
        return scores

    async def rerank(self, query: str, papers: list[Paper]) -> list[float]:
        if not papers:
            return []
        if self._clock() >= self._down_until:
            try:
                return await self._remote(
                    query, [paper_text(p.title, p.abstract) for p in papers]
                )
            except Exception as e:
                log.warning(
                    "rerank endpoint %s failed (%r); using the fallback", self.url, e
                )
                self._down_until = self._clock() + self.retry_after
                if self.fallback is None:
                    raise
        if self.fallback is None:
            raise RuntimeError("rerank endpoint unavailable and no fallback")
        self.used_fallback += 1
        return await self.fallback.rerank(query, papers)


class RecordedReranker:
    """Reranker scores of an experiment (`cite --record` / `--replay`), kept in the
    reply log next to the model replies (`llm.RecordedEmbedder`). A cross-encoder
    scores each (query, paper) pair on its own, so a replay takes the recorded score
    of every pair it has seen and scores only new ones: the CPU model took most of
    a replay's time (about 25 minutes a paper, 12 cores)."""

    def __init__(self, inner: Reranker, replies: Any) -> None:
        self.inner, self.replies = inner, replies

    def __getattr__(self, name: str) -> Any:  # model, aclose, ...
        return getattr(self.inner, name)

    async def rerank(self, query: str, papers: list[Paper]) -> list[float]:
        model = str(getattr(self.inner, "model", "") or "")
        keys = [
            "rerank:"
            + hashlib.sha256(
                json.dumps([model, query, paper_text(p.title, p.abstract)]).encode()
            ).hexdigest()
            for p in papers
        ]
        out: list[float | None] = [self.replies.get(k) for k in keys]
        todo = [i for i, v in enumerate(out) if v is None]
        if todo:
            new = await self.inner.rerank(query, [papers[i] for i in todo])
            for i, score in zip(todo, new, strict=True):
                out[i] = float(score)
                self.replies.keep(keys[i], out[i])
        return [v for v in out if v is not None]
