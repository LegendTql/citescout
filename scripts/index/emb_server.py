"""OpenAI-compatible /v1/embeddings server for Qwen3-Embedding (one GPU, 127.0.0.1 only).

Two model names: NAME (documents, no prefix) and NAME-query (the model's query
instruction is prepended). Vectors are truncated to `dimensions` (default EMB_DIM,
Matryoshka) and L2-normalised. Concurrent requests are batched together on the GPU.
"""

import base64
import os
import queue
import threading
from concurrent.futures import Future

import numpy as np
import torch
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer

MODEL_PATH = os.environ.get("EMB_MODEL", "/mnt/data/model/Qwen/Qwen3-Embedding-8B")
NAME = os.environ.get("EMB_NAME", "qwen3-embedding-8b")
DIM = int(os.environ.get("EMB_DIM", "1024"))
MAX_TEXTS = int(os.environ.get("EMB_MAX_BATCH", "64"))
MAXLEN = int(os.environ.get("EMB_MAXLEN", "1024"))

model = SentenceTransformer(
    MODEL_PATH,
    device="cuda",
    model_kwargs={"torch_dtype": torch.bfloat16},
    tokenizer_kwargs={"padding_side": "left"},
)
model.max_seq_length = MAXLEN
QUERY_PROMPT = (model.prompts or {}).get("query", "")

jobs: "queue.Queue[tuple[list[str], Future]]" = queue.Queue()


def _worker() -> None:
    while True:
        batch = [jobs.get()]
        n = len(batch[0][0])
        while n < MAX_TEXTS:
            try:
                job = jobs.get(timeout=0.005)
            except queue.Empty:
                break
            batch.append(job)
            n += len(job[0])
        texts = [t for ts, _ in batch for t in ts]
        try:
            with torch.inference_mode():
                v = model.encode(
                    texts,
                    batch_size=MAX_TEXTS,
                    convert_to_numpy=True,
                    normalize_embeddings=False,
                )
            v = np.asarray(v, dtype=np.float32)
            k = 0
            for ts, fut in batch:
                fut.set_result(v[k : k + len(ts)])
                k += len(ts)
        except Exception as e:  # report to every waiting request
            for _, fut in batch:
                fut.set_exception(e)


threading.Thread(target=_worker, daemon=True).start()
app = FastAPI()


class EmbeddingRequest(BaseModel):
    model: str
    input: str | list[str]
    dimensions: int | None = None
    encoding_format: str | None = None


@app.get("/v1/models")
def models() -> dict:
    ids = [NAME, NAME + "-query"]
    return {"object": "list", "data": [{"id": i, "object": "model"} for i in ids]}


@app.post("/v1/embeddings")
def embeddings(r: EmbeddingRequest) -> dict:
    if r.model not in (NAME, NAME + "-query"):
        raise HTTPException(404, f"unknown model {r.model!r}")
    texts = [r.input] if isinstance(r.input, str) else list(r.input)
    if not texts:
        raise HTTPException(400, "empty input")
    if r.model.endswith("-query"):
        texts = [QUERY_PROMPT + t for t in texts]
    fut: Future = Future()
    jobs.put((texts, fut))
    v = fut.result()
    dim = min(r.dimensions or DIM, v.shape[1])
    v = v[:, :dim]
    v = v / np.clip(np.linalg.norm(v, axis=1, keepdims=True), 1e-12, None)

    def encode(e: np.ndarray):
        if r.encoding_format == "base64":
            return base64.b64encode(e.astype("<f4").tobytes()).decode()
        return e.tolist()

    data = [
        {"object": "embedding", "index": i, "embedding": encode(e)}
        for i, e in enumerate(v)
    ]
    return {
        "object": "list",
        "model": r.model,
        "data": data,
        "usage": {"prompt_tokens": 0, "total_tokens": 0},
    }


# --- /v1/rerank (Jina / Cohere style): cross-encoder relevance scores on the same GPU ---
# RERANK_MODEL: a local cross-encoder folder; RERANK_NAME: the model id clients send.
RERANK_PATH = os.environ.get("RERANK_MODEL", "/mnt/data/ann/lyc/models/bge-reranker-base")
RERANK_NAME = os.environ.get("RERANK_NAME", "BAAI/bge-reranker-base")
RERANK_MAXLEN = int(os.environ.get("RERANK_MAXLEN", "512"))
_reranker = None
_rerank_lock = threading.Lock()


def _get_reranker():
    global _reranker
    with _rerank_lock:
        if _reranker is None:
            from sentence_transformers import CrossEncoder

            _reranker = CrossEncoder(
                RERANK_PATH,
                device="cuda",
                max_length=RERANK_MAXLEN,
                model_kwargs={"torch_dtype": torch.float16},
            )
        return _reranker


class RerankRequest(BaseModel):
    model: str | None = None
    query: str
    documents: list[str]
    top_n: int | None = None
    return_documents: bool = False


@app.post("/v1/rerank")
def rerank(r: RerankRequest) -> dict:
    if r.model not in (None, RERANK_NAME):
        raise HTTPException(404, f"unknown model {r.model!r}")
    if not r.documents:
        return {"model": RERANK_NAME, "results": [], "usage": {"total_tokens": 0}}
    ce = _get_reranker()
    with _rerank_lock, torch.inference_mode():
        # probabilities (sigmoid of the logit), the same scale as the CPU reranker
        scores = ce.predict(
            [(r.query, d) for d in r.documents],
            batch_size=128,
            activation_fn=torch.nn.Sigmoid(),
            convert_to_numpy=True,
        )
    results = [
        {"index": i, "relevance_score": float(s)} for i, s in enumerate(scores)
    ]
    results.sort(key=lambda x: -x["relevance_score"])
    if r.top_n:
        results = results[: r.top_n]
    return {"model": RERANK_NAME, "results": results, "usage": {"total_tokens": 0}}
