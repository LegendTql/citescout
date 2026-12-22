import asyncio
import sqlite3

import pytest
from fakes import FakeEmbedder

from citescout.index.db import connect, title_key
from citescout.index.fts import build_fts
from citescout.index.graph import compute_scores
from citescout.index.search import LocalIndex
from citescout.index.vectors import embed_papers

TOPICS = [
    "page replacement caching",
    "virtual memory paging",
    "file system journaling",
    "distributed consensus raft",
    "garbage collection latency",
    "scheduler fairness cpu",
    "flash storage wear",
    "network packet processing",
    "kernel bypass io",
    "transaction isolation database",
    "memory allocator fragmentation",
    "tail latency rpc",
]


@pytest.fixture
def tiny_index(tmp_path):
    """12 papers (p:1..p:12); p1..p4 cite external W9 (x:W9); p1,p2 cite p5; p5 cites p6."""
    db = connect(tmp_path / "t.sqlite")
    for i, t in enumerate(TOPICS, start=1):
        db.execute(
            "INSERT INTO papers (id, dblp_key, title, norm_title, abstract, year,"
            " ccf_tier, area, main_track, non_paper) VALUES (?,?,?,?,?,2020,'A','arch',1,0)",
            (
                i,
                f"k{i}",
                t,
                title_key(t),
                f"We study {t} in systems.",
            ),
        )
    db.execute(
        "INSERT INTO external_works (openalex_id, title, year, venue, doi, cited_by, abstract)"
        " VALUES ('W9','Belady OPT',1966,'IBM Sys J','10.1/b',500,'optimal replacement policy for paging')"
    )

    def cite(citing, paper=None, oa=None):
        db.execute(
            "INSERT INTO refs (citing, cited_openalex, cited_paper, src)"
            " VALUES (?,?,?,'openalex')",
            (citing, oa, paper),
        )

    for p in (1, 2, 3, 4):
        cite(p, oa="W9")
    cite(1, paper=5)
    cite(2, paper=5)
    cite(5, paper=6)
    db.execute("UPDATE papers SET year = 2022 WHERE id = 5")
    db.commit()
    compute_scores(db)
    build_fts(db)
    vdir = tmp_path / "vec"
    asyncio.run(embed_papers(db, FakeEmbedder(), vdir))
    db.close()
    idx = LocalIndex(tmp_path / "t.sqlite", vdir)
    yield idx
    idx.close()


@pytest.fixture
def small_db(tmp_path):
    """Paper 1 (SOSP 2023) cites itself, papers 2 and 3, external W100 and one unresolved DOI."""
    from citescout.index.db import ensure_schema

    db = sqlite3.connect(tmp_path / "small.sqlite")
    db.row_factory = sqlite3.Row
    ensure_schema(db)
    papers = [
        (1, "Paper One", "SOSP", 2023, "2023-10-23", "10.1/one", "We study caching.", "2310.00001"),
        (2, "The LRU-K Page Replacement Algorithm for Database Disk Buffering", "SIGMOD", 1993, None, None, None, None),
        (3, "SIEVE is Simpler than LRU: an Efficient Turn-Key Eviction Algorithm for Web Caches", "NSDI", 2024, "2024-04-16", None, None, None),
        (4, "ARC: A Self-Tuning, Low Overhead Replacement Cache", "FAST", 2003, None, "10.5555/1090694.1090708", None, None),
    ]  # fmt: skip
    for pid, title, venue, year, pub, doi, abstract, arxiv in papers:
        db.execute(
            "INSERT INTO papers (id, dblp_key, title, norm_title, year, pub_date, venue_abbr,"
            " doi, abstract, arxiv_id, main_track, non_paper) VALUES (?,?,?,?,?,?,?,?,?,?,1,0)",
            (
                pid,
                f"k{pid}",
                title,
                title_key(title),
                year,
                pub,
                venue,
                doi,
                abstract,
                arxiv,
            ),
        )
    db.execute(
        "INSERT INTO external_works (openalex_id, title, year, venue, doi, cited_by)"
        " VALUES ('W100','A study of replacement algorithms for a virtual-storage computer',"
        "1966,'IBM Systems Journal','10.1147/sj.52.0078',1000)"
    )
    for paper, oa, doi in [(1, None, None), (2, None, None), (3, None, None),
                           (None, "W100", None), (None, None, "10.9/unresolved")]:  # fmt: skip
        db.execute(
            "INSERT INTO refs (citing, cited_openalex, cited_doi, cited_paper, src)"
            " VALUES (1,?,?,?,'openalex')",
            (oa, doi, paper),
        )
    db.commit()
    yield db
    db.close()


