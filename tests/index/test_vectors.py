import asyncio

import numpy as np
import pytest
from fakes import FakeEmbedder

from citescout.index.db import connect
from citescout.index.vectors import VectorIndex, embed_papers, paper_text


def _db(tmp_path, n=20):
    db = connect(tmp_path / "p.sqlite")
    for i in range(1, n + 1):
        abstract = None if i == 5 else f"abstract about topic{i} widget{i * 7}"
        db.execute(
            "INSERT INTO papers(id, dblp_key, title, norm_title, abstract, ccf_tier, area,"
            " year, main_track, non_paper) VALUES (?,?,?,?,?,?,?,?,1,0)",
            (
                i,
                f"k{i}",
                f"Title number{i} gadget{i * 3}",
                f"t{i}",
                abstract,
                "A" if i % 2 else "B",
                "os" if i <= 10 else "db",
                2000 + i,
            ),
        )
    db.execute(
        "INSERT INTO papers(id, dblp_key, title, norm_title, main_track, non_paper)"
        " VALUES (100,'x','Workshop','w',0,0)"
    )
    db.commit()
    return db


def _row(db, i):
    return db.execute("SELECT title, abstract FROM papers WHERE id=?", (i,)).fetchone()


def _run(db, out, **kw):
    return asyncio.run(embed_papers(db, FakeEmbedder(), out, **kw))


def test_paper_text():
    assert paper_text("T", "abs") == "T. abs"
    assert paper_text("T", None) == "T"
    assert paper_text("T", "") == "T"
    assert len(paper_text("T", "x" * 5000)) == 2000


def test_embed_and_search_roundtrip(tmp_path):
    db = _db(tmp_path)
    out = tmp_path / "vec"
    assert _run(db, out) == 20
    idx = VectorIndex.load(out)
    assert len(idx) == 20 and idx.dim == 256
    t, a = _row(db, 7)
    q = FakeEmbedder()._vec(paper_text(t, a))
    assert idx.search(q, 3)[0][0] == 7


def test_embed_resumes(tmp_path):
    db = _db(tmp_path)
    out = tmp_path / "vec"
    assert _run(db, out, limit=10) == 10
    assert _run(db, out) == 10
    assert _run(db, out) == 0
    ids = np.concatenate([np.load(p) for p in sorted(out.glob("ids_*.npy"))])
    assert len(ids) == 20 and len(set(ids.tolist())) == 20
    assert np.load(min(out.glob("vec_*.npy"))).dtype == np.float16


def test_title_only_paper_embedded(tmp_path):
    db = _db(tmp_path)
    out = tmp_path / "vec"
    _run(db, out)
    idx = VectorIndex.load(out)
    t, a = _row(db, 5)
    assert a is None
    assert idx.search(FakeEmbedder()._vec(t), 1)[0][0] == 5


def test_allowed_filter(tmp_path):
    db = _db(tmp_path)
    out = tmp_path / "vec"
    _run(db, out)
    idx = VectorIndex.load(out)
    q = FakeEmbedder()._vec("Title number7")
    res = idx.search(q, 5, allowed={3, 4})
    assert {i for i, _ in res} == {3, 4}


def test_dimension_mismatch_raises(tmp_path):
    db = _db(tmp_path)
    out = tmp_path / "vec"
    _run(db, out)
    idx = VectorIndex.load(out)
    with pytest.raises(ValueError, match=r"3.*256|256.*3"):
        idx.search([0.1, 0.2, 0.3], 1)


def test_tier_area_filters_and_order(tmp_path):
    db = _db(tmp_path)
    out = tmp_path / "vec"
    assert _run(db, out, tiers=["A"], areas=["os"]) == 5
    ids = np.load(out / "ids_00000.npy").tolist()
    assert set(ids) == {1, 3, 5, 7, 9}
    assert ids == [9, 7, 5, 3, 1]  # year DESC


def test_small_shards_and_interrupt_safe(tmp_path):
    db = _db(tmp_path)
    out = tmp_path / "vec"
    assert _run(db, out, shard_size=6, batch=4) == 20
    assert len(list(out.glob("ids_*.npy"))) == 4
    assert len(VectorIndex.load(out)) == 20


def test_empty_dir_load(tmp_path):
    with pytest.raises(FileNotFoundError):
        VectorIndex.load(tmp_path / "none")


class _SlowEmbedder(FakeEmbedder):
    def __init__(self):
        self.inflight = 0
        self.max_inflight = 0
        self.calls = 0

    async def embed(self, texts):
        self.inflight += 1
        self.max_inflight = max(self.max_inflight, self.inflight)
        # Later calls finish first, so completion order != submission order.
        n = self.calls
        self.calls += 1
        await asyncio.sleep(max(0.0, 0.06 - 0.01 * n))
        self.inflight -= 1
        return await super().embed(texts)


def test_concurrent_embedding_keeps_order(tmp_path):
    db = _db(tmp_path)
    expected = [
        r[0]
        for r in db.execute(
            "SELECT id FROM papers WHERE main_track=1 AND COALESCE(non_paper,0)=0"
            " ORDER BY ccf_tier IS NULL, ccf_tier, year DESC, id"
        )
    ]
    emb = _SlowEmbedder()
    out = tmp_path / "vec"
    n = asyncio.run(embed_papers(db, emb, out, batch=2, concurrency=4, shard_size=7))
    assert n == 20
    assert 1 < emb.max_inflight <= 4
    ids = np.concatenate([np.load(p) for p in sorted(out.glob("ids_*.npy"))]).tolist()
    assert ids == expected
    idx = VectorIndex.load(out)
    t, a = _row(db, 7)
    assert idx.search(FakeEmbedder()._vec(paper_text(t, a)), 1)[0][0] == 7


