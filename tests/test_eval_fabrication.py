from fakes import FakeLLM

from citescout.evaluation.fabrication import (
    Proposed,
    _Proposals,
    audit_rows,
    exists,
    fab_summary,
    llm_only,
    make_llm_only_find,
    verify,
)
from citescout.evaluation.items import EvalItem, TruthRef
from citescout.evaluation.runner import PRESETS, ResultRow, make_find, run_eval
from citescout.evaluation.score import RecRow
from citescout.models import Paper


class FakeLookup:
    def __init__(self, works: dict[str, int | None], authors=None, fail=()):
        self.works = works
        self.authors = authors or []
        self.fail = fail
        self.calls = 0

    async def __call__(self, title: str) -> list[Paper]:
        self.calls += 1
        if title in self.fail:
            raise RuntimeError("down")
        return [
            Paper(title=t, year=y, authors=self.authors) for t, y in self.works.items()
        ]


async def vv(p, db, lookup, **kw):
    return (await verify(p, db, lookup, **kw)).verdict


def _item(id_="a"):
    return EvalItem(
        id=id_,
        kind="sentence",
        text="Caching matters.",
        truth=[TruthRef(key="x", title="X")],
        split="seen",
    )


async def test_exists_by_index_title_or_lookup(small_db):
    lk = FakeLookup({"Real Paper Elsewhere": 2019})
    assert await exists(Proposed(title="Paper One", year=2023), small_db, lk)
    assert lk.calls == 0
    assert await exists(
        Proposed(
            title="A study of replacement algorithms for a virtual-storage computer"
        ),
        small_db,
        lk,
    )
    assert await exists(Proposed(title="Real Paper Elsewhere", year=2020), small_db, lk)
    assert await exists(Proposed(title="Real Paper Elsewhere"), small_db, lk)
    assert await exists(  # exact key: year is not checked
        Proposed(title="Real Paper Elsewhere", year=2015), small_db, lk
    )
    assert not await exists(
        Proposed(title="A Paper That Was Never Written", year=2020), small_db, lk
    )


async def test_fuzzy_rules(small_db):
    base = "Efficient Caching for Distributed Storage Systems"
    # subtitle added by the result (rule 3) and dropped (rule 3/4)
    lk = FakeLookup({base + ": A Survey": 2020})
    assert await vv(Proposed(title=base, year=2021), small_db, lk) == "exists"
    lk = FakeLookup({base: 2020})
    p = Proposed(title=base + ": A Survey", year=2020)
    assert await vv(p, small_db, lk) == "exists"
    # different subtitles, same head (rule 4)
    lk = FakeLookup({base + ": An Evaluation": 2020})
    assert await vv(Proposed(title=base + ": A Survey"), small_db, lk) == "exists"
    # leading "The" dropped on a short title: key ratio >= 0.9, corroborated by year
    lk = FakeLookup({"The Paxos Made Simple": 2001})
    p = Proposed(title="Paxos Made Simple", year=2001)
    assert await vv(p, small_db, lk) == "exists"
    # fuzzy match two years off -> exists; three off -> fabricated
    lk = FakeLookup({base + "s": 2018})
    assert await vv(Proposed(title=base, year=2020), small_db, lk) == "exists"
    assert await vv(Proposed(title=base, year=2021), small_db, lk) == "fabricated"
    # missing result year passes
    lk = FakeLookup({base + "s": None})
    assert await vv(Proposed(title=base, year=2020), small_db, lk) == "exists"


async def test_short_titles_need_corroboration(small_db):
    lk = FakeLookup({"Paxos": 1998}, authors=["Leslie Lamport"])
    assert await vv(Proposed(title="Paxos"), small_db, lk) == "unverified"
    p = Proposed(title="Paxos", year=1998, authors=["L. Lamport"])
    assert await vv(p, small_db, lk) == "exists"
    p = Proposed(title="Paxos", year=1998, authors=["Jane Doe"])
    assert await vv(p, small_db, lk) == "unverified"
    assert await vv(Proposed(title="Zzyzx", year=1998), small_db, lk) == "fabricated"


async def test_lookup_error_isolated(small_db):
    lk = FakeLookup({"Real Paper Elsewhere": 2019}, fail=("Flaky Title Of Some Paper",))
    assert (
        await vv(Proposed(title="Flaky Title Of Some Paper"), small_db, lk)
        == "unverified"
    )
    assert await vv(Proposed(title="Real Paper Elsewhere"), small_db, lk) == "exists"