@pytest.fixture
def latex_files():
    """The tiny LaTeX project under tests/fixtures/latex as {relative path: text}."""
    from pathlib import Path

    root = Path(__file__).parent / "fixtures" / "latex"
    return {
        p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


@pytest.fixture
def json_agent(monkeypatch):
    """Run the real slot agent on the JSON protocol (these tests script JSON replies
    on a `FakeLLM`, which also offers `complete_tools` but has no tool turns)."""
    from citescout.pipeline import escalate as esc

    real = esc.run_slot_agent

    async def run(slot, sentence, tools, llm, ctxindex, cfg, **kw):
        cfg = cfg.model_copy(update={"agent_protocol": "json"})
        return await real(slot, sentence, tools, llm, ctxindex, cfg, **kw)

    monkeypatch.setattr(esc, "run_slot_agent", run)


@pytest.fixture(autouse=True)
def _no_user_config_dir(tmp_path_factory, monkeypatch):
    """Tests never read the real ~/.config/citescout (its config and token)."""
    import citescout.config as cfg

    d = tmp_path_factory.mktemp("user_config")
    monkeypatch.setattr(cfg, "config_dir", lambda: d)


@pytest.fixture(autouse=True)
def _no_user_data_dir(tmp_path_factory, monkeypatch):
    """Tests never write the real ~/.local/share/citescout (paper sessions, logs)."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path_factory.mktemp("user_data")))


_PROXY_VARS = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
)


def _is_local(host: object) -> bool:
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if not isinstance(host, str):
        return True  # a Unix socket path or a file descriptor: not the network
    h = host.strip("[]").lower()
    if h in ("localhost", "") or h.endswith(".localhost"):
        return True
    try:
        import ipaddress

        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


@pytest.fixture(autouse=True)
def _offline(request, monkeypatch):
    """Tests are offline by construction: reaching anything but this machine fails
    the test, even when the code under test swallowed the error (most of CiteScout
    turns a failed source into "go on without it", so a live call would otherwise
    pass unnoticed, slowly, and possibly for money). Tests marked `live` are exempt.
    Proxy settings are removed too: a proxy on this machine would be a way out."""
    if request.node.get_closest_marker("live") is not None:
        yield []
        return
    import socket

    for var in _PROXY_VARS:
        monkeypatch.delenv(var, raising=False)
    tried: list[str] = []
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_getaddrinfo = socket.getaddrinfo

    def refuse(what: object) -> OSError:
        tried.append(repr(what))
        return OSError(f"a test tried to reach the network: {what!r}")

    def connect(self, address, *args, **kwargs):
        if self.family != socket.AF_UNIX and not _is_local(
            address[0] if isinstance(address, tuple) else address
        ):
            raise refuse(address)
        return real_connect(self, address, *args, **kwargs)

    def connect_ex(self, address, *args, **kwargs):
        if self.family != socket.AF_UNIX and not _is_local(
            address[0] if isinstance(address, tuple) else address
        ):
            raise refuse(address)
        return real_connect_ex(self, address, *args, **kwargs)

    def getaddrinfo(host, *args, **kwargs):
        if host is not None and not _is_local(host):
            raise refuse(host)
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    yield tried  # (a test of the guard itself empties it)
    if tried:
        pytest.fail(
            "this test tried to reach the network (blocked): " + ", ".join(tried[:5]),
            pytrace=False,
        )
