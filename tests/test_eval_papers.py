import sqlite3
from datetime import date

from citescout.evaluation.papers import build_paper_items
from citescout.index.db import ensure_schema, title_key


def test_truth_resolves_papers_and_external_works(small_db):
    items = build_paper_items(
        small_db, venues=["SOSP"], years=(2020, 2026), n=5, seed=13,
        heldout_after=date(2025, 7, 1), min_truth=1,
    )  # fmt: skip
    it = next(i for i in items if i.source["paper_id"] == 1)
    assert {t.node for t in it.truth} == {"p:2", "x:W100"}
    assert it.source["unresolved"] == 1
    assert it.exclude == ["p:1"] and title_key("Paper One") in it.exclude_keys
    assert it.published_before == date(2023, 10, 23)
    assert it.kind == "paper" and it.text.startswith("Paper One. We study")


def test_truth_excludes_self_and_later(small_db):
    it = build_paper_items(
        small_db, venues=["SOSP"], years=(2020, 2026), n=5, seed=13,
        heldout_after=date(2025, 7, 1), min_truth=1,
    )[0]  # fmt: skip
    nodes = {t.node for t in it.truth}
    assert "p:1" not in nodes and "p:3" not in nodes


def test_split_and_min_truth(small_db):
    items = build_paper_items(
        small_db, venues=["SOSP"], years=(2020, 2026), n=5, seed=13,
        heldout_after=date(2025, 7, 1), min_truth=2,
    )  # fmt: skip
    assert all(len(i.truth) >= 2 for i in items)
    assert {i.split for i in items} == {"seen"}
    assert build_paper_items(
        small_db, venues=["SOSP"], years=(2020, 2026), n=5, seed=13,
        heldout_after=date(2025, 7, 1), min_truth=3,
    ) == []  # fmt: skip


def _sampling_db(n_seen, n_held):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    ensure_schema(db)
    db.execute(
        "INSERT INTO papers (id, dblp_key, title, norm_title, year, main_track, non_paper)"
        " VALUES (1000,'old','Old Work','oldwork',1990,1,0)"
    )
    pid = 0
    for count, pub in ((n_seen, "2023-05-01"), (n_held, "2025-09-01")):
        for _ in range(count):
            pid += 1
            db.execute(
                "INSERT INTO papers (id, dblp_key, title, norm_title, year, pub_date,"
                " venue_abbr, abstract, main_track, non_paper)"
                " VALUES (?,?,?,?,?,?,'SOSP','abs',1,0)",
                (pid, f"k{pid}", f"T{pid}", f"t{pid}", int(pub[:4]), pub),
            )
            db.execute(
                "INSERT INTO refs (citing, cited_paper, src) VALUES (?,1000,'openalex')",
                (pid,),
            )
    db.commit()
    return db


def _build(db, n, seed=13):
    return build_paper_items(
        db, venues=["SOSP"], years=(2020, 2026), n=n, seed=seed,
        heldout_after=date(2025, 7, 1), min_truth=1,
    )  # fmt: skip


def _counts(items):
    return (
        sum(i.split == "seen" for i in items),
        sum(i.split == "heldout" for i in items),
    )


def test_half_half_split():
    assert _counts(_build(_sampling_db(10, 10), 6)) == (3, 3)


def test_shortfall_refilled_from_other_split():
    assert _counts(_build(_sampling_db(10, 1), 6)) == (5, 1)
    assert _counts(_build(_sampling_db(1, 10), 6)) == (1, 5)


def test_n_larger_than_available_returns_all():
    items = _build(_sampling_db(2, 3), 50)
    assert len(items) == 5 and _counts(items) == (2, 3)


def test_seed_is_deterministic():
    db = _sampling_db(20, 20)
    ids = [i.id for i in _build(db, 6)]
    assert ids == [i.id for i in _build(db, 6)]
    assert any([i.id for i in _build(db, 6, seed=s)] != ids for s in range(1, 6))


def test_truth_drops_twin_of_source_by_title_or_doi(small_db):
    small_db.execute(
        "INSERT INTO papers (id, dblp_key, title, norm_title, year, venue_abbr,"
        " main_track, non_paper) VALUES (5,'k5','Paper One',?,2022,'CoRR',0,0)",
        (title_key("Paper One"),),
    )
    small_db.execute(
        "INSERT INTO external_works (openalex_id, title, year, doi)"
        " VALUES ('W7','Paper one (preprint)',2022,'10.1/ONE')"
    )
    for paper, oa in [(5, None), (None, "W7")]:
        small_db.execute(
            "INSERT INTO refs (citing, cited_openalex, cited_paper, src)"
            " VALUES (1,?,?,'openalex')",
            (oa, paper),
        )
    small_db.commit()
    it = build_paper_items(
        small_db, venues=["SOSP"], years=(2020, 2026), n=5, seed=13,
        heldout_after=date(2025, 7, 1), min_truth=1,
    )[0]  # fmt: skip
    assert {t.node for t in it.truth} == {"p:2", "x:W100"}
