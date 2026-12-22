import pytest
from typer.testing import CliRunner

from citescout.config import FullTextConfig
from citescout.fulltext import FullTextStore
from citescout.index.db import connect
from citescout.index.fulltext_warm import warm

MIRROR = "https://storage.googleapis.com/arxiv-dataset/"
PDF = b"%PDF-1.4\n" + b"x" * 100


def add(db, i, *, title, arxiv="auto", tier="A", area="arch", year=2024, non_paper=0):
    if arxiv == "auto":
        arxiv = f"2001.{i:05d}"
    db.execute(
        "INSERT INTO papers (id, dblp_key, title, norm_title, year, main_track, tier,"
        " non_paper, area, ccf_tier, arxiv_id) VALUES (?,?,?,?,?,1,'ccf',?,?,?,?)",
        (i, f"k{i}", title, title.lower(), year, non_paper, area, tier, arxiv),
    )


@pytest.fixture
def db(tmp_path):
    db = connect(tmp_path / "i.sqlite")
    add(db, 1, title="Fast Log Structured Storage Engines", year=2024)
    add(db, 2, title="Scalable Network Packet Processing Pipelines", year=2025)
    add(db, 3, title="Old Paper On Memory Allocators Design", year=2010)
    add(db, 4, title="Wrong Area Paper About Graphics Rendering", area="graphics")
    add(db, 5, title="Tier B Paper About Distributed Consensus", tier="B")
    add(db, 6, title="No Arxiv Copy Paper About Scheduling Policies", arxiv=None)
    add(db, 7, title="Non Paper Front Matter Proceedings Volume", non_paper=1)
    db.commit()
    return db


class Net:
    def __init__(self, db):
        self.requests = []
        self.titles = {}

    async def fetch(self, url):
        self.requests.append(url)
        if url.endswith(".pdf"):
            return 200, PDF
        return 404, b""

    async def lister(self, prefix):
        return [prefix + "v1.pdf"]


def store_for(tmp_path, net, titles):
    async def convert(path):
        # the "PDF" text starts with the title of the paper this file belongs to
        return (
            titles[path.name.split(".")[0]]
            + ". "
            + "We evaluate the system on many workloads. " * 20
        )

    cfg = FullTextConfig(dir=tmp_path / "ft", pdf_dir=tmp_path / "pdfs")
    s = FullTextStore(
        cfg, fetch=net.fetch, lister=net.lister, convert=convert, sleep=_nosleep
    )
    return s


async def _nosleep(s):
    return None


def titles_by_hash(db):
    import hashlib

    out = {}
    for r in db.execute(
        "SELECT arxiv_id, title FROM papers WHERE arxiv_id IS NOT NULL"
    ):
        out[hashlib.sha1(f"arxiv:{r[0]}".encode()).hexdigest()] = r[1]
    return out


async def test_warm_caches_texts_writes_pdf_url_and_resumes(tmp_path, db):
    net = Net(db)
    store = store_for(tmp_path, net, titles_by_hash(db))
    s = await warm(db, store, tiers=("A",), workers=2)
    assert s.processed == 3 and s.cached == 3  # papers 1, 2, 3
    urls = dict(db.execute("SELECT id, pdf_url FROM papers WHERE id IN (1,2,3)"))
    assert urls[2] == MIRROR + "arxiv/arxiv/pdf/2001/2001.00002v1.pdf"
    assert all(urls.values())
    # not selected: other area, other tier, no arXiv id, non paper
    assert (
        db.execute("SELECT count(*) FROM papers WHERE pdf_url IS NOT NULL").fetchone()[
            0
        ]
        == 3
    )
    # no PDF kept
    assert not list((tmp_path / "pdfs").glob("*.pdf"))
    first = len(net.requests)
    s2 = await warm(db, store, tiers=("A",), workers=2)
    assert s2.processed == 0 and len(net.requests) == first


async def test_warm_limit_newest_first_and_tiers(tmp_path, db):
    net = Net(db)
    store = store_for(tmp_path, net, titles_by_hash(db))
    s = await warm(db, store, tiers=("A",), limit=1)
    assert s.processed == 1
    got = db.execute("SELECT id FROM papers WHERE pdf_url IS NOT NULL").fetchall()
    assert [r[0] for r in got] == [2]  # year 2025 first
    s = await warm(db, store, tiers=("A", "B"))
    assert db.execute("SELECT pdf_url IS NOT NULL FROM papers WHERE id=5").fetchone()[0]


async def test_warm_mismatch_is_marked_and_skipped(tmp_path, db):
    net = Net(db)
    titles = titles_by_hash(db)
    for k in titles:
        titles[k] = "Completely Different Quantum Chromodynamics Lattice Study"
    store = store_for(tmp_path, net, titles)
    s = await warm(db, store, tiers=("A",))
    assert s.processed == 3 and s.cached == 0 and s.missed == 3
    assert (
        db.execute("SELECT count(*) FROM papers WHERE pdf_url IS NOT NULL").fetchone()[
            0
        ]
        == 0
    )
    n = len(net.requests)
    await warm(db, store, tiers=("A",))
    assert len(net.requests) == n  # none-marked papers are skipped


async def test_warm_commits_in_short_transactions(tmp_path, db):
    for i in range(10, 70):
        add(db, i, title=f"Generic Title Number {i} Systems Research", year=2020)
    db.commit()
    net = Net(db)
    store = store_for(tmp_path, net, titles_by_hash(db))
    other = connect(tmp_path / "i.sqlite")
    seen = []
    real = store.text

    async def spy(paper, **kw):
        r = await real(paper, **kw)
        seen.append(
            other.execute(
                "SELECT count(*) FROM papers WHERE pdf_url IS NOT NULL"
            ).fetchone()[0]
        )
        return r

    store.text = spy
    await warm(db, store, tiers=("A",), workers=1)
    assert max(seen) >= 50  # committed before the end, not one big transaction
    assert not db.in_transaction


def test_cli_fulltext_warm_registered():
    from citescout.index.cli import index_app

    r = CliRunner().invoke(index_app, ["fulltext-warm", "--help"])
    assert r.exit_code == 0 and "--workers" in r.output and "--tier" in r.output


async def test_warm_stops_after_20_consecutive_transient_failures(tmp_path, db):
    for i in range(10, 60):
        add(db, i, title=f"Generic Title Number {i} Systems Research", year=2020)
    db.commit()
    net = Net(db)

    async def down(prefix):
        raise OSError("outage")

    store = store_for(tmp_path, net, titles_by_hash(db))
    store._lister = down
    s = await warm(db, store, tiers=("A",), workers=1)
    assert s.processed == 20 and s.stopped and "mirror unreachable" in s.stopped
    assert "resume later" in s.stopped
    # nothing is marked: a later run retries every paper
    assert not list((tmp_path / "ft").glob("*.none.json"))
    store._lister = net.lister
    s2 = await warm(db, store, tiers=("A",), workers=1)
    assert s2.stopped is None and s2.cached > 0


async def test_warm_repairs_missing_pdf_url_from_source_records(tmp_path, db):
    net = Net(db)
    store = store_for(tmp_path, net, titles_by_hash(db))
    await warm(db, store, tiers=("A",))
    db.execute("UPDATE papers SET pdf_url = NULL")  # a crash lost the writes
    db.commit()
    n = len(net.requests)
    s = await warm(db, store, tiers=("A",))
    assert s.repaired == 3 and s.processed == 0 and len(net.requests) == n
    assert (
        db.execute("SELECT count(*) FROM papers WHERE pdf_url IS NOT NULL").fetchone()[
            0
        ]
        == 3
    )
