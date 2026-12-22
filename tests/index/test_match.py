import json

from citescout.index.db import title_key
from citescout.index.match import (
    best_index_match,
    index_candidates,
    is_short,
    match_titles,
    title_variants,
    year_ok,
)


def _add(db, pid, title, year, authors=()):
    db.execute(
        "INSERT INTO papers (id, dblp_key, title, norm_title, year, authors,"
        " main_track, non_paper) VALUES (?,?,?,?,?,?,1,0)",
        (pid, f"m{pid}", title, title_key(title), year, json.dumps(list(authors))),
    )
    db.commit()


def test_match_titles_rules():
    assert match_titles("Paper One", "paper one!") == "exact"
    assert match_titles("The Paper One", "Paper One") == "exact"
    long_ = "A Very Long Title About Caching Policies"
    assert match_titles(long_, long_ + ": With A Subtitle") == "fuzzy"  # prefix
    assert match_titles(long_ + ": Part A", long_ + ": Part B") == "fuzzy"  # head
    assert match_titles("Efficient Caching Policies Here", "Efficient Caching Policy Here") == "fuzzy"  # fmt: skip
    assert match_titles("Totally Different Thing Entirely", long_) is None
    assert match_titles("", "x") is None


def test_variants_year_short():
    key, keys = title_variants("The LRU-K Page Replacement Algorithm")
    assert key == "lrukpagereplacementalgorithm"
    assert "thelrukpagereplacementalgorithm" in keys and key in keys
    assert year_ok(None, 1990) and year_ok(2000, 2002) and not year_ok(2000, 2003)
    assert (
        is_short("Paxos")
        and is_short("Two Words")
        and not is_short("Three Longer Words")
    )


def test_candidates_and_best_match(small_db):
    t = "LRU-K Page Replacement Algorithm for Database Disk Buffering"
    assert {c.node for c in index_candidates(small_db, t)} == {"p:2"}  # article variant
    m = best_index_match(small_db, t, 1993, [])
    assert m.node == "p:2" and m.index_id == 2 and m.where == "index"
    # exact key: no year check
    assert best_index_match(small_db, t, 2020, []).node == "p:2"
    # external work
    x = best_index_match(
        small_db, "A study of replacement algorithms for a virtual-storage computer", 1966, []
    )  # fmt: skip
    assert x.node == "x:W100" and x.where == "external"
    assert best_index_match(small_db, "No Such Paper Exists Anywhere", None, []) is None
    assert best_index_match(small_db, "", None, []) is None


def test_prefix_and_fuzzy_year(small_db):
    # stored title is a prefix of the proposal (subtitle added), within +-2 years
    t = "ARC: A Self-Tuning, Low Overhead Replacement Cache and More"
    assert best_index_match(small_db, t, 2004, []).node == "p:4"
    assert best_index_match(small_db, t, 2006, []) is None  # 3 years off
    assert best_index_match(small_db, t, None, []).node == "p:4"
    # pre-colon head >= 20 chars
    _add(small_db, 10, "Headline Topic Of Great Length", 2010)
    assert best_index_match(small_db, "Headline Topic Of Great Length: Second", 2010, []).node == "p:10"  # fmt: skip


def test_short_title_needs_corroboration(small_db):
    _add(small_db, 11, "Paxos", 1998, ["Leslie Lamport"])
    assert best_index_match(small_db, "Paxos", None, []) == "unverified"
    assert best_index_match(small_db, "Paxos", 1998, ["Jane Doe"]) == "unverified"
    assert best_index_match(small_db, "Paxos", 2010, ["Leslie Lamport"]) == "unverified"
    m = best_index_match(small_db, "Paxos", 1998, ["Leslie Lamport"])
    assert m.node == "p:11"


def test_exact_record_beats_earlier_fuzzy_neighbour(small_db):
    full = "Alpha Beta Gamma Delta Epsilon Zeta Eta"
    _add(small_db, 20, "Alpha Beta Gamma Delta Ep", 2010)  # prefix of the proposal
    _add(small_db, 21, full, 2010)
    assert next(c.node for c in index_candidates(small_db, full)) == "p:20"
    assert best_index_match(small_db, full, 2010, []).node == "p:21"


def test_ratio_path(small_db):
    # a scanned neighbour one character longer: ratio >= 0.9 (also a prefix, but
    # candidate lookup is key-based, so this is the closest reachable ratio case)
    _add(small_db, 30, "Scalable Lock Management For Multicore Systems", 2015)
    t = "Scalable Lock Management For Multicore System"
    assert match_titles(t, "Scalable Lock Management For Multicore Systems") == "fuzzy"
    assert best_index_match(small_db, t, 2016, []).node == "p:30"
    assert best_index_match(small_db, t, 2019, []) is None
