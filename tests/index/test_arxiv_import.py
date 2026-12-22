import gzip
import json

from citescout.index.arxiv_import import (
    first_version_date,
    fix_preprint_dates,
    import_arxiv,
)
from citescout.index.db import connect, title_key


def _rec(i, title, **kw):
    r = {
        "arxiv": i,
        "title": title,
        "abstract": f"Abstract of {title}.",
        "authors": ["Smith", "Lee"],
        "doi": None,
        "journal_ref": None,
        "created": "2020-07-10",
    }
    r.update(kw)
    return r


def _write(dirpath, recs, name="part_00000.jsonl.gz", tail=""):
    with gzip.open(dirpath / name, "wt", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
        f.write(tail)


def _db(tmp_path):
    return connect(tmp_path / "i.sqlite")


def _existing(db, key, title, **kw):
    cols = {"dblp_key": key, "title": title, "norm_title": title_key(title)}
    cols.update(kw)
    db.execute(
        f"INSERT INTO papers ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
        list(cols.values()),
    )
    db.commit()


def test_import_inserts_preprint_row_fields(tmp_path):
    db = _db(tmp_path)
    _write(tmp_path, [_rec("2007.05614", "Fast Paths: A Study of Things in Systems")])
    s = import_arxiv(db, tmp_path)
    assert (s.read, s.inserted) == (1, 1)
    r = db.execute(
        "SELECT * FROM papers WHERE dblp_key = 'arxiv:2007.05614'"
    ).fetchone()
    assert r["title"] == "Fast Paths: A Study of Things in Systems"
    assert r["norm_title"] == title_key(r["title"])
    assert r["norm_tail"] is not None
    assert r["type"] == r["kind"] == "preprint"
    assert r["venue_abbr"] == "arXiv"
    assert r["tier"] == "preprint"
    assert r["main_track"] == 0 and r["non_paper"] == 0
    assert r["ccf_tier"] is None and r["area"] is None
    assert json.loads(r["authors"]) == ["Smith", "Lee"]
    assert r["year"] == 2020 and r["pub_date"] == "2020-07-10"
    assert r["doi"] == "10.48550/arxiv.2007.05614"
    assert r["arxiv_id"] == "2007.05614"
    assert r["abstract"].startswith("Abstract of")
    assert r["abstract_src"] == "arxiv"


def test_import_uses_record_doi_lowercase(tmp_path):
    db = _db(tmp_path)
    _write(tmp_path, [_rec("1.1", "Some Title Here", doi="10.1145/ABC.1")])
    import_arxiv(db, tmp_path)
    assert db.execute("SELECT doi FROM papers").fetchone()[0] == "10.1145/abc.1"


def test_import_skips_and_tags_duplicates(tmp_path):
    db = _db(tmp_path)
    _existing(db, "k1", "Old One", arxiv_id="1.1", abstract="keep me", main_track=1)
    _existing(db, "k2", "Old Two", doi="10.1/two", main_track=1)
    _existing(db, "k3", "Old Three: A Study of Titles", main_track=1)
    _write(
        tmp_path,
        [
            _rec("1.1", "Different Title"),
            _rec("2.2", "Another", doi="10.1/TWO"),
            _rec("3.3", "Old three - a study of titles!"),
            _rec("4.4", "Fresh Paper"),
        ],
    )
    s = import_arxiv(db, tmp_path)
    assert (s.read, s.inserted) == (4, 1)
    assert (s.dup_arxiv, s.dup_doi, s.dup_title) == (1, 1, 1)
    q = lambda k: db.execute("SELECT * FROM papers WHERE dblp_key = ?", (k,)).fetchone()
    assert q("k1")["abstract"] == "keep me"
    assert q("k2")["arxiv_id"] == "2.2"
    assert q("k3")["arxiv_id"] == "3.3"
    assert q("arxiv:1.1") is None and q("arxiv:4.4") is not None


def test_import_dedupes_within_import(tmp_path):
    db = _db(tmp_path)
    _write(tmp_path, [_rec("1.1", "Same Title"), _rec("2.2", "same  title")])
    s = import_arxiv(db, tmp_path)
    assert (s.inserted, s.dup_title) == (1, 1)
    assert db.execute("SELECT arxiv_id FROM papers").fetchone()[0] == "1.1"


def test_import_parses_str_author_list_and_none_doi(tmp_path):
    db = _db(tmp_path)
    _write(
        tmp_path,
        [_rec("1.1", "Str Authors", authors="['Smith', \"O'Neil\"]", doi="None")],
    )
    import_arxiv(db, tmp_path)
    r = db.execute("SELECT authors, doi FROM papers").fetchone()
    assert json.loads(r["authors"]) == ["Smith", "O'Neil"]
    assert r["doi"] == "10.48550/arxiv.1.1"


def test_import_skips_bad_and_truncated(tmp_path):
    db = _db(tmp_path)
    _write(
        tmp_path,
        [_rec("1.1", ""), _rec("2.2", "No Abstract", abstract=""), _rec("3.3", "Good")],
        tail='{"arxiv": "4.4", "tit',
    )
    s = import_arxiv(db, tmp_path)
    assert (s.inserted, s.skipped_bad) == (1, 2)


def test_import_arxiv_idempotent(tmp_path):
    db = _db(tmp_path)
    _write(tmp_path, [_rec("1.1", "One Title"), _rec("2.2", "Two Title")])
    assert import_arxiv(db, tmp_path).inserted == 2
    s = import_arxiv(db, tmp_path)
    assert (s.inserted, s.dup_arxiv, s.dup_doi, s.dup_title) == (0, 0, 0, 0)
    assert db.execute("SELECT COUNT(*) FROM papers").fetchone()[0] == 2


def test_import_respects_limit_and_batches(tmp_path):
    db = _db(tmp_path)
    _write(tmp_path, [_rec(f"{i}.1", f"Title number {i}") for i in range(7)])
    s = import_arxiv(db, tmp_path, limit=5, batch=2)
    assert (s.read, s.inserted) == (5, 5)
    assert db.execute("SELECT COUNT(*) FROM papers").fetchone()[0] == 5


def test_non_preprint_owner_wins_over_earlier_preprint(tmp_path):
    db = _db(tmp_path)
    _existing(db, "arxiv:9.9", "Shared Title", tier="preprint", doi="10.1/shared")
    _existing(db, "k1", "Shared Title", main_track=1)
    _existing(db, "k2", "Other Title", doi="10.1/shared2", main_track=1)
    _existing(db, "arxiv:8.8", "Third", tier="preprint", doi="10.1/dd")
    _existing(db, "k3", "Fourth", doi="10.1/dd", main_track=1)
    _write(
        tmp_path,
        [
            _rec("1.1", "Shared Title"),
            _rec("3.3", "Brand New", doi="10.1/dd"),
        ],
    )
    s = import_arxiv(db, tmp_path)
    assert (s.inserted, s.dup_title, s.dup_doi) == (0, 1, 1)
    q = lambda k: db.execute("SELECT arxiv_id FROM papers WHERE dblp_key=?", (k,))
    assert q("k1").fetchone()[0] == "1.1"
    assert q("k3").fetchone()[0] == "3.3"


# --- W4: preprints reconciled with their published (CCF/workshop) twins ---------------


def _pre(db, aid, title, year=2020, doi=None):
    _existing(
        db,
        f"arxiv:{aid}",
        title,
        tier="preprint",
        main_track=0,
        non_paper=0,
        arxiv_id=aid,
        year=year,
        doi=doi or f"10.48550/arxiv.{aid}",
    )
    return db.execute(
        "SELECT id FROM papers WHERE dblp_key = ?", (f"arxiv:{aid}",)
    ).fetchone()[0]


def _owner(db, key, title, year=2021, **kw):
    kw.setdefault("main_track", 1)
    kw.setdefault("tier", "ccf")
    kw.setdefault("non_paper", 0)
    _existing(db, key, title, year=year, **kw)
    return db.execute("SELECT id FROM papers WHERE dblp_key = ?", (key,)).fetchone()[0]


def test_reconcile_preprints_by_arxiv_doi_and_title(tmp_path):
    from citescout.index.arxiv_import import reconcile_preprints

    db = _db(tmp_path)
    p1 = _pre(db, "1.1", "Preprint Title One")
    o1 = _owner(db, "conf/a/1", "Published Title One", arxiv_id="1.1")
    p2 = _pre(db, "2.2", "Preprint Two", doi="10.1/two")
    o2 = _owner(db, "conf/a/2", "Published Two", doi="10.1/two")
    p3 = _pre(db, "3.3", "Same Title Three", year=2019)
    o3 = _owner(db, "conf/a/3", "Same Title Three", year=2021, tier="workshop",
                main_track=0)  # fmt: skip
    p4 = _pre(db, "4.4", "Same Title Four", year=2015)
    _owner(db, "conf/a/4", "Same Title Four", year=2021)  # 6 years apart
    p5 = _pre(db, "5.5", "Same Title Five")
    _owner(db, "conf/a/5", "Same Title Five", main_track=0, tier=None)  # co-located
    p6 = _pre(db, "6.6", "Same Title Six")
    _owner(db, "conf/a/6", "Same Title Six", non_paper=1)
    for pid in (p1, p2, p3, p4):
        db.execute(
            "INSERT INTO refs (citing, cited_paper, src) VALUES (?, ?, 'openalex')",
            (o1 if pid != p1 else o2, pid),
        )
    db.commit()
    assert reconcile_preprints(db) == 3
    ids = {r[0] for r in db.execute("SELECT id FROM papers")}
    assert not {p1, p2, p3} & ids and {p4, p5, p6} <= ids
    arx = dict(db.execute("SELECT id, arxiv_id FROM papers"))
    assert (arx[o1], arx[o2], arx[o3]) == ("1.1", "2.2", "3.3")
    cited = sorted(r[0] for r in db.execute("SELECT cited_paper FROM refs"))
    assert cited == sorted([o1, o2, o3, p4])
    assert reconcile_preprints(db) == 0


def test_build_after_import_merges_new_ccf_twin(tmp_path):
    from pathlib import Path

    from citescout.index.build import build_from_dblp

    data = Path(__file__).parent.parent.parent / "src" / "citescout" / "data"
    fix = Path(__file__).parent.parent / "fixtures" / "dblp_pacm"
    csvs = [data / n for n in ("ccf.csv", "ccf_extra.csv", "pacm.csv", "workshops.csv")]
    db = _db(tmp_path)
    _write(
        tmp_path,
        [
            _rec("2311.00001", "A Mod Paper", created="2023-11-01"),
            _rec("1901.00002", "Hot OS Paper", created="2019-01-05"),  # 5 years off
        ],
    )
    assert import_arxiv(db, tmp_path).inserted == 2
    pre = db.execute(
        "SELECT id FROM papers WHERE dblp_key = 'arxiv:2311.00001'"
    ).fetchone()[0]
    db.execute(
        "INSERT INTO papers (id, dblp_key, title, norm_title, main_track, tier)"
        " VALUES (900, 'conf/x/C', 'Citing', 'citing', 1, 'ccf')"
    )
    db.execute(
        "INSERT INTO refs (citing, cited_paper, src) VALUES (900, ?, 's2')", (pre,)
    )
    db.commit()
    st = build_from_dblp(fix, db, csvs)
    assert st.reconciled == 1
    rows = db.execute(
        "SELECT id, dblp_key, arxiv_id FROM papers WHERE norm_title = ?",
        (title_key("A Mod Paper"),),
    ).fetchall()
    assert [(r["dblp_key"], r["arxiv_id"]) for r in rows] == [
        ("journals/pacmmod/A24", "2311.00001")
    ]
    assert db.execute("SELECT cited_paper FROM refs").fetchone()[0] == rows[0]["id"]
    assert db.execute(
        "SELECT 1 FROM papers WHERE dblp_key = 'arxiv:1901.00002'"
    ).fetchone()


def test_import_reconciles_existing_twins(tmp_path):
    db = _db(tmp_path)
    pid = _pre(db, "7.7", "Twin Seven")
    o = _owner(db, "conf/a/7", "Twin Seven")
    _write(tmp_path, [_rec("8.8", "Unrelated Eight")])
    s = import_arxiv(db, tmp_path)
    assert s.reconciled == 1
    assert db.execute("SELECT 1 FROM papers WHERE id = ?", (pid,)).fetchone() is None
    assert (
        db.execute("SELECT arxiv_id FROM papers WHERE id = ?", (o,)).fetchone()[0]
        == "7.7"
    )


# --- W5 (R7): never-searchable owners ignored; title-only dedupe needs close years ----


def test_import_ignores_never_searchable_owners(tmp_path):
    db = _db(tmp_path)
    co = _owner(db, "conf/a/co", "Colocated Workshop Paper", main_track=0, tier=None)
    ed = _owner(db, "conf/a/ed", "Editorial Note", doi="10.1/ed", non_paper=1)
    ax = _owner(db, "conf/a/ax", "Front Matter", arxiv_id="3.3", non_paper=1)
    _write(
        tmp_path,
        [
            _rec("1.1", "Colocated Workshop Paper", created="2021-02-01"),
            _rec("2.2", "Some Editorial", doi="10.1/ed"),
            _rec("3.3", "Something Else"),
        ],
    )
    s = import_arxiv(db, tmp_path)
    assert (s.inserted, s.dup_title, s.dup_doi, s.dup_arxiv) == (3, 0, 0, 0)
    arx = dict(db.execute("SELECT id, arxiv_id FROM papers"))
    assert arx[co] is None and arx[ed] is None and arx[ax] == "3.3"


def test_import_title_dedupe_needs_close_years(tmp_path):
    db = _db(tmp_path)
    near = _owner(db, "conf/a/n", "Knowledge Representation Near", year=2022)
    far = _owner(db, "conf/a/f", "Knowledge Representation", year=1977)
    unk = _owner(db, "conf/a/u", "Knowledge Unknown Year", year=None)
    nocr = _owner(db, "conf/a/c", "Record Without Created", year=2010)
    _write(
        tmp_path,
        [
            _rec("1.1", "Knowledge Representation Near", created="2020-03-01"),
            _rec("2.2", "Knowledge Representation", created="2002-01-01"),
            _rec("3.3", "Knowledge Unknown Year", created="2015-01-01"),
            _rec("4.4", "Record Without Created", created=""),
        ],
    )
    s = import_arxiv(db, tmp_path)
    assert (s.inserted, s.dup_title) == (1, 3)
    arx = dict(db.execute("SELECT id, arxiv_id FROM papers"))
    assert (arx[near], arx[far], arx[unk], arx[nocr]) == ("1.1", None, "3.3", "4.4")
    assert db.execute("SELECT 1 FROM papers WHERE dblp_key = 'arxiv:2.2'").fetchone()


# --- R9: preprint dates come from the arXiv id's first-version month -----------------


def test_first_version_date_new_style():
    assert first_version_date("2106.06577", "2023-05-02") == "2021-06-30"
    assert first_version_date("2106.06577", "2021-06-10") == "2021-06-10"


def test_first_version_date_old_style():
    assert first_version_date("cs/0001008", "2003-06-20") == "2000-01-31"
    assert first_version_date("hep-th/9901001", "1999-01-05") == "1999-01-05"


def test_first_version_date_unparsable_keeps_created():
    assert first_version_date("1.1", "2020-03-01") == "2020-03-01"
    assert first_version_date("2113.00001", "2020-03-01") == "2020-03-01"
    assert first_version_date("2106.06577", None) == "2021-06-30"
    assert first_version_date("1.1", None) is None


def test_import_uses_first_version_year_for_dedupe(tmp_path):
    db = _db(tmp_path)
    ccf = _owner(db, "conf/a/t", "Twin Of A Late Created Preprint", year=2021)
    _write(
        tmp_path,
        [_rec("2103.14781", "Twin Of A Late Created Preprint", created="2024-05-01")],
    )
    s = import_arxiv(db, tmp_path)
    assert (s.inserted, s.dup_title) == (0, 1)
    assert db.execute("SELECT arxiv_id FROM papers WHERE id = ?", (ccf,)).fetchone()[0]


def test_fix_preprint_dates_idempotent(tmp_path):
    db = _db(tmp_path)
    _pre(db, "2103.14781", "Late One", year=2024)
    _pre(db, "2007.05614", "Fine One", year=2020)
    db.execute(
        "UPDATE papers SET pub_date = '2024-05-01' WHERE arxiv_id = '2103.14781'"
    )
    db.execute(
        "UPDATE papers SET pub_date = '2020-07-10' WHERE arxiv_id = '2007.05614'"
    )
    db.commit()
    assert fix_preprint_dates(db) == 1
    r = db.execute("SELECT year, pub_date FROM papers WHERE arxiv_id = '2103.14781'")
    assert tuple(r.fetchone()) == (2021, "2021-03-31")
    r = db.execute("SELECT year, pub_date FROM papers WHERE arxiv_id = '2007.05614'")
    assert tuple(r.fetchone()) == (2020, "2020-07-10")
    assert fix_preprint_dates(db) == 0
