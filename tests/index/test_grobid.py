import json
from pathlib import Path

import pytest

from citescout.index.db import connect
from citescout.index.grobid import extract_grobid, parse_tei_abstract, parse_tei_refs

FIX = Path(__file__).parent.parent / "fixtures"
REFS = (FIX / "grobid_refs.tei.xml").read_bytes()
HEADER = b"""<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><profileDesc><abstract>
<div><p>We study   caching.</p><p>It works.</p></div></abstract></profileDesc></teiHeader></TEI>"""


def test_parse_tei_refs():
    refs = parse_tei_refs(REFS)
    assert len(refs) == 1  # the web reference without a title is skipped
    r = refs[0]
    assert r.title.startswith("Slicer")
    assert r.authors == ["Atul Adya", "Daniel Myers", "Jon Howell"]
    assert r.year == 2019
    assert r.venue == "Proc. of USENIX OSDI"
    assert r.doi == "10.1145/abc.123"


def test_parse_tei_abstract():
    assert parse_tei_abstract(HEADER) == "We study caching. It works."
    assert parse_tei_abstract(REFS) is None


@pytest.fixture
def db(tmp_path):
    return connect(tmp_path / "i.sqlite")


def _add(db, key, pdf, abstract=None):
    db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title, pdf_path, abstract) VALUES (?,?,?,?,?)",
        (key, key, key, pdf, abstract),
    )
    db.commit()


def test_extract_grobid_writes_refs_and_abstract(db, tmp_path):
    p1, p2 = tmp_path / "a.pdf", tmp_path / "b.pdf"
    p1.write_bytes(b"%PDF")
    p2.write_bytes(b"%PDF")
    _add(db, "a", str(p1))
    _add(db, "b", str(p2), abstract="has one")
    _add(db, "c", "error:404")
    calls = []

    def post(url, pdf, fields):
        calls.append((url.rsplit("/", 1)[-1], pdf.name, dict(fields)))
        return (200, REFS) if url.endswith("processReferences") else (200, HEADER)

    stats = extract_grobid(db, post, workers=2)
    assert stats.done == 2 and stats.refs == 2
    header_calls = [c for c in calls if c[0] == "processHeaderDocument"]
    assert [c[1] for c in header_calls] == ["a.pdf"]
    assert all(
        c[2]["consolidateCitations"] == "0"
        for c in calls
        if c[0] == "processReferences"
    )
    a = db.execute("SELECT * FROM papers WHERE dblp_key='a'").fetchone()
    assert (
        a["abstract"] == "We study caching. It works." and a["abstract_src"] == "grobid"
    )
    assert a["grobid_status"] == "ok" and a["refs_status"] == "grobid"
    b = db.execute("SELECT * FROM papers WHERE dblp_key='b'").fetchone()
    assert b["abstract"] == "has one" and b["abstract_src"] is None
    ref = db.execute("SELECT * FROM refs WHERE citing=?", (a["id"],)).fetchone()
    assert ref["src"] == "grobid" and ref["cited_doi"] == "10.1145/abc.123"
    assert json.loads(ref["cited_text"])["year"] == 2019
    assert (
        db.execute("SELECT grobid_status FROM papers WHERE dblp_key='c'").fetchone()[0]
        is None
    )
    # resumable
    assert extract_grobid(db, post).done == 0


def test_extract_grobid_http_error(db, tmp_path):
    p = tmp_path / "a.pdf"
    p.write_bytes(b"%PDF")
    _add(db, "a", str(p))
    extract_grobid(db, lambda u, f, d: (500, b""))
    assert db.execute("SELECT grobid_status FROM papers").fetchone()[0] == "http500"
