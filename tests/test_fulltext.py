import asyncio
import gzip
import hashlib
import json
import os
import shutil
import stat
import time
from pathlib import Path

import httpx
import pytest
import respx

from citescout import fulltext as ft
from citescout.config import FullTextConfig, Settings
from citescout.fulltext import (
    FullTextStore,
    MirrorUnavailable,
    arxiv_mirror_url,
    passages,
    quote_in,
    title_overlap,
)
from citescout.index.db import connect
from citescout.index.search import LocalIndex
from citescout.models import Paper

LONG = ("Our system reaches 93.4 percent throughput on the benchmark. " * 20).strip()
PDF = b"%PDF-1.4\n" + b"x" * 200
MIRROR = "https://storage.googleapis.com/arxiv-dataset/"


def sha(key: str) -> str:
    return hashlib.sha1(key.encode()).hexdigest()


def paper(**kw) -> Paper:
    kw.setdefault("title", "A paper")
    kw.setdefault("arxiv_id", "2001.00001")
    return Paper(**kw)


class Net:
    """Injected fetcher, lister and clock: no network, no real sleeping."""

    def __init__(self, responses=None, listing=None):
        self.responses = responses or {}
        self.listing = listing or {}
        self.requests: list[tuple[str, float]] = []
        self.now = 1000.0

    def clock(self):
        return self.now

    async def sleep(self, s):
        self.now += s

    async def fetch(self, url):
        self.requests.append((url, self.now))
        await asyncio.sleep(0)
        if url in self.responses:
            return self.responses[url]
        if url.endswith("/robots.txt"):
            return 404, b""
        return 404, b""

    async def lister(self, prefix):
        return self.listing.get(prefix, [])

    def pdf_requests(self):
        return [(u, t) for u, t in self.requests if not u.endswith("/robots.txt")]


def make_store(tmp_path, net=None, *, index=None, openalex=None, convert=None, **cfg):
    net = net or Net()
    calls = []

    async def default_convert(path):
        calls.append(path)
        return LONG

    cfgobj = FullTextConfig(dir=tmp_path / "ft", pdf_dir=tmp_path / "pdfs", **cfg)
    store = FullTextStore(
        cfgobj,
        index=index,
        openalex=openalex,
        fetch=net.fetch,
        lister=net.lister,
        convert=convert or default_convert,
        clock=net.clock,
        sleep=net.sleep,
    )
    store.convert_calls = calls
    return store, net


class FakeOpenAlex:
    def __init__(self, url):
        self.url = url
        self.calls = 0

    async def pdf_url(self, paper):
        self.calls += 1
        return self.url


# ---- config -------------------------------------------------------------------


def test_config_defaults():
    c = Settings().fulltext
    assert c.enabled and c.fetch_arxiv and c.fetch_open_access
    assert (c.max_disk_gb, c.max_papers, c.passages) == (20.0, 3, 3)
    assert c.dir.name == "fulltext" and c.pdf_dir.parts[-2:] == ("pdfs", "fetched")


# ---- mirror names --------------------------------------------------------------


async def test_mirror_new_style_picks_highest_version():
    seen = []

    async def lister(prefix):
        seen.append(prefix)
        return [
            "arxiv/arxiv/pdf/2001/2001.00001v1.pdf",
            "arxiv/arxiv/pdf/2001/2001.00001v10.pdf",
            "arxiv/arxiv/pdf/2001/2001.00001v2.pdf",
            "arxiv/arxiv/pdf/2001/2001.000012v3.pdf",  # another id
            "arxiv/arxiv/pdf/2001/2001.00001v3.txt",
        ]

    url = await arxiv_mirror_url("2001.00001", lister)
    assert url == MIRROR + "arxiv/arxiv/pdf/2001/2001.00001v10.pdf"
    assert seen == ["arxiv/arxiv/pdf/2001/2001.00001"]


async def test_mirror_old_style_and_version_suffix():
    seen = []

    async def lister(prefix):
        seen.append(prefix)
        return ["arxiv/cs/pdf/0301/0301001v2.pdf", "arxiv/cs/pdf/0301/0301001v1.pdf"]

    assert await arxiv_mirror_url("cs/0301001", lister) == (
        MIRROR + "arxiv/cs/pdf/0301/0301001v2.pdf"
    )
    assert seen == ["arxiv/cs/pdf/0301/0301001"]
    assert await arxiv_mirror_url("cs/0301001v2", lister) is not None


async def test_mirror_nothing_or_bad_id_or_error():
    async def empty(prefix):
        return ["arxiv/arxiv/pdf/2001/2001.000019v1.pdf"]

    async def boom(prefix):
        raise RuntimeError("down")

    assert await arxiv_mirror_url("2001.00001", empty) is None
    assert await arxiv_mirror_url("not an id", empty) is None
    with pytest.raises(MirrorUnavailable):
        await arxiv_mirror_url("2001.00001", boom)


# ---- local / cache -------------------------------------------------------------


def _index_with_pdf(tmp_path, pdf_path_value):
    db = connect(tmp_path / "i.sqlite")
    db.execute(
        "INSERT INTO papers (id, dblp_key, title, norm_title, year, main_track,"
        " non_paper, pdf_path) VALUES (1,'k1','T','t',2020,1,1,?)",
        (pdf_path_value,),
    )
    db.commit()
    db.close()
    return LocalIndex(tmp_path / "i.sqlite", None)


