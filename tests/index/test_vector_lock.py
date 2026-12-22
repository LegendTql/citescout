import threading
import time
from concurrent.futures import ThreadPoolExecutor

import faiss
import numpy as np

from citescout.index.vectors import VectorIndex


def _index(n=400, dim=16, seed=0):
    rng = np.random.default_rng(seed)
    vecs = rng.normal(size=(n, dim)).astype("float32")
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True)
    flat = faiss.IndexFlatIP(dim)
    flat.add(vecs)
    return VectorIndex(flat, np.arange(1000, 1000 + n)), vecs


class _Slow:
    """The faiss index, slowed down, recording overlap and the size of each call."""

    def __init__(self, inner):
        self.inner, self.d = inner, inner.d
        self.active = self.peak = 0
        self.sizes = []
        self.guard = threading.Lock()

    def search(self, q, k, params=None):
        with self.guard:
            self.active += 1
            self.peak = max(self.peak, self.active)
            self.sizes.append(len(q))
        time.sleep(0.02)
        out = (
            self.inner.search(q, k)
            if params is None
            else self.inner.search(q, k, params=params)
        )
        with self.guard:
            self.active -= 1
        return out


def test_concurrent_searches_are_batched_never_overlap_and_match_single_searches():
    vi, vecs = _index()
    mask_a = vi.row_mask(set(range(1000, 1200)))
    mask_b = vi.row_mask(set(range(1100, 1400)))
    jobs = []
    for i in range(24):
        q = vecs[i * 7].tolist()
        mask = [None, mask_a, mask_b][i % 3]
        jobs.append((q, 3 + i % 5, mask))
    want = [vi.search(q, k, row_mask=m) for q, k, m in jobs]  # one at a time
    slow = _Slow(vi._index)
    vi._batcher._index = slow
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda j: vi.search(j[0], j[1], row_mask=j[2]), jobs))
    assert (
        got == want
    )  # exactly the single-search results, also with filters and mixed k
    assert slow.peak == 1  # never two faiss calls at once
    assert len(slow.sizes) < len(jobs) and max(slow.sizes) > 1  # callers shared calls
    assert sum(slow.sizes) == len(jobs)


def test_a_failing_search_wakes_every_caller_and_the_next_one_works():
    vi, vecs = _index()

    class Boom:
        d = vi._index.d

        def search(self, q, k, params=None):
            time.sleep(0.01)
            raise RuntimeError("faiss down")

    real = vi._batcher._index
    vi._batcher._index = Boom()

    def one(i):
        try:
            vi.search(vecs[i].tolist(), 3)
        except RuntimeError as e:
            return str(e)

    with ThreadPoolExecutor(6) as pool:
        assert list(pool.map(one, range(12))) == ["faiss down"] * 12
    vi._batcher._index = real
    assert len(vi.search(vecs[0].tolist(), 3)) == 3 and not vi._batcher._busy