async def test_llm_only_prompt(small_db):
    llm = FakeLLM(lambda s, u, sch: _Proposals(papers=[Proposed(title="A")] * 3))
    out = await llm_only("Caching matters.", llm, k=2)
    assert len(out) == 2
    assert "up to 2 published papers" in llm.calls[0][1]
    assert "Only real papers" in llm.calls[0][1]


async def test_llm_only_rows_mark_fabricated(tmp_path, small_db):
    llm = FakeLLM(
        lambda s, u, sch: _Proposals(
            papers=[
                Proposed(title="Paper One", year=2023),
                Proposed(title="Paper  one", year=2023),
                Proposed(title="Invented Systems Paper For Caching"),
            ]
        )
    )
    find = make_llm_only_find(llm, small_db, FakeLookup({}))
    rows = await run_eval([_item()], ["L0-llm-only"], find, tmp_path)
    assert [r.verdict for r in rows[0].recs] == ["exists", "fabricated"]
    assert rows[0].tokens == 10
    assert rows[0].error is None


async def test_make_find_routes_llm_preset(small_db):
    assert PRESETS["L0-llm-only"][0] == "llm"
    llm = FakeLLM(
        lambda s, u, sch: _Proposals(papers=[Proposed(title="Paper One", year=2023)])
    )
    l0 = make_llm_only_find(llm, small_db, FakeLookup({}))
    find = make_find(None, None, l0)  # type: ignore[arg-type]
    oc = await find(_item(), "L0-llm-only")
    assert oc.recs[0].verdict == "exists"


def _row(config, recs, error=None):
    return ResultRow(
        config=config, item_id="a", kind="sentence", split="seen", recs=recs,
        hits=[], tokens=0, seconds=0, steps=0, stop="", dropped_by_gate=0, error=error,
    )  # fmt: skip


async def test_audit_rows(small_db):
    lk = FakeLookup({"Elsewhere Paper About Caching": 2020})
    cs = [
        RecRow(node="p:2", key="k", title="whatever", verdict="supported"),
        RecRow(node="x:W100", key="k", title="whatever", verdict="supported"),
        RecRow(doi="10.5555/1090694.1090708", key="k", title="zz", verdict="supported"),
        RecRow(
            key="elsewherepaperaboutcaching",
            title="Elsewhere Paper About Caching",
            verdict="supported",
        ),
    ]
    l0 = [
        RecRow(key="a", title="A", verdict="exists"),
        RecRow(key="b", title="B", verdict="fabricated"),
        RecRow(key="d", title="D", verdict="unverified"),
    ]
    rows = [
        _row("A6-pipeline", cs),
        _row("L0-llm-only", l0),
        _row("L0-llm-only", [RecRow(key="c", title="C", verdict="fabricated")], "boom"),
    ]
    res = await audit_rows(rows, small_db, lk)
    assert set(res) == {("A6-pipeline", "a"), ("L0-llm-only", "a")}
    assert res[("A6-pipeline", "a")] == {"exists": 4, "fabricated": 0, "unverified": 0}
    assert res[("L0-llm-only", "a")] == {"exists": 1, "fabricated": 1, "unverified": 1}
    assert fab_summary(res.values()) == {
        "exists": 5,
        "fabricated": 1,
        "unverified": 1,
        "rate": 1 / 6,
    }
    bad = [
        _row(
            "A6-pipeline",
            [RecRow(node="p:99", key="q", title="Nope Not A Real Paper", verdict="x")],
        )
    ]
    res = await audit_rows(bad, small_db, FakeLookup({}))
    assert fab_summary(res.values())["rate"] == 1.0
    down = FakeLookup({}, fail=("Nope Not A Real Paper",))
    res = await audit_rows(bad, small_db, down)
    assert fab_summary(res.values()) == {
        "rate": 0.0,
        "exists": 0,
        "fabricated": 0,
        "unverified": 1,
    }


def _add_paper(db, pid, title, year):
    from citescout.index.db import title_key

    db.execute(
        "INSERT INTO papers (id, dblp_key, title, norm_title, year, main_track, non_paper)"
        " VALUES (?,?,?,?,?,1,0)",
        (pid, f"k{pid}", title, title_key(title), year),
    )