def test_concurrency_one_and_limit(tmp_path):
    db = _db(tmp_path)
    emb = _SlowEmbedder()
    n = asyncio.run(
        embed_papers(db, emb, tmp_path / "v", batch=3, concurrency=1, limit=7)
    )
    assert n == 7 and emb.max_inflight == 1


# --- I2: refresh on text change, dedupe, shard checks, model manifest -------------


def test_abstract_added_is_reembedded_and_loaded_once(tmp_path):
    db = _db(tmp_path)
    out = tmp_path / "vec"
    assert _run(db, out, model="fake") == 20
    assert (out / "meta_00000.npy").is_file()
    db.execute(
        "UPDATE papers SET abstract = 'brand new abstract zeppelin' WHERE id = 5"
    )
    db.commit()
    assert _run(db, out, model="fake") == 1
    assert _run(db, out, model="fake") == 0
    idx = VectorIndex.load(out)
    assert len(idx) == 20 and idx.ids.tolist().count(5) == 1
    t, a = _row(db, 5)
    top = idx.search(FakeEmbedder()._vec(paper_text(t, a)), 1)[0]
    assert top[0] == 5 and top[1] == pytest.approx(1.0, abs=1e-3)


def test_legacy_shards_without_meta_are_kept(tmp_path):
    db = _db(tmp_path)
    out = tmp_path / "vec"
    _run(db, out)
    for m in out.glob("meta_*.npy"):
        m.unlink()
    db.execute("UPDATE papers SET abstract = 'changed' WHERE id = 5")
    db.commit()
    assert _run(db, out) == 0


def test_load_rejects_mismatched_shard_lengths(tmp_path):
    out = tmp_path / "vec"
    out.mkdir()
    np.save(out / "ids_00000.npy", np.array([1, 2, 3], dtype=np.int64))
    np.save(out / "vec_00000.npy", np.ones((2, 4), dtype=np.float16))
    with pytest.raises(ValueError, match="ids_00000"):
        VectorIndex.load(out)


def test_load_rejects_mixed_dimensions(tmp_path):
    out = tmp_path / "vec"
    out.mkdir()
    np.save(out / "ids_00000.npy", np.array([1], dtype=np.int64))
    np.save(out / "vec_00000.npy", np.ones((1, 4), dtype=np.float16))
    np.save(out / "ids_00001.npy", np.array([2], dtype=np.int64))
    np.save(out / "vec_00001.npy", np.ones((1, 8), dtype=np.float16))
    with pytest.raises(ValueError, match="dimension"):
        VectorIndex.load(out)


def test_manifest_model_mismatch(tmp_path):
    db = _db(tmp_path)
    out = tmp_path / "vec"
    _run(db, out, model="bge-m3", limit=5)
    assert VectorIndex.load(out).model == "bge-m3"
    with pytest.raises(ValueError, match=r"bge-m3.*other|other.*bge-m3"):
        _run(db, out, model="other")
    assert len(VectorIndex.load(out)) == 5


# --- I4: filtered search is a selected matrix search -------------------------------


def test_filtered_search_50k_of_100k_is_fast(tmp_path):
    import time

    rng = np.random.default_rng(0)
    n, d = 100_000, 64
    vecs = rng.standard_normal((n, d)).astype(np.float32)
    ids = np.arange(1, n + 1, dtype=np.int64)
    # Disallowed (odd) ids lean towards the query, so the best unfiltered hits are
    # all outside the allowed set.
    vecs[ids % 2 == 1, 0] += 20.0
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True)  # shards hold unit vectors
    out = tmp_path / "vec"
    out.mkdir()
    np.save(out / "ids_00000.npy", ids)
    np.save(out / "vec_00000.npy", vecs.astype(np.float16))
    idx = VectorIndex.load(out)
    allowed = set(range(2, n + 1, 2))
    q = np.zeros(d, dtype=np.float32)
    q[0] = 1.0
    t0 = time.perf_counter()
    res = idx.search(q.tolist(), 10, allowed=allowed)
    elapsed = time.perf_counter() - t0
    assert len(res) == 10 and all(i % 2 == 0 for i, _ in res)
    assert [s for _, s in res] == sorted((s for _, s in res), reverse=True)
    # exact: the same top scores as a brute force over the allowed rows (ids can
    # differ only between near-equal scores)
    m = vecs[1::2].astype(np.float16).astype(np.float32)
    best = np.sort(m @ q)[::-1][:10]
    assert [s for _, s in res] == pytest.approx(best.tolist(), abs=1e-5)
    assert elapsed < 1.0, elapsed


def test_filtered_search_never_reconstructs_rows(tmp_path):
    """The filtered path is one selected search, not a per-row Python loop."""
    db = _db(tmp_path)
    out = tmp_path / "vec"
    _run(db, out)
    idx = VectorIndex.load(out)

    def boom(*a, **kw):
        raise AssertionError("per-row reconstruct")

    idx._index.reconstruct = boom
    q = FakeEmbedder()._vec("Title number7 gadget21")
    # k = 1 over 20 rows: the best hit (7) is not allowed.
    res = idx.search(q, 1, allowed={3, 4})
    assert res and res[0][0] in {3, 4}
    assert idx.search(q, 5, allowed=np.array([4, 6], dtype=np.int64))[0][0] in {4, 6}
    assert idx.search(q, 5, allowed=set()) == []
    assert idx.search(q, 5, allowed={999}) == []