async def test_local_pdf_then_cache(tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(PDF)
    idx = _index_with_pdf(tmp_path, str(pdf))
    store, net = make_store(tmp_path, index=idx)
    p = paper(index_id=1)
    assert await store.text(p) == LONG
    assert store.source(p) == "local"
    assert len(store.convert_calls) == 1
    assert await store.text(p) == LONG
    assert store.source(p) == "cache"
    assert len(store.convert_calls) == 1
    assert (tmp_path / "ft" / f"{sha(p.key)}.txt.gz").is_file()
    assert net.requests == []
    idx.close()


def test_index_pdf_path_relative_absolute_and_errors(tmp_path):
    (tmp_path / "pdfs").mkdir()
    (tmp_path / "pdfs" / "a.pdf").write_bytes(PDF)
    idx = _index_with_pdf(tmp_path, "pdfs/a.pdf")  # relative to the db directory
    assert idx.pdf_path("p:1") == tmp_path / "pdfs" / "a.pdf"
    assert idx.pdf_path("p:2") is None
    assert idx.pdf_path("x:W1") is None
    idx.close()
    (tmp_path / "i.sqlite").unlink()
    idx = _index_with_pdf(tmp_path, "error:404")
    assert idx.pdf_path("p:1") is None
    idx.close()


async def test_paper_without_key_is_not_cached(tmp_path):
    store, _ = make_store(tmp_path)
    # a Paper always has a title-based key, so emulate a missing key

    class NoKey(Paper):
        @property
        def key(self):
            return ""

    assert await store.text(NoKey(title="x")) is None
    assert not (tmp_path / "ft").exists() or not list((tmp_path / "ft").iterdir())


async def test_no_source_gives_none_and_marker(tmp_path):
    store, net = make_store(tmp_path)
    p = Paper(title="Some title only")
    assert await store.text(p) is None
    assert store.source(p) == "none"
    marker = tmp_path / "ft" / f"{sha(p.key)}.none.json"
    data = json.loads(marker.read_text())
    assert data["reason"] and "time" in data
    assert net.requests == []


async def test_fresh_marker_skips_old_marker_retries(tmp_path):
    net = Net({MIRROR + "arxiv/arxiv/pdf/2001/2001.00001v1.pdf": (200, PDF)})
    net.listing["arxiv/arxiv/pdf/2001/2001.00001"] = [
        "arxiv/arxiv/pdf/2001/2001.00001v1.pdf"
    ]
    store, _ = make_store(tmp_path, net)
    p = paper()
    marker = tmp_path / "ft" / f"{sha(p.key)}.none.json"
    marker.parent.mkdir(parents=True)
    marker.write_text(json.dumps({"reason": "x", "time": time.time() - 3600}))
    assert await store.text(p) is None and net.requests == []
    marker.write_text(json.dumps({"reason": "x", "time": time.time() - 8 * 86400}))
    assert await store.text(p) == LONG
    assert not marker.exists()


async def test_short_text_is_none(tmp_path):
    async def short(path):
        return "too short"

    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(PDF)
    idx = _index_with_pdf(tmp_path, str(pdf))
    store, _ = make_store(tmp_path, index=idx, convert=short)
    assert await store.text(paper(index_id=1)) is None
    idx.close()


# ---- arXiv ---------------------------------------------------------------------

M1 = "arxiv/arxiv/pdf/2001/2001.00001v1.pdf"


async def test_mirror_used_arxiv_org_not_touched(tmp_path):
    net = Net({MIRROR + M1: (200, PDF)}, {"arxiv/arxiv/pdf/2001/2001.00001": [M1]})
    store, net = make_store(tmp_path, net)
    assert await store.text(paper()) == LONG
    assert store.source(paper()) == "arxiv"
    assert [u for u, _ in net.requests] == [MIRROR + M1]


async def test_arxiv_org_fallback_with_15s_spacing(tmp_path):
    net = Net(
        {
            "https://arxiv.org/pdf/2001.00001": (200, PDF),
            "https://arxiv.org/pdf/2001.00002": (200, PDF),
            "https://arxiv.org/robots.txt": (200, b"User-agent: *\nCrawl-delay: 15\n"),
        }
    )
    store, net = make_store(tmp_path, net, keep_pdfs=True)
    a, b = paper(), paper(arxiv_id="2001.00002")
    t0 = net.now
    assert await asyncio.gather(store.text(a), store.text(b)) == [LONG, LONG]
    times = sorted(t for u, t in net.pdf_requests() if "arxiv.org/pdf" in u)
    assert len(times) == 2 and times[1] - times[0] >= 15
    assert net.now - t0 >= 15
    assert store.source(a) == "arxiv"
    assert (tmp_path / "pdfs" / f"{sha(a.key)}.pdf").is_file()


async def test_fetch_arxiv_disabled(tmp_path):
    net = Net({MIRROR + M1: (200, PDF)}, {"arxiv/arxiv/pdf/2001/2001.00001": [M1]})
    store, net = make_store(tmp_path, net, fetch_arxiv=False)
    assert await store.text(paper()) is None
    assert net.requests == []


# ---- open access ---------------------------------------------------------------


async def test_open_access_spacing_per_host(tmp_path):
    net = Net(
        {
            "https://host.example/a.pdf": (200, PDF),
            "https://host.example/b.pdf": (200, PDF),
            "https://other.example/c.pdf": (200, PDF),
        }
    )
    urls = iter(
        [
            "https://host.example/a.pdf",
            "https://host.example/b.pdf",
            "https://other.example/c.pdf",
        ]
    )

    class OA:
        async def pdf_url(self, paper):
            return next(urls)

    store, net = make_store(tmp_path, net, openalex=OA())
    ps = [Paper(title=f"t{i}", openalex_id=f"W{i}") for i in range(3)]
    for p in ps[:2]:
        assert await store.text(p) == LONG
    assert await store.text(ps[2]) == LONG
    got = {u: t for u, t in net.pdf_requests()}
    assert got["https://host.example/b.pdf"] - got["https://host.example/a.pdf"] >= 3
    # another host is not held back by host.example
    robots = {u: t for u, t in net.requests if u.endswith("robots.txt")}
    assert (
        robots["https://other.example/robots.txt"] == got["https://host.example/b.pdf"]
    )
    assert (
        got["https://other.example/c.pdf"] - robots["https://other.example/robots.txt"]
        >= 3
    )
    assert store.source(ps[0]) == "open_access"


async def test_open_access_needs_openalex_id_and_flag(tmp_path):
    oa = FakeOpenAlex("https://h.example/a.pdf")
    store, net = make_store(tmp_path, openalex=oa)
    assert await store.text(Paper(title="no id", doi="10.1/x")) is None
    store2, _ = make_store(tmp_path / "2", openalex=oa, fetch_open_access=False)
    assert await store2.text(Paper(title="t", openalex_id="W1")) is None
    assert oa.calls == 0 and net.requests == []


async def test_source_label_open_access_and_arxiv(tmp_path):
    net = Net({"https://h.example/a.pdf": (200, PDF)})
    store, net = make_store(
        tmp_path, net, openalex=FakeOpenAlex("https://h.example/a.pdf")
    )
    seen = {}
    orig = store._remember

    def spy(key, label):
        seen[key] = label
        orig(key, label)

    store._remember = spy
    p = Paper(title="t", openalex_id="W1")
    await store.text(p)
    assert seen[p.key] == "open_access"


# ---- refusals -----------------------------------------------------------------


async def test_non_pdf_response_refused(tmp_path):
    net = Net({"https://h.example/a.pdf": (200, b"<html>login</html>" + b" " * 100)})
    store, net = make_store(
        tmp_path, net, openalex=FakeOpenAlex("https://h.example/a.pdf")
    )
    assert await store.text(Paper(title="t", openalex_id="W1")) is None
    assert (
        not list((tmp_path / "pdfs").glob("*"))
        if (tmp_path / "pdfs").exists()
        else True
    )


async def test_robots_disallow_not_fetched(tmp_path):
    net = Net(
        {
            "https://h.example/robots.txt": (
                200,
                b"User-agent: *\nDisallow: /files/\n",
            ),
            "https://h.example/files/a.pdf": (200, PDF),
        }
    )
    store, net = make_store(
        tmp_path, net, openalex=FakeOpenAlex("https://h.example/files/a.pdf")
    )
    assert await store.text(Paper(title="t", openalex_id="W1")) is None
    assert [u for u, _ in net.requests] == ["https://h.example/robots.txt"]


async def test_robots_cached_per_host(tmp_path):
    net = Net(
        {
            "https://h.example/robots.txt": (200, b"User-agent: *\nDisallow:\n"),
            "https://h.example/a.pdf": (200, PDF),
            "https://h.example/b.pdf": (200, PDF),
        }
    )
    urls = iter(["https://h.example/a.pdf", "https://h.example/b.pdf"])

    class OA:
        async def pdf_url(self, paper):
            return next(urls)

    store, net = make_store(tmp_path, net, openalex=OA())
    await store.text(Paper(title="a", openalex_id="W1"))
    await store.text(Paper(title="b", openalex_id="W2"))
    assert sum(u.endswith("robots.txt") for u, _ in net.requests) == 1


async def test_oversize_refused(tmp_path):
    net = Net({"https://h.example/a.pdf": (200, PDF + b"0" * 100)})
    store, net = make_store(
        tmp_path, net, openalex=FakeOpenAlex("https://h.example/a.pdf")
    )
    store.max_pdf_bytes = 50
    assert await store.text(Paper(title="t", openalex_id="W1")) is None


# ---- keeping PDFs and the cap --------------------------------------------------


async def test_kept_pdf_is_not_a_local_pdf(tmp_path):
    net = Net({MIRROR + M1: (200, PDF)}, {"arxiv/arxiv/pdf/2001/2001.00001": [M1]})
    store, net = make_store(tmp_path, net, keep_pdfs=True)
    p = paper()
    await store.text(p)
    kept = tmp_path / "pdfs" / f"{sha(p.key)}.pdf"
    assert kept.read_bytes() == PDF
    n = len(net.requests)
    assert await store.text(p) == LONG  # from the text cache, no request
    assert len(net.requests) == n
    # with the text cache gone the kept file is NOT read as a local PDF: only
    # papers.pdf_path makes a PDF local
    (tmp_path / "ft" / f"{sha(p.key)}.txt.gz").unlink()
    assert await store.text(p) == LONG
    assert store.source(p) == "arxiv"
    assert len(net.requests) == n + 1


async def test_disk_cap_stops_downloads(tmp_path, caplog):
    net = Net(
        {MIRROR + M1: (200, PDF)},
        {"arxiv/arxiv/pdf/2001/2001.00001": [M1]},
    )
    (tmp_path / "pdfs").mkdir()
    (tmp_path / "pdfs" / "old.pdf").write_bytes(b"0" * 2000)
    store, net = make_store(tmp_path, net, max_disk_gb=1000 / 1e9)
    with caplog.at_level("WARNING"):
        assert await store.text(paper()) is None
        assert await store.text(paper(arxiv_id="2001.00001v1", title="again")) is None
    assert net.pdf_requests() == []
    assert sum("disk" in r.message for r in caplog.records) == 1


async def test_download_that_would_exceed_cap_is_not_kept(tmp_path):
    net = Net({MIRROR + M1: (200, PDF)}, {"arxiv/arxiv/pdf/2001/2001.00001": [M1]})
    store, net = make_store(tmp_path, net, max_disk_gb=100 / 1e9)
    assert await store.text(paper()) is None
    assert not list((tmp_path / "pdfs").glob("*.pdf"))


async def test_concurrent_same_paper_downloads_once(tmp_path):
    net = Net({MIRROR + M1: (200, PDF)}, {"arxiv/arxiv/pdf/2001/2001.00001": [M1]})
    store, net = make_store(tmp_path, net)
    r = await asyncio.gather(*(store.text(paper()) for _ in range(4)))
    assert r == [LONG] * 4
    assert len(net.pdf_requests()) == 1
    assert len(store.convert_calls) == 1


# ---- pdftotext ----------------------------------------------------------------


def _tiny_pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents 4 0 R"
            b" /Resources << /Font << /F1 5 0 R >> >> >>"
        ),
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for o in offs:
        out += b"%010d 00000 n \n" % o
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objs) + 1,
        xref,
    )
    return out


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext missing")
async def test_real_pdftotext_round_trip(tmp_path):
    pdf = tmp_path / "t.pdf"
    pdf.write_bytes(_tiny_pdf("Hello fulltext world"))
    assert "Hello fulltext world" in await ft.pdf_to_text(pdf)