async def test_leading_article_dropped(small_db):
    lk = FakeLookup({"The Raft Consensus": 2014}, authors=["Diego Ongaro"])
    p = Proposed(title="Raft Consensus", year=2014, authors=["D. Ongaro"])
    assert await vv(p, small_db, lk) == "exists"
    assert await vv(Proposed(title="Raft Consensus"), small_db, lk) == "unverified"
    _add_paper(small_db, 50, "The Raft Consensus", 2014)
    p = Proposed(title="Raft Consensus")
    assert await vv(p, small_db, FakeLookup({})) == "unverified"
    p = Proposed(title="Raft Consensus", year=2015)
    assert await vv(p, small_db, FakeLookup({})) == "exists"


async def test_index_title_shorter_than_proposal(small_db):
    _add_paper(small_db, 60, "Spanner: Google's Globally-Distributed Database", 2012)
    _add_paper(small_db, 61, "Monkey: Optimal Navigable Key-Value Store", 2017)
    none = FakeLookup({})
    p = Proposed(title="Spanner: Google's Globally-Distributed Database, extended")
    assert await vv(p, small_db, none) == "exists"
    p = Proposed(title="Spanner: Google's Globally-Distributed Database Revisited")
    assert await vv(p, small_db, none) == "exists"
    p = Proposed(title="Monkey: Optimal Navigable Key-Value Store Revisited")
    assert await vv(p, small_db, none) == "exists"
    p = Proposed(title="Monkey: Optimal Navigable Key-Value Store: A Survey")
    assert await vv(p, small_db, none) == "exists"
    p = Proposed(title="Spanner: Something Entirely Different Here")
    assert await vv(p, small_db, none) == "fabricated"


def test_prefix_query_uses_index(small_db):
    from citescout.evaluation.fabrication import PREFIX_SQL

    plan = " ".join(
        r[3]
        for r in small_db.execute("EXPLAIN QUERY PLAN " + PREFIX_SQL, ("ab", "ab{"))
    )
    assert "USING INDEX papers_norm_title" in plan or "papers_norm_title" in plan
    assert "SCAN" not in plan


# --- titles table, matched records, exclusions (I3) ------------------------


def _titles_db(rows):
    import sqlite3

    from citescout.evaluation.titles import SCHEMA
    from citescout.index.db import title_key

    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    db.executemany(
        "INSERT INTO titles VALUES (?,?,?,?,?)",
        [(title_key(t), t, y, a, "dblp:x") for t, y, a in rows],
    )
    return db


async def test_titles_table_confirms_after_index_before_lookup(small_db):
    from citescout.index.db import title_key

    titles = _titles_db(
        [
            ("Real Workshop Paper On Caching Policies", 2019, "smith"),
            ("Paxos", 1998, "lamport"),
            ("The Log-Structured Merge-Tree", 1996, "oneil"),
            ("Efficient Persistent Memory Allocation: A Survey", 2021, "lee"),
        ]
    )
    lk = FakeLookup({})
    v = await verify(
        Proposed(title="Real Workshop Paper On Caching Policies"),
        small_db,
        lk,
        titles=titles,
    )
    assert v.verdict == "exists" and lk.calls == 0
    assert v.match.key == title_key("Real Workshop Paper On Caching Policies")
    assert v.match.node is None and v.match.where == "titles"
    # short title: the stored first-author surname corroborates
    p = Proposed(title="Paxos", year=1998, authors=["Leslie Lamport"])
    assert await vv(p, small_db, lk, titles=titles) == "exists"
    p = Proposed(title="Paxos", year=1998, authors=["Jane Doe"])
    assert await vv(p, small_db, lk, titles=titles) == "unverified"
    # article variant and prefix range (stored title has a subtitle)
    p = Proposed(title="Log-Structured Merge-Tree", year=1996)
    assert await vv(p, small_db, lk, titles=titles) == "exists"
    p = Proposed(title="Efficient Persistent Memory Allocation", year=2021)
    assert await vv(p, small_db, lk, titles=titles) == "exists"
    assert lk.calls == 1  # only the inconclusive short title went outside
    p = Proposed(title="A Paper That Was Never Written", year=2020)
    assert await vv(p, small_db, lk, titles=titles) == "fabricated"
    assert lk.calls == 2


