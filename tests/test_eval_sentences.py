import gzip
import io
import tarfile
from datetime import date

import httpx

from citescout.evaluation.sentences import (
    build_sentence_items,
    fetch_source,
    resolve_key,
)


def test_sentence_items_resolve_keys_and_set_cutoff(small_db, latex_files):
    items = build_sentence_items(
        small_db, {1: latex_files}, heldout_after=date(2025, 7, 1)
    )
    assert items and all(i.kind == "sentence" and i.truth for i in items)
    assert items[0].published_before == date(2023, 10, 23)
    assert items[0].source["section"] == "related work"
    assert items[0].source["venue"] == "SOSP"
    assert items[0].exclude == ["p:1"] and items[0].split == "seen"


def test_sentence_truth_respects_cutoff(small_db, latex_files):
    items = build_sentence_items(
        small_db, {1: latex_files}, heldout_after=date(2025, 7, 1)
    )
    assert all(t.node != "p:3" for i in items for t in i.truth)
    nodes = {t.node for i in items for t in i.truth}
    assert {"p:2", "p:4", "x:W100"} <= nodes


def test_low_resolution_sentences_dropped(small_db, latex_files):
    items = build_sentence_items(
        small_db, {1: latex_files}, heldout_after=date(2025, 7, 1), min_resolved=1.0
    )
    assert items
    assert all(i.source["keys_resolved"] == i.source["keys_total"] for i in items)


def test_per_paper_and_determinism(small_db, latex_files):
    kw = {"heldout_after": date(2025, 7, 1), "per_paper": 2}
    a = build_sentence_items(small_db, {1: latex_files}, **kw)
    b = build_sentence_items(small_db, {1: latex_files}, **kw)
    assert len(a) == 2 and a == b


def test_resolve_key(small_db):
    assert (
        resolve_key({"doi": "10.5555/1090694.1090708", "title": ""}, small_db).node
        == "p:4"
    )
    assert resolve_key({"doi": "10.1147/SJ.52.0078"}, small_db).node == "x:W100"
    t = {"title": "The {LRU-K} page replacement algorithm for database disk buffering"}
    assert resolve_key(t, small_db).node == "p:2"
    assert resolve_key({"title": "nothing like it"}, small_db) is None


def _tar_gz(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _client(body: bytes, status: int = 200, calls: list | None = None):
    def handler(req):
        if calls is not None:
            calls.append(str(req.url))
        return httpx.Response(status, content=body)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_fetch_source_rejects_path_traversal(tmp_path):
    body = _tar_gz(
        {
            "../evil.tex": b"x",
            "/abs.tex": b"x",
            "main.tex": b"\\documentclass{article}",
            "fig.png": b"png",
            "sub/refs.bib": b"@a{k,}",
        }
    )
    async with _client(body) as c:
        files = await fetch_source("2310.00001", c, tmp_path)
    assert set(files) == {"main.tex", "sub/refs.bib"}


async def test_fetch_source_single_gz_pdf_404_and_cache(tmp_path):
    async with _client(gzip.compress(b"\\documentclass{article}")) as c:
        assert await fetch_source("1", c, tmp_path) == {
            "main.tex": "\\documentclass{article}"
        }
    async with _client(b"%PDF-1.5 ...") as c:
        assert await fetch_source("2", c, tmp_path) is None
    calls: list[str] = []
    async with _client(b"", 404, calls) as c:
        assert await fetch_source("3", c, tmp_path) is None
        assert await fetch_source("3", c, tmp_path) is None
    assert len(calls) == 1
    calls.clear()
    async with _client(b"", 500, calls) as c:
        assert await fetch_source("1", c, tmp_path) is not None  # cached, no request
    assert calls == []


def test_paper_doi_lookup_uses_index(small_db):
    from citescout.evaluation.sentences import PAPER_DOI_SQL

    plan = " ".join(
        str(tuple(r))
        for r in small_db.execute("EXPLAIN QUERY PLAN " + PAPER_DOI_SQL, ("x",))
    )
    assert "SEARCH" in plan and "SCAN papers" not in plan


def test_duplicate_of_source_paper_not_in_truth(small_db, latex_files):
    from citescout.index.db import title_key

    small_db.execute(
        "INSERT INTO papers (id, dblp_key, title, norm_title, year, venue_abbr, main_track,"
        " non_paper) VALUES (9,'k9','Paper One',?,2023,'CoRR',1,0)",
        (title_key("Paper One"),),
    )
    small_db.commit()
    files = dict(latex_files)
    files["refs.bib"] += "\n@article{twin, title = {Paper One}, year = {2023}}\n"
    files["sections/related.tex"] += "\nSee also \\cite{twin,lruk}.\n"
    items = build_sentence_items(small_db, {1: files}, heldout_after=date(2025, 7, 1))
    assert any("See also" in i.text for i in items)
    assert all(t.node not in ("p:1", "p:9") for i in items for t in i.truth)


def test_title_variants_strip_glued_authors_year_and_venue_tags():
    from citescout.evaluation.sentences import title_variants

    v = title_variants(
        "Mohammed Danish Shaikh, Shivaram Venkataraman, and Aditya Akella. 2021. "
        "Atoll: A scalable low-latency serverless platform"
    )
    assert "Atoll: A scalable low-latency serverless platform" in v
    assert "D2FS: Device-Driven Filesystem Garbage Collection" in title_variants(
        "Dongkun Shin, and Youjip Won. 2025. D2FS: Device-Driven Filesystem Garbage Collection"
    )
    assert (
        title_variants(
            "An Automated End-to-End Optimizing Compiler for Deep Learning (OSDI'18)"
        )[-1]
        == "An Automated End-to-End Optimizing Compiler for Deep Learning"
    )
    assert "Fuzz4all: Universal fuzzing with large language models" in title_variants(
        "Fuzz4all: Universal fuzzing with large language models. ICSE '24"
    )
    assert "ELFUZZ: efficient input generation" in title_variants(
        "ELFUZZ: efficient input generation. SEC '25"
    )
    assert "I4: Incremental inference of inductive invariants" in title_variants(
        "Sakallah. I4: Incremental inference of inductive invariants"
    )  # the tail of an author list GROBID cut in the middle
    assert title_variants("Paxos made simple") == ["Paxos made simple"]
    # a title that ends in a name and a year is not cut
    assert title_variants("The Linux Kernel in 2020") == ["The Linux Kernel in 2020"]