async def test_pdftotext_nonzero_exit_and_missing(tmp_path, monkeypatch):
    pdf = tmp_path / "t.pdf"
    pdf.write_bytes(b"junk")
    monkeypatch.setattr(ft, "PDFTOTEXT", "false")
    assert await ft.pdf_to_text(pdf) is None
    monkeypatch.setattr(ft, "PDFTOTEXT", str(tmp_path / "does-not-exist"))
    assert await ft.pdf_to_text(pdf) is None


async def test_pdftotext_timeout_kills_process(tmp_path, monkeypatch):
    script = tmp_path / "slow"
    pidfile = tmp_path / "pid"
    script.write_text(f"#!/bin/sh\necho $$ > {pidfile}\nexec sleep 30\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(ft, "PDFTOTEXT", str(script))
    monkeypatch.setattr(ft, "CONVERT_TIMEOUT", 0.5)
    pdf = tmp_path / "t.pdf"
    pdf.write_bytes(b"junk")
    assert await ft.pdf_to_text(pdf) is None
    pid = int(pidfile.read_text())
    await asyncio.sleep(0.1)
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


async def test_pdftotext_output_cut(tmp_path, monkeypatch):
    script = tmp_path / "big"
    script.write_text("#!/bin/sh\nyes aaaaaaaaaa | head -c 600000\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(ft, "PDFTOTEXT", str(script))
    out = await ft.pdf_to_text(tmp_path / "x.pdf")
    assert out is not None and len(out) == 400_000


async def test_convert_failure_gives_none_not_exception(tmp_path):
    async def boom(path):
        raise OSError("no")

    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(PDF)
    idx = _index_with_pdf(tmp_path, str(pdf))
    store, _ = make_store(tmp_path, index=idx, convert=boom)
    assert await store.text(paper(index_id=1)) is None
    idx.close()


# ---- passages and quotes -------------------------------------------------------

FILLER = "Lorem ipsum dolor sit amet, consectetur adipiscing elit. " * 30


def test_passages_pick_window_with_number():
    text = (
        FILLER
        + "\n\nThe cache reduces tail latency by 37.5 percent in our tests.\n\n"
        + FILLER
        + "\n\nThe cache design is described here at length. "
        + FILLER
    )
    got = passages(text, "cache tail latency", k=1, numbers=["37.5"])
    assert len(got) == 1 and "37.5" in got[0] and len(got[0]) <= 900


def test_passages_document_order_and_window_size():
    text = ("alpha beta gamma delta. " * 100) + ("zeta theta. " * 200)
    got = passages(text, "alpha gamma delta zeta theta", k=3)
    assert 1 <= len(got) <= 3
    assert all(len(g) <= 900 for g in got)
    assert [text.find(g[:40]) for g in got] == sorted(text.find(g[:40]) for g in got)


def test_passages_leave_out_references():
    body = "We study storage engines and compaction in depth. " * 40
    refs = (
        "\n\nReferences\n[1] Smith. Unique zebra compaction marker paper. 2019.\n" * 5
    )
    got = passages(body + refs, "zebra compaction marker", k=3)
    assert all("zebra" not in g for g in got)
    got2 = passages(body + "\nBibliography\nzebra marker", "zebra marker", k=3)
    assert all("zebra" not in g for g in got2)


def test_passages_odd_input_never_raises():
    assert passages("", "q") == []
    assert passages("   \n ", "q") == []
    assert passages("text", "") == []
    assert passages("short text about caches", "caches", k=3) == [
        "short text about caches"
    ]
    assert passages("x" * 5000, "the of and", k=2) == []
    assert passages("abc", "abc", k=0) == []


def test_quote_in():
    text = "Our system  reaches\n93.4 percent   throughput on the benchmark."
    assert quote_in(text, "reaches 93.4 percent throughput")
    assert not quote_in(text, "Reaches 93.4 percent throughput")  # case-sensitive
    assert not quote_in(text, "93.4 percent")  # under 20 characters
    assert not quote_in(text, "reaches 99.9 percent throughput")
    assert quote_in(text, "  reaches 93.4 percent throughput  ")
    assert not quote_in("", "x" * 30)


async def test_gzip_cache_content(tmp_path):
    net = Net({MIRROR + M1: (200, PDF)}, {"arxiv/arxiv/pdf/2001/2001.00001": [M1]})
    store, _ = make_store(tmp_path, net)
    p = paper()
    await store.text(p)
    f = tmp_path / "ft" / f"{sha(p.key)}.txt.gz"
    assert gzip.decompress(f.read_bytes()).decode() == LONG


# ---- the shared HTTP client and OpenAlex ---------------------------------------


@respx.mock
async def test_http_get_bytes_cap_and_status(tmp_path):
    from citescout.cache import Cache
    from citescout.http import HttpClient

    respx.get("https://h.example/a.pdf").mock(
        return_value=httpx.Response(200, content=PDF)
    )
    respx.get("https://h.example/gone.pdf").mock(return_value=httpx.Response(404))
    c = HttpClient(Cache(tmp_path / "c.db"), None)
    assert tuple(await c.get_bytes("https://h.example/a.pdf", 10_000))[:2] == (200, PDF)
    assert tuple(await c.get_bytes("https://h.example/a.pdf", 50))[:2] == (200, b"")
    assert (await c.get_bytes("https://h.example/gone.pdf", 50))[0] == 404
    await c.aclose()


async def test_openalex_pdf_url_prefers_best_location():
    from citescout.sources.openalex import OpenAlexSource

    class Http:
        contact_email = None

        def __init__(self, work):
            self.work = work

        async def get_json(self, url, params=None, **kw):
            return self.work

    p = Paper(title="t", openalex_id="W1")

    async def url(work):
        return await OpenAlexSource(Http(work)).pdf_url(p)

    best = {"best_oa_location": {"pdf_url": "https://a/x.pdf"}}
    assert await url({**best, "open_access": {"oa_url": "https://b/y.pdf"}}) == (
        "https://a/x.pdf"
    )
    assert (
        await url({"open_access": {"oa_url": "https://b/y.pdf"}}) == "https://b/y.pdf"
    )
    assert await url({"open_access": {"oa_url": "https://b/landing"}}) is None
    assert await url({"best_oa_location": None}) is None


# ---- fix round 1 ----------------------------------------------------------------


@respx.mock
async def test_http_get_bytes_does_not_follow_redirects(tmp_path):
    from citescout.cache import Cache
    from citescout.http import HttpClient

    respx.get("https://h.example/a").mock(
        return_value=httpx.Response(302, headers={"Location": "http://127.0.0.1/x"})
    )
    c = HttpClient(Cache(tmp_path / "c.db"), None)
    r = await c.get_bytes("https://h.example/a", 1000)
    assert (r.status, r.location) == (302, "http://127.0.0.1/x")
    await c.aclose()


@respx.mock
async def test_http_get_bytes_failures_feed_circuit_breaker(tmp_path):
    from citescout.cache import Cache
    from citescout.http import CIRCUIT_THRESHOLD, HttpClient
    from citescout.sources.base import SourceError

    respx.get("https://h.example/a.pdf").mock(side_effect=httpx.ConnectError("x"))
    c = HttpClient(Cache(tmp_path / "c.db"), None)
    for _ in range(CIRCUIT_THRESHOLD):
        with pytest.raises(SourceError):
            await c.get_bytes("https://h.example/a.pdf", 1000)
    with pytest.raises(SourceError, match="circuit open"):
        await c.get_bytes("https://h.example/a.pdf", 1000)
    await c.aclose()


def oa_store(tmp_path, responses, first="https://h.example/a.pdf"):
    net = Net(responses)
    store, net = make_store(tmp_path, net, openalex=FakeOpenAlex(first))
    return store, net


async def test_redirect_to_other_host_is_validated_and_spaced(tmp_path):
    store, net = oa_store(
        tmp_path,
        {
            "https://h.example/a.pdf": (302, b"", "https://cdn.example/f/a.pdf"),
            "https://cdn.example/robots.txt": (200, b"User-agent: *\nDisallow:\n"),
            "https://cdn.example/f/a.pdf": (200, PDF),
        },
    )
    assert await store.text(Paper(title="t", openalex_id="W1")) == LONG
    urls = [u for u, _ in net.requests]
    assert urls == [
        "https://h.example/robots.txt",
        "https://h.example/a.pdf",
        "https://cdn.example/robots.txt",
        "https://cdn.example/f/a.pdf",
    ]
    t = dict(net.requests)
    assert t["https://cdn.example/f/a.pdf"] - t["https://cdn.example/robots.txt"] >= 3


async def test_relative_redirect_and_robots_on_target(tmp_path):
    store, net = oa_store(
        tmp_path,
        {
            "https://h.example/a.pdf": (301, b"", "/files/a.pdf"),
            "https://h.example/robots.txt": (
                200,
                b"User-agent: *\nDisallow: /files/\n",
            ),
        },
    )
    assert await store.text(Paper(title="t", openalex_id="W1")) is None
    assert "https://h.example/files/a.pdf" not in [u for u, _ in net.requests]


@pytest.mark.parametrize(
    "target",
    [
        "http://127.0.0.1/a.pdf",
        "file:///etc/passwd",
        "http://localhost/a.pdf",
        "http://10.1.2.3/a.pdf",
        "http://[::1]/a.pdf",
        "http://169.254.169.254/latest",
        "ftp://h.example/a.pdf",
    ],
)
async def test_redirect_to_unsafe_target_refused(tmp_path, target):
    store, net = oa_store(tmp_path, {"https://h.example/a.pdf": (302, b"", target)})
    p = Paper(title="t", openalex_id="W1")
    assert await store.text(p) is None
    assert target not in [u for u, _ in net.requests]
    marker = json.loads((tmp_path / "ft" / f"{sha(p.key)}.none.json").read_text())
    assert "redirect" in marker["reason"]


async def test_redirect_chain_of_four_refused(tmp_path):
    responses = {
        f"https://h{i}.example/a.pdf": (302, b"", f"https://h{i + 1}.example/a.pdf")
        for i in range(6)
    }
    responses["https://h5.example/a.pdf"] = (200, PDF)
    store, net = oa_store(tmp_path, responses, first="https://h0.example/a.pdf")
    assert await store.text(Paper(title="t", openalex_id="W1")) is None
    assert "https://h4.example/a.pdf" not in [u for u, _ in net.requests]


async def test_redirect_chain_of_three_allowed(tmp_path):
    responses = {
        f"https://h{i}.example/a.pdf": (302, b"", f"https://h{i + 1}.example/a.pdf")
        for i in range(3)
    }
    responses["https://h3.example/a.pdf"] = (200, PDF)
    store, _ = oa_store(tmp_path, responses, first="https://h0.example/a.pdf")
    assert await store.text(Paper(title="t", openalex_id="W1")) == LONG


async def test_first_url_private_address_refused(tmp_path):
    store, net = oa_store(tmp_path, {}, first="http://192.168.0.5/a.pdf")
    assert await store.text(Paper(title="t", openalex_id="W1")) is None
    assert net.requests == []


@pytest.mark.parametrize(
    "bad",
    ["../../etc/passwd", "2001.1", "2001.00001/../x", "2001.00001\n", "cs/03", ""],
)
async def test_invalid_arxiv_id_reaches_no_source(tmp_path, bad):
    net = Net()
    store, net = make_store(tmp_path, net)
    assert await store.text(paper(arxiv_id=bad)) is None
    assert net.requests == []
    assert await arxiv_mirror_url(bad, net.lister) is None


async def test_valid_ids_normalised():
    seen = []

    async def lister(prefix):
        seen.append(prefix)
        return []

    for i in ("2001.00001v3", "math.GT/0301001", "hep-th/9901001v2"):
        await arxiv_mirror_url(i, lister)
    assert seen == [
        "arxiv/arxiv/pdf/2001/2001.00001",
        "arxiv/math/pdf/0301/0301001",
        "arxiv/hep-th/pdf/9901/9901001",
    ]


async def test_unreadable_local_pdf_is_not_reconverted(tmp_path):
    n = []

    async def fail(path):
        n.append(path)

    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(PDF)
    idx = _index_with_pdf(tmp_path, str(pdf))
    store, _ = make_store(tmp_path, index=idx, convert=fail)
    p = paper(index_id=1, arxiv_id=None)
    assert await store.text(p) is None
    assert await store.text(p) is None
    assert len(n) == 1
    pdf.write_bytes(PDF + b"changed")  # a changed file is tried again
    assert await store.text(p) is None
    assert len(n) == 2
    idx.close()


async def test_new_local_pdf_beats_fresh_marker(tmp_path):
    store, _ = make_store(tmp_path)
    p = Paper(title="Our system throughput benchmark")
    assert await store.text(p) is None  # marker
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(PDF)
    idx = _index_with_pdf(tmp_path, str(pdf))
    store.index = idx
    assert await store.text(p.model_copy(update={"index_id": 1})) == LONG
    idx.close()


async def test_pdftotext_infinite_output_cut_and_killed(tmp_path, monkeypatch):
    script = tmp_path / "inf"
    pidfile = tmp_path / "pid"
    script.write_text(f"#!/bin/sh\necho $$ > {pidfile}\nexec yes aaaaaaaaaa\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(ft, "PDFTOTEXT", str(script))
    out = await ft.pdf_to_text(tmp_path / "x.pdf")
    assert out is not None and len(out) == 400_000
    await asyncio.sleep(0.1)
    with pytest.raises(ProcessLookupError):
        os.kill(int(pidfile.read_text()), 0)


async def test_pdftotext_gets_absolute_path_after_double_dash(tmp_path, monkeypatch):
    script = tmp_path / "rec"
    args = tmp_path / "args"
    script.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > {args}\necho ok\n')
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(ft, "PDFTOTEXT", str(script))
    monkeypatch.chdir(tmp_path)
    await ft.pdf_to_text(Path("-evil.pdf"))
    got = args.read_text().split()
    assert got[-3:] == ["--", str(tmp_path / "-evil.pdf"), "-"]


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext missing")
async def test_real_pdftotext_with_dash_name(tmp_path, monkeypatch):
    (tmp_path / "-t.pdf").write_bytes(_tiny_pdf("Dash named file"))
    monkeypatch.chdir(tmp_path)
    assert "Dash named file" in await ft.pdf_to_text(Path("-t.pdf"))


def test_index_pdf_path_outside_data_dir_refused(tmp_path):
    data = tmp_path / "data"
    (data / "index").mkdir(parents=True)
    (data / "pdfs").mkdir()
    (data / "pdfs" / "ok.pdf").write_bytes(PDF)
    (data / "pdfs" / "-dash.pdf").write_bytes(PDF)
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(PDF)

    def idx_for(value):
        db = connect(data / "index" / "i.sqlite")
        db.execute("DELETE FROM papers")
        db.execute(
            "INSERT INTO papers (id, dblp_key, title, norm_title, year, main_track,"
            " non_paper, pdf_path) VALUES (1,'k1','T','t',2020,1,1,?)",
            (value,),
        )
        db.commit()
        db.close()
        return LocalIndex(data / "index" / "i.sqlite", None)

    for value, expect in [
        (str(data / "pdfs" / "ok.pdf"), data / "pdfs" / "ok.pdf"),
        ("pdfs/-dash.pdf", data / "pdfs" / "-dash.pdf"),
        (str(outside), None),
        ("../../outside.pdf", None),
        ("pdfs/../../outside.pdf", None),
    ]:
        idx = idx_for(value)
        got = idx.pdf_path("p:1")
        assert (got.resolve() if got else None) == (
            expect.resolve() if expect else None
        )
        assert got is None or got.is_absolute()
        idx.close()


async def test_robots_forbidden_or_oversize_means_disallow(tmp_path):
    for status, body in [(403, b""), (401, b""), (200, b"#" * 600_000)]:
        store, net = oa_store(
            tmp_path / str(status),
            {
                "https://h.example/robots.txt": (status, body),
                "https://h.example/a.pdf": (200, PDF),
            },
        )
        assert await store.text(Paper(title="t", openalex_id="W1")) is None
        assert "https://h.example/a.pdf" not in [u for u, _ in net.requests]


# ---- task 4b: keep the link and the text, not the PDF ---------------------------

TITLE = "Fast Log Structured Storage for Flash Devices"
MATCHING = TITLE + "\n\nAbstract. " + LONG


async def test_fetched_pdf_deleted_text_and_src_record_kept(tmp_path):
    net = Net({MIRROR + M1: (200, PDF)}, {"arxiv/arxiv/pdf/2001/2001.00001": [M1]})

    async def conv(path):
        return MATCHING

    store, net = make_store(tmp_path, net, convert=conv)
    p = paper(title=TITLE)
    assert await store.text(p) == MATCHING
    assert not [f for f in (tmp_path / "pdfs").rglob("*") if f.is_file()]
    h = sha(p.key)
    assert (tmp_path / "ft" / f"{h}.txt.gz").is_file()
    rec = json.loads((tmp_path / "ft" / f"{h}.src.json").read_text())
    assert rec["url"] == MIRROR + M1 and rec["source"] == "arxiv"
    assert rec["title_overlap"] == 1.0 and rec["verified_at"]
    assert store.link(p) == MIRROR + M1
    # a second call is served from the cache without any request
    n = len(net.requests)
    assert await store.text(p) == MATCHING and len(net.requests) == n


async def test_keep_pdfs_true_keeps_it(tmp_path):
    net = Net({MIRROR + M1: (200, PDF)}, {"arxiv/arxiv/pdf/2001/2001.00001": [M1]})
    store, _ = make_store(tmp_path, net, keep_pdfs=True)
    p = paper()
    await store.text(p)
    assert (tmp_path / "pdfs" / f"{sha(p.key)}.pdf").is_file()


async def test_local_pdf_is_never_deleted_and_has_no_url(tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(PDF)
    idx = _index_with_pdf(tmp_path, str(pdf))
    store, _ = make_store(tmp_path, index=idx)
    p = paper(index_id=1, arxiv_id=None)
    assert await store.text(p) == LONG
    assert pdf.is_file()
    assert store.link(p) is None
    idx.close()


async def test_title_mismatch_gives_no_text_and_a_marker(tmp_path):
    net = Net({MIRROR + M1: (200, PDF)}, {"arxiv/arxiv/pdf/2001/2001.00001": [M1]})
    store, net = make_store(tmp_path, net, keep_pdfs=True)
    p = paper(title="Quantum Error Correction With Surface Codes")
    assert await store.text(p) is None
    h = sha(p.key)
    assert not (tmp_path / "ft" / f"{h}.txt.gz").exists()
    marker = json.loads((tmp_path / "ft" / f"{h}.none.json").read_text())
    assert marker["reason"] == "pdf does not match the paper's title"
    assert not [f for f in (tmp_path / "pdfs").rglob("*") if f.is_file()]
    assert store.link(p) is None


async def test_local_pdf_title_mismatch_not_used(tmp_path, caplog):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(PDF)
    idx = _index_with_pdf(tmp_path, str(pdf))
    store, _ = make_store(tmp_path, index=idx)
    p = paper(index_id=1, arxiv_id=None, title="Quantum Error Correction Surface")
    with caplog.at_level("WARNING"):
        assert await store.text(p) is None
    assert pdf.is_file()
    assert any("title" in r.message for r in caplog.records)
    idx.close()


def test_title_overlap_cases():
    text = "Fast Log-Structured Storage for Flash Devices. We present..."
    assert title_overlap(TITLE, text) == 1.0
    assert title_overlap("Fast Log Structured Storage", "nothing relevant here") == 0.0
    # accents and case are folded
    assert (
        title_overlap("Résumé of Naïve Café Systems", "RESUME naive CAFE systems")
        == 1.0
    )
    # fewer than three content words: all of them count
    assert title_overlap("Spanner", "unrelated text") == 1.0
    assert title_overlap("The Of", "unrelated text") == 1.0
    assert title_overlap("", "x") == 1.0
    # LaTeX in titles
    assert (
        title_overlap(
            r"\textbf{Fast} $O(n)$ \emph{B}-trees on {SSDs}", "Fast B-trees on SSDs"
        )
        == 1.0
    )
    # only the first 4,000 characters count
    assert title_overlap(TITLE, "x " * 2500 + TITLE) == 0.0
    # partial
    assert title_overlap("alpha beta gamma delta", "alpha beta gamma") == 0.75


async def test_bulk_mode_uses_only_the_mirror(tmp_path):
    net = Net({"https://arxiv.org/pdf/2001.00001": (200, PDF)})
    store, net = make_store(
        tmp_path, net, openalex=FakeOpenAlex("https://h.example/a.pdf")
    )
    p = Paper(title="A paper", arxiv_id="2001.00001", openalex_id="W1")
    assert await store.text(p, bulk=True) is None
    assert net.requests == []
    assert store.cached(p)  # a marker: skipped on the next run


# ---- task 4b fix round 1 --------------------------------------------------------


async def test_mirror_listing_failure_is_transient_no_marker_no_arxiv_org(tmp_path):
    net = Net({"https://arxiv.org/pdf/2001.00001": (200, PDF)})

    async def down(prefix):
        raise OSError("gcs outage")

    store, net = make_store(tmp_path, net)
    store._lister = down
    p = paper()
    assert await store.text(p, bulk=True) is None
    assert store.was_transient(p)
    assert not (tmp_path / "ft" / f"{sha(p.key)}.none.json").exists()
    assert not store.cached(p)
    assert await store.text(p) is None  # arxiv.org is not used instead
    assert net.requests == []
    # listed and not there: a marker, not transient
    net.listing = {}
    store._lister = net.lister
    q = paper(arxiv_id="2001.00002")
    assert await store.text(q, bulk=True) is None
    assert not store.was_transient(q) and store.cached(q)


async def test_download_goes_to_tmp_and_is_deleted(tmp_path):
    seen = []

    async def conv(path):
        seen.append(path)
        return LONG

    net = Net({MIRROR + M1: (200, PDF)}, {"arxiv/arxiv/pdf/2001/2001.00001": [M1]})
    store, _ = make_store(tmp_path, net, convert=conv)
    await store.text(paper())
    assert seen[0].parent == tmp_path / "pdfs" / "tmp" and seen[0].suffix == ".part"
    assert not [f for f in (tmp_path / "pdfs").rglob("*") if f.is_file()]


async def test_failed_conversion_still_deletes_the_download(tmp_path):
    async def boom(path):
        raise RuntimeError("x")

    net = Net({MIRROR + M1: (200, PDF)}, {"arxiv/arxiv/pdf/2001/2001.00001": [M1]})
    store, _ = make_store(tmp_path, net, convert=boom)
    assert await store.text(paper()) is None
    assert not [f for f in (tmp_path / "pdfs").rglob("*") if f.is_file()]


async def test_cancelled_conversion_deletes_the_download(tmp_path):
    started = asyncio.Event()

    async def hang(path):
        started.set()
        await asyncio.sleep(60)

    net = Net({MIRROR + M1: (200, PDF)}, {"arxiv/arxiv/pdf/2001/2001.00001": [M1]})
    store, _ = make_store(tmp_path, net, convert=hang)
    task = asyncio.create_task(store.text(paper()))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert not [f for f in (tmp_path / "pdfs").rglob("*") if f.is_file()]


def test_startup_sweeps_old_part_files(tmp_path):
    d = tmp_path / "pdfs"
    (d / "tmp").mkdir(parents=True)
    old, fresh, part, keep = (
        d / "tmp" / "old.x",
        d / "tmp" / "fresh.x",
        d / "stray.part",
        d / "real.pdf",
    )
    for f in (old, fresh, part, keep):
        f.write_bytes(b"x")
    two_hours = time.time() - 7200
    os.utime(old, (two_hours, two_hours))
    os.utime(part, (two_hours, two_hours))
    young = d / "young.part"
    young.write_bytes(b"x")
    make_store(tmp_path)
    assert not old.exists() and not part.exists()
    assert fresh.exists() and keep.exists() and young.exists()


def test_pdf_path_accepts_the_real_row_formats(tmp_path, monkeypatch, caplog):
    repo = tmp_path / "repo"
    (repo / "data" / "index").mkdir(parents=True)
    for rel in (
        "data/pdfs/usenix/conf_fast_00010ES25.pdf",
        "data/pdfs/arxiv/2506/2506.12200.pdf",
    ):
        f = repo / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(PDF)
    outside = tmp_path / "elsewhere.pdf"
    outside.write_bytes(PDF)
    db = connect(repo / "data" / "index" / "i.sqlite")
    rows = [
        (1, "data/pdfs/usenix/conf_fast_00010ES25.pdf"),
        (2, "data/pdfs/arxiv/2506/2506.12200.pdf"),
        (3, str(outside)),
    ]
    for i, v in rows:
        db.execute(
            "INSERT INTO papers (id, dblp_key, title, norm_title, year, main_track,"
            " non_paper, pdf_path) VALUES (?,?,?,?,2020,1,1,?)",
            (i, f"k{i}", "T", "t", v),
        )
    db.commit()
    db.close()
    elsewhere = tmp_path / "cwd"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)  # not the repository root
    idx = LocalIndex(repo / "data" / "index" / "i.sqlite", None)
    assert idx.pdf_path("p:1") == (repo / rows[0][1]).resolve()
    assert idx.pdf_path("p:2") == (repo / rows[1][1]).resolve()
    with caplog.at_level("WARNING"):
        assert idx.pdf_path("p:3") is None
        assert idx.pdf_path("p:3") is None
    assert sum("outside the data" in r.message for r in caplog.records) == 1
    idx.close()


async def test_pdftotext_cleanup_never_waits_forever(tmp_path, monkeypatch):
    # a killed child whose exit asyncio never sees must not hang the caller
    script = tmp_path / "inf"
    script.write_text("#!/bin/sh\nexec yes aaaaaaaaaa\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(ft, "PDFTOTEXT", str(script))
    monkeypatch.setattr(ft, "REAP_TIMEOUT", 0.2)
    real_wait = asyncio.subprocess.Process.wait

    async def never(self):
        await asyncio.Event().wait()

    monkeypatch.setattr(asyncio.subprocess.Process, "wait", never)
    out = await asyncio.wait_for(ft.pdf_to_text(tmp_path / "x.pdf"), 5)
    assert out is not None and len(out) == 400_000
    monkeypatch.setattr(asyncio.subprocess.Process, "wait", real_wait)


# ---- reading order, and the index's free sources ---------------------------------

LEFT = [f"Left column sentence number {i} goes on here." for i in range(12)]
RIGHT = [f"Right column line {i} continues the text." for i in range(12)]


def _layout_page() -> str:
    lines = ["                  A Title Across Both Columns", ""]
    lines += [f"{a:<60}      {b}" for a, b in zip(LEFT, RIGHT)]
    lines += [" " * 66 + "Right column alone at the end."]
    return "\n".join(lines)


def test_two_column_layout_text_is_put_back_in_reading_order():
    from citescout.fulltext import delayout

    out = delayout(_layout_page()).split("\n")
    body = [ln for ln in out if ln.strip()]
    assert body[0] == "A Title Across Both Columns"
    assert body[1:13] == LEFT  # the whole left column first
    assert body[13:25] == RIGHT  # then the right one
    assert body[25] == "Right column alone at the end."


def test_text_that_is_not_two_column_layout_is_left_alone():
    from citescout.fulltext import delayout

    plain = "One paragraph of text.\nIt goes on here.\n\nAnother paragraph."
    assert delayout(plain) == plain
    assert delayout("") == ""
    table = "Name    Size\nfoo     12\n" + "\n".join(
        f"Ordinary line {i}." for i in range(20)
    )
    assert delayout(table) == table  # a few aligned lines are not a layout


async def test_layout_text_in_the_cache_is_mended_once_when_read(tmp_path):
    store, _ = make_store(tmp_path)
    p = paper()
    cache, _, _ = store._paths(p.key)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(gzip.compress(_layout_page().encode()))
    got = await store.text(p)
    assert got.index(LEFT[-1]) < got.index(RIGHT[0])
    assert gzip.decompress(cache.read_bytes()).decode() == got  # written back
    assert store.convert_calls == []


class _FreeIndex:
    def __init__(self, url=None, twin=None):
        self.url, self.twin = url, twin

    def free_pdf(self, node):
        return self.url, self.twin

    def pdf_path(self, node):
        return None


async def test_a_conference_paper_is_read_from_its_arxiv_version(tmp_path):
    net = Net({"https://arxiv.org/pdf/2101.00002": (200, PDF)})
    store, net = make_store(tmp_path, net, index=_FreeIndex(twin="2101.00002"))
    p = Paper(title="A paper", index_id=7)  # no arXiv id of its own
    assert await store.text(p) == LONG
    assert [u for u, _ in net.pdf_requests()] == ["https://arxiv.org/pdf/2101.00002"]
    assert store.source(p) == "arxiv"


async def test_the_index_free_pdf_link_is_read_and_robots_still_apply(tmp_path):
    url = "https://www.usenix.org/system/files/fast25-x.pdf"
    net = Net({url: (200, PDF)})
    store, net = make_store(tmp_path, net, index=_FreeIndex(url=url))
    p = Paper(title="A paper", index_id=7)
    assert await store.text(p) == LONG
    assert store.source(p) == "index_link"
    assert "https://www.usenix.org/robots.txt" in [u for u, _ in net.requests]


def test_only_free_hosts_count_as_free_pdf_links(tmp_path):
    from citescout.index.db import connect
    from citescout.index.search import LocalIndex, free_pdf_host

    assert free_pdf_host("https://www.usenix.org/system/files/a.pdf")
    assert free_pdf_host("https://aclanthology.org/2025.acl-long.1.pdf")
    assert not free_pdf_host("https://dl.acm.org/doi/pdf/10.1145/1")
    assert not free_pdf_host("http://www.usenix.org/a.pdf")  # not https
    assert not free_pdf_host("https://evilusenix.org/a.pdf")
    db = connect(tmp_path / "p.sqlite")
    rows = [
        (
            1,
            "conf/fast/X25",
            "Same Title",
            "same title",
            None,
            "https://dl.acm.org/doi/pdf/1",
        ),
        (2, "arxiv:2101.00002", "Same Title", "same title", "2101.00002", None),
        (3, "conf/fast/Y25", "Other", "other", None, "https://www.usenix.org/y.pdf"),
    ]
    db.executemany(
        "INSERT INTO papers (id, dblp_key, type, title, norm_title, authors, arxiv_id, pdf_url) "
        "VALUES (?, ?, 'inproceedings', ?, ?, '[]', ?, ?)",
        rows,
    )
    db.commit()
    idx = LocalIndex(tmp_path / "p.sqlite", tmp_path / "no-vectors")
    assert idx.free_pdf("p:1") == (None, "2101.00002")  # ACM link not followed
    assert idx.free_pdf("p:3") == ("https://www.usenix.org/y.pdf", None)
    assert idx.free_pdf("x:W1") == (None, None)