async def test_verify_returns_matched_index_record(small_db):
    lk = FakeLookup({"Crossref Only Paper About Caching": 2020})
    v = await verify(
        Proposed(title="arc a self-tuning, low overhead replacement cache"),
        small_db,
        lk,
    )
    assert v.match.node == "p:4" and v.match.index_id == 4
    assert v.match.doi == "10.5555/1090694.1090708"
    v = await verify(
        Proposed(
            title="A Study of Replacement Algorithms for a Virtual-Storage Computer"
        ),
        small_db,
        lk,
    )
    assert v.match.node == "x:W100" and v.match.doi == "10.1147/sj.52.0078"
    v = await verify(Proposed(title="Crossref Only Paper About Caching"), small_db, lk)
    assert v.verdict == "exists" and v.match.where == "lookup" and v.match.node is None


async def test_l0_recs_carry_matched_record_and_score(tmp_path, small_db):
    llm = FakeLLM(
        lambda s, u, sch: _Proposals(
            papers=[
                Proposed(
                    title="The LRU-K page replacement algorithm for database disk buffering"
                ),
                Proposed(title="Invented Systems Paper For Caching"),
            ]
        )
    )
    item = _item().model_copy(
        update={"truth": [TruthRef(node="p:2", key="zzz", title="LRU-K")]}
    )
    find = make_llm_only_find(llm, small_db, FakeLookup({}))
    rows = await run_eval([item], ["L0-llm-only"], find, tmp_path)
    r = rows[0].recs[0]
    assert (r.node, r.index_id, r.verdict) == ("p:2", 2, "exists")
    assert rows[0].hits == [1]
    assert rows[0].recs[1].node is None and rows[0].recs[1].verdict == "fabricated"


async def test_l0_drops_excluded_and_later_records(small_db):
    from datetime import date

    llm = FakeLLM(
        lambda s, u, sch: _Proposals(
            papers=[
                Proposed(title="Paper One", year=2023),  # the source paper (p:1)
                Proposed(title="ARC: A Self-Tuning, Low Overhead Replacement Cache"),
                Proposed(  # NSDI 2024-04-16: after the cutoff
                    title="SIEVE is Simpler than LRU: an Efficient Turn-Key "
                    "Eviction Algorithm for Web Caches"
                ),
                Proposed(title="Later Crossref Paper On Caching", year=2026),
            ]
        )
    )
    lk = FakeLookup({"Later Crossref Paper On Caching": 2026})
    item = _item().model_copy(
        update={
            "exclude": ["p:1"],
            "exclude_keys": ["10.5555/1090694.1090708"],
            "published_before": date(2024, 1, 1),
        }
    )
    oc = await make_llm_only_find(llm, small_db, lk)(item, "L0-llm-only")
    assert oc.recs == []
    item = item.model_copy(update={"published_before": date(2024, 6, 1)})
    oc = await make_llm_only_find(llm, small_db, lk)(item, "L0-llm-only")
    assert [r.node for r in oc.recs] == ["p:3"]


class _BrokenDb:
    def __init__(self, db):
        self.db = db

    def execute(self, sql, *a):
        if "FROM papers" in sql:
            import sqlite3

            raise sqlite3.OperationalError("database is locked")
        return self.db.execute(sql, *a)


async def test_index_errors_make_proposal_unverified(small_db):
    from citescout.evaluation.sentences import external_index

    ext = external_index(small_db)
    broken = _BrokenDb(small_db)
    p = Proposed(title="A Paper That Was Never Written", year=2020)
    assert await vv(p, broken, FakeLookup({}), ext=ext) == "unverified"
    lk = FakeLookup({"A Paper That Was Never Written": 2020})
    assert await vv(p, broken, lk, ext=ext) == "exists"


def test_stored_l0_counts_without_audit():
    from citescout.evaluation.fabrication import stored_l0_counts

    rows = [
        _row("L0-llm-only", [RecRow(key="a", title="A", verdict="exists"),
                             RecRow(key="b", title="B", verdict="fabricated")]),
        _row("A6-pipeline", [RecRow(key="c", title="C", verdict="supports")]),
        _row("L0-llm-only", [], error="boom").model_copy(update={"item_id": "z"}),
    ]  # fmt: skip
    assert stored_l0_counts(rows) == {
        ("L0-llm-only", "a"): {"exists": 1, "fabricated": 1, "unverified": 0}
    }
