import json
import sqlite3
from datetime import date

import pytest

from citescout.index.db import connect, ensure_schema, row_to_paper, title_key


def _tables(db):
    return {
        r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }


def test_ensure_schema_idempotent(tmp_path):
    p = tmp_path / "i.sqlite"
    connect(p).close()
    db = connect(p)
    assert {"papers", "refs", "external_works", "node_scores", "meta"} <= _tables(db)
    assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    ensure_schema(db)


def test_ensure_schema_adds_missing_columns(tmp_path):
    p = tmp_path / "i.sqlite"
    raw = sqlite3.connect(p)
    raw.execute(
        "CREATE TABLE papers (id INTEGER PRIMARY KEY, dblp_key TEXT UNIQUE NOT NULL,"
        " title TEXT NOT NULL, norm_title TEXT NOT NULL, refs_status TEXT)"
    )
    raw.execute("INSERT INTO papers (dblp_key, title, norm_title) VALUES ('k','T','t')")
    raw.commit()
    raw.close()
    db = connect(p)
    cols = {r[1] for r in db.execute("PRAGMA table_info(papers)")}
    assert {
        "usenix_status",
        "pdf_url",
        "pdf_path",
        "grobid_status",
        "s2_status",
    } <= cols
    assert {"abstract", "cited_by", "pub_date", "venue_abbr"} <= cols
    assert db.execute("SELECT dblp_key, title FROM papers").fetchall()[0][:] == (
        "k",
        "T",
    )


def test_title_key_unicode_and_entities():
    assert title_key("Müller: A &amp; B") == title_key("Muller: a & b") == "mullerab"
    assert title_key('{\\"u}ber caches') == "ubercaches"


@pytest.mark.parametrize(
    "latex",
    [
        r"Fran{\c{c}}ois {\v{S}}koda",
        r"Fran\c cois \v Skoda",
        r"Fran\c{c}ois \v{S}koda",
    ],
)
def test_title_key_letter_accents(latex):
    assert title_key(latex) == title_key("Fran\u00e7ois \u0160koda") == "francoisskoda"


def test_title_key_letter_accents_misc():
    assert title_key(r"{\H{o}}r and {\u{g}}o") == "orandgo"
    assert title_key(r"Stra{\ss}e {\o}l") == "strasseol"


def test_title_key_ligatures_match_literal_characters():
    assert title_key(r"{\aa}ngstr{\"o}m") == title_key("\u00c5ngstr\u00f6m")
    assert title_key(r"{\AA}ngstr{\"o}m") == title_key("\u00c5ngstr\u00f6m")
    assert title_key(r"Bj{\o}rn {\O}") == title_key("Bj\u00f8rn \u00d8")
    assert title_key(r"{\ae}on {\oe}uvre") == title_key("\u00e6on \u0153uvre")
    assert title_key(r"{\aa}") == "a"


def test_read_during_write(tmp_path):
    p = tmp_path / "i.sqlite"
    a, b = connect(p), connect(p)
    a.execute("BEGIN IMMEDIATE")
    a.execute("INSERT INTO papers (dblp_key, title, norm_title) VALUES ('k','T','t')")
    assert b.execute("SELECT count(*) FROM papers").fetchone()[0] == 0
    a.rollback()


def test_row_to_paper(tmp_path):
    db = connect(tmp_path / "i.sqlite")
    db.execute(
        "INSERT INTO papers (dblp_key, title, norm_title, authors, year, venue_abbr, kind,"
        " doi, openalex_id, s2_id, cited_by, pub_date, abstract, pages)"
        " VALUES ('conf/x/1','A Title','a title',?,2023,'SOSP','conference',"
        "'10.1/x','W1','s2x',7,'2023-10-23','abs','1-9')",
        (json.dumps(["Ann", "Bob"]),),
    )
    row = db.execute("SELECT * FROM papers").fetchone()
    p = row_to_paper(row)
    assert p.source == "index" and p.index_id == row["id"]
    assert (p.title, p.authors, p.year, p.venue, p.venue_kind) == (
        "A Title",
        ["Ann", "Bob"],
        2023,
        "SOSP",
        "conference",
    )
    assert (p.dblp_key, p.doi, p.openalex_id, p.s2_id) == (
        "conf/x/1",
        "10.1/x",
        "W1",
        "s2x",
    )
    assert p.citation_count == 7 and p.publication_date == date(2023, 10, 23)
    assert p.pages == "1-9"
    assert p.abstract == "abs"


def test_ensure_schema_adds_arxiv_id_to_old_db(tmp_path):
    db = sqlite3.connect(tmp_path / "old.sqlite")
    db.execute("CREATE TABLE papers (id INTEGER PRIMARY KEY, title TEXT)")
    ensure_schema(db)
    assert "arxiv_id" in {r[1] for r in db.execute("PRAGMA table_info(papers)")}


def test_row_to_paper_reads_arxiv_id(tiny_index, tmp_path):
    db = connect(tmp_path / "t.sqlite")  # tiny_index itself is read-only
    db.execute("UPDATE papers SET arxiv_id='2301.00001' WHERE id=1")
    db.commit()
    row = db.execute("SELECT * FROM papers WHERE id=1").fetchone()
    assert row_to_paper(row).arxiv_id == "2301.00001"
    db.close()
