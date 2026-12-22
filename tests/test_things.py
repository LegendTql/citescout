from datetime import date

import pytest
from fakes import FakeEmbedder, FakeLLM

from citescout.agent.tools import Toolbox
from citescout.index import SearchFilters
from citescout.index.db import connect, title_key
from citescout.index.fts import build_fts
from citescout.index.graph import compute_scores
from citescout.index.search import LocalIndex
from citescout.models import Paper
from citescout.pipeline.things import (
    CitedFor,
    EmptyContextIndex,
    ThingGroup,
    choose_document,
    page_bibtex,
    resolve_thing,
)
from citescout.slot_models import CiteSlot, PageSuggestion

SENT = "Linux schedules tasks with CFS and builds on Zorp."


def _add(
    db, pid, title, abstract, venue, kind, year, tier="ccf", authors=None, doi=None
):
    track = 1 if tier == "ccf" else 0
    import json

    db.execute(
        "INSERT INTO papers(id, dblp_key, title, norm_title, abstract, venue_abbr,"
        " ccf_tier, kind, year, pub_date, authors, doi, arxiv_id, main_track,"
        " non_paper, tier, cited_by)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?,?)",
        (
            pid,
            f"k{pid}",
            title,
            title_key(title),
            abstract,
            venue,
            "A" if tier == "ccf" else None,
            kind,
            year,
            f"{year}-06-01",
            json.dumps(authors or []),
            doi,
            f"1901.{pid:05d}" if tier == "preprint" else None,
            track,
            tier,
            10,
        ),
    )


@pytest.fixture
def idx(tmp_path):
    db = connect(tmp_path / "t.sqlite")
    # Zorp: arXiv 2019 + OSDI 2020 pair (same work)
    _add(
        db,
        1,
        "Zorp: a fast system for logs",
        "A log system.",
        "arXiv",
        "preprint",
        2019,
        "preprint",
    )
    _add(
        db,
        2,
        "Zorp: a fast system for logs",
        "A log system.",
        "OSDI",
        "conference",
        2020,
    )
    # name only in abstract
    _add(
        db,
        3,
        "Completely hidden design",
        "We present Quuxlet, a hidden design.",
        "SOSP",
        "conference",
        2018,
    )
    # two unrelated works named CFS
    _add(
        db,
        4,
        "CFS: Cooperative File System",
        "A p2p store.",
        "SOSP",
        "conference",
        2001,
    )
    _add(
        db,
        5,
        "CFS: the Completely Fair Scheduler",
        "A cpu scheduler.",
        "ATC",
        "conference",
        2007,
    )
    # property in later journal version only
    _add(db, 6, "Wibble: a store", "A key value store.", "NSDI", "conference", 2015)
    _add(
        db,
        7,
        "Wibble: a store",
        "A key value store with strong transactions.",
        "TOCS",
        "journal",
        2016,
    )
    # authors
    _add(
        db,
        8,
        "Granularity of locks",
        "Locking and transactions in databases.",
        "VLDB",
        "conference",
        1976,
        authors=["Jim Gray", "Raymond Lorie"],
    )
    _add(
        db,
        9,
        "Dangers of replication",
        "Replication and transactions.",
        "SIGMOD",
        "conference",
        1996,
        authors=["Jim Gray", "Pat Helland"],
    )
    _add(
        db,
        10,
        "Other transactions work",
        "Transactions everywhere.",
        "SIGMOD",
        "conference",
        1998,
        authors=["Ann Smith"],
    )
    _add(
        db,
        11,
        "Transaction recovery",
        "Recovery in transactions.",
        "SIGMOD",
        "conference",
        1999,
        authors=["Jim Gray"],
    )
    db.commit()
    compute_scores(db)
    build_fts(db, ["preprint"])
    db.close()
    i = LocalIndex(tmp_path / "t.sqlite", None, extra_tiers=["preprint"])
    yield i
    i.close()


def box(idx, **kw):
    return Toolbox(idx, FakeEmbedder(), [], kw.pop("filters", None), **kw)


def slot(thing, attaches_to="name", role="use", prop="", **kw):
    return CiteSlot(
        id="s1",
        anchor_text=thing,
        span=(0, len(thing)),
        attaches_to=attaches_to,
        role=role,
        thing=thing,
        property=prop,
        form="single",
        **kw,
    )


class FakeCtx:
    def __init__(self, rows=(), names=None):
        self.rows = list(rows)
        self.calls = []

    def works_cited_for(
        self, name, *, before=None, exclude=frozenset(), exclude_keys=frozenset()
    ):
        self.calls.append((name, before, exclude, exclude_keys))
        return [r for r in self.rows if r.node is None or r.node not in exclude]

    def names_for(self, node, **kw):
        return []


def titles(r):
    return [[p.title for p in g.papers] for g in r.groups]


async def test_name_in_title_resolves(idx):
    r = await resolve_thing(slot("Zorp"), SENT, box(idx), None, EmptyContextIndex())
    assert len(r.groups) == 1
    assert r.groups[0].papers[0].title.startswith("Zorp")
    assert r.groups[0].sources == ["name"]


async def test_name_only_in_abstract_resolves(idx):
    r = await resolve_thing(slot("Quuxlet"), SENT, box(idx), None, EmptyContextIndex())
    assert [p.title for p in r.groups[0].papers] == ["Completely hidden design"]


async def test_versions_grouped_earliest_peer_reviewed_first(idx):
    r = await resolve_thing(slot("Zorp"), SENT, box(idx), None, EmptyContextIndex())
    assert len(r.groups) == 1
    g = r.groups[0]
    assert [p.venue for p in g.papers] == ["OSDI", "arXiv"]


async def test_context_index_finds_name_absent_from_title_and_abstract(idx):
    ctx = FakeCtx([CitedFor("p:8", "Gray 76", None, False, 5)])
    r = await resolve_thing(slot("Locksmith"), SENT, box(idx), None, ctx)
    assert titles(r) == [["Granularity of locks"]]
    assert r.groups[0].sources == ["context"]
    assert ctx.calls[0][0] == "Locksmith"


async def test_ambiguous_name_returns_two_groups_with_note(idx):
    r = await resolve_thing(slot("CFS"), SENT, box(idx), None, EmptyContextIndex())
    assert len(r.groups) == 2 and any("ambiguous" in n for n in r.notes)


async def test_unknown_name_returns_no_groups(idx):
    r = await resolve_thing(
        slot("Nonexistentium"), SENT, box(idx), None, EmptyContextIndex()
    )
    assert r.groups == []


async def test_llm_proposal_counts_only_if_it_matches_a_record(idx):
    from citescout.pipeline.things import _Titles

    def handler(system, user, schema):
        return _Titles.model_validate(
            {
                "titles": [
                    {"title": "Granularity of locks", "year": 1976},
                    {"title": "An Invented Paper About Nothing", "year": 2001},
                ]
            }
        )

    llm = FakeLLM(handler)
    r = await resolve_thing(slot("Locksmith"), SENT, box(idx), llm, EmptyContextIndex())
    assert len(llm.calls) == 1
    assert titles(r) == [["Granularity of locks"]]
    assert r.groups[0].sources == ["llm"]


async def test_llm_none_makes_no_llm_call(idx):
    # no llm given: nothing to call, and a known name still resolves
    r = await resolve_thing(slot("Zorp"), SENT, box(idx), None, EmptyContextIndex())
    assert r.groups
    # llm given but two sources agree: no call
    ctx = FakeCtx([CitedFor("p:2", "Zorp", None, False, 3)])
    llm = FakeLLM(lambda *a: pytest.fail("called"))
    r = await resolve_thing(slot("Zorp"), SENT, box(idx), llm, ctx)
    assert llm.calls == [] and r.groups[0].agreement == 2


async def test_excluded_paper_never_returned(idx):
    ctx = FakeCtx(
        [
            CitedFor("p:2", "Zorp", None, False, 3),
            CitedFor("p:1", "Zorp", None, False, 1),
        ]
    )
    tb = box(idx, exclude={"p:2"})
    r = await resolve_thing(slot("Zorp"), SENT, tb, None, ctx)
    nodes = {p.index_id for g in r.groups for p in g.papers}
    assert 2 not in nodes
    # excluded by key, including the arXiv twin (same title key)
    tb = box(idx, exclude_keys={title_key("Zorp: a fast system for logs")})
    r = await resolve_thing(slot("Zorp"), SENT, tb, None, ctx)
    assert r.groups == []
    tb = box(idx, exclude_keys={"arxiv:1901.00001"})
    r = await resolve_thing(slot("Zorp"), SENT, tb, None, ctx)
    ids = {p.index_id for g in r.groups for p in g.papers}
    assert 1 not in ids
    assert ctx.calls[-1][2] == frozenset()  # tb.exclude passed through (empty here)
    assert ctx.calls[-1][3] == tb.exclude_keys


async def test_context_nodes_are_vetted_like_search_hits(idx):
    ctx = FakeCtx([CitedFor("p:8", "Gray 76", None, False, 5)])
    r = await resolve_thing(
        slot("Locksmith"), SENT, box(idx, exclude={"p:8"}), None, ctx
    )
    assert r.groups == []
    f = SearchFilters(published_before=date(1970, 1, 1))
    r = await resolve_thing(slot("Locksmith"), SENT, box(idx, filters=f), None, ctx)
    assert r.groups == []


async def test_published_before_filters_later_versions(idx):
    f = SearchFilters(published_before=date(2020, 1, 1))
    r = await resolve_thing(
        slot("Zorp"),
        SENT,
        box(idx, filters=f),
        None,
        EmptyContextIndex(),
        before=date(2020, 1, 1),
    )
    assert [p.venue for p in r.groups[0].papers] == ["arXiv"]
    # `before` alone also filters
    r = await resolve_thing(
        slot("Zorp"),
        SENT,
        box(idx),
        None,
        FakeCtx([CitedFor("p:2", "Z", None, False, 1)]),
        before=date(2020, 1, 1),
    )
    assert [p.venue for p in r.groups[0].papers] == ["arXiv"]


async def test_authors_slot_uses_surnames_and_property(idx):
    s = slot("Gray et al.", "authors", "credit", prop="transactions in databases")
    r = await resolve_thing(s, SENT, box(idx), None, EmptyContextIndex())
    flat = [p for g in r.groups for p in g.papers]
    assert flat and all(any("Gray" in a for a in p.authors) for p in flat)
    assert "Other transactions work" not in [p.title for p in flat]


async def test_bare_authors_slot_returns_up_to_three_with_note(idx):
    rows = [CitedFor(f"p:{n}", "x", None, False, 1) for n in (8, 9, 11)]
    rows.append(CitedFor("p:10", "x", None, False, 1))
    s = slot("Gray et al.", "authors", "credit")
    r = await resolve_thing(s, SENT, box(idx), None, FakeCtx(rows))
    assert 1 <= len(r.groups) <= 3 and len(r.groups) == 3
    assert r.notes


async def test_described_work_skips_lookup(idx):
    r = await resolve_thing(
        slot("a study", "described_work"), SENT, box(idx), None, EmptyContextIndex()
    )
    assert r.groups == []


def _p(title, year, kind, venue, abstract=None, **kw):
    return Paper(
        title=title, year=year, venue_kind=kind, venue=venue, abstract=abstract, **kw
    )


def _g(papers, pages=(), counts=None):
    nodes = [f"p:{i}" for i in range(len(papers))]
    return ThingGroup(
        papers=papers,
        nodes=nodes,
        pages=list(pages),
        agreement=1,
        sources=["name"],
        cited_counts={nodes[i]: c for i, c in (counts or {}).items()},
    )


PAGE = PageSuggestion(
    title="Proj", url="https://x.org", raw_reference="Proj", times_cited=9, bibtex=""
)


def test_choose_document_use_role_prefers_page_when_context_says_so():
    # page cited 9 times, the only paper version 2 times
    g = _g([_p("Proj", 2020, "conference", "OSDI")], [PAGE], {0: 2})
    assert choose_document(g, slot("Proj", role="use")).prefer_page is True
    g2 = _g([_p("Proj", 2020, "conference", "OSDI")], [PAGE], {0: 20})
    assert choose_document(g2, slot("Proj", role="use")).prefer_page is False
    for role in ("credit", "compare"):  # not in the page rule
        assert choose_document(g, slot("Proj", role=role)).prefer_page is False


def test_choose_document_use_picks_most_cited_version():
    g = _g(
        [_p("A", 2019, "conference", "OSDI"), _p("A", 2021, "journal", "TOCS")],
        counts={0: 1, 1: 7},
    )
    assert choose_document(g, slot("A", role="use")).papers[0].venue == "TOCS"
    assert choose_document(g, slot("A", role="baseline")).papers[0].venue == "TOCS"
    assert choose_document(g, slot("A", role="credit")).papers[0].venue == "OSDI"


def test_choose_document_property_swap_not_for_use():
    g = _g(
        [
            _p("W", 2015, "conference", "NSDI", "A key value store."),
            _p("W", 2016, "journal", "TOCS", "A store with strong transactions."),
        ]
    )
    assert (
        choose_document(g, slot("W", role="use", prop="transactions")).papers[0].venue
        == "NSDI"
    )
    assert (
        choose_document(g, slot("W", role="compare", prop="transactions"))
        .papers[0]
        .venue
        == "TOCS"
    )


def test_choose_document_credit_role_prefers_earliest_peer_reviewed():
    g = _g(
        [
            _p("A", 2019, "preprint", "arXiv"),
            _p("A", 2021, "journal", "TOCS"),
            _p("A", 2020, "conference", "OSDI"),
        ]
    )
    d = choose_document(g, slot("A", role="credit"))
    assert [p.venue for p in d.papers] == ["OSDI", "TOCS", "arXiv"]
    assert d.prefer_page is False


def test_choose_document_property_matches_later_version():
    g = _g(
        [
            _p("W", 2015, "conference", "NSDI", "A key value store."),
            _p(
                "W",
                2016,
                "journal",
                "TOCS",
                "A key value store with strong transactions.",
            ),
        ]
    )
    d = choose_document(g, slot("W", role="credit", prop="supports transactions"))
    assert d.papers[0].venue == "TOCS" and d.note
    d = choose_document(g, slot("W", role="credit"))
    assert d.papers[0].venue == "NSDI"


def test_page_bibtex_is_misc_with_url():
    b = page_bibtex("My Proj", "https://x.org/p", "myproj")
    assert b.startswith("@misc{myproj,")
    assert "title = {{My Proj}}" in b  # braced twice: a style keeps the capitals
    assert "key = {My Proj}" in b  # BibTeX sorts an entry without an author by it
    assert "howpublished = {\\url{https://x.org/p}}" in b
    assert "Accessed" not in b and "note" not in b  # no access date is claimed


def test_a_page_title_is_never_a_raw_reference_string():
    from citescout.pipeline.bibtex import page_title

    t = page_title
    assert (
        t(
            "Postgresql. https://www.postgresql.org/. Ac- cessed: 2025-02-03.",
            "PostgreSQL",
        )
        == "PostgreSQL"
    )
    assert (
        t(
            "Gurobi Optimization, LLC. Gurobi Optimizer Refer- ence Manual, 2026. URL: https://www.gurobi.com.",
            "Gurobi",
        )
        == "Gurobi Optimizer Reference Manual"  # the author "Org, LLC." left out
    )
    assert (
        t(
            "Hugging Face. Hugging Face Models. https:// huggingface.co/models.",
            "Hugging Face",
        )
        == "Hugging Face Models"
    )
    assert (
        t("Tongyi Qianwen, Nov. 2024, https://tongyi.aliyun.com/qianwen/.", "Qwen2.5")
        == "Tongyi Qianwen"  # the whole trailing date goes
    )
    assert t("https://example.org/x", "Thing") == "Thing"  # nothing before the address
    assert t("Git Large File Storage", "Git LFS") == "Git Large File Storage"  # a title
    assert t("", "Thing") == "Thing"


def test_a_page_address_is_cleaned_and_must_name_the_thing():
    from citescout.pipeline.bibtex import clean_page_url, url_names

    assert (
        clean_page_url("https://www.postgresql.org/.Ac-cessed")
        == "https://www.postgresql.org/"
    )
    assert clean_page_url("https://www.gurobi.com.") == "https://www.gurobi.com"
    assert (
        clean_page_url(
            "https://huggingface.co/Qwen/Qwen2.5-3B-Instruct?local-app=docker-model-runner"
        )
        == "https://huggingface.co/Qwen/Qwen2.5-3B-Instruct"
    )
    assert clean_page_url("https://x.org/p?id=3&utm_source=a") == "https://x.org/p?id=3"
    wiki = "https://en.wikipedia.org/wiki/Brotli_(software)"
    assert clean_page_url(wiki) == wiki  # the bracket is part of the address
    assert clean_page_url(wiki + ").") == wiki
    assert clean_page_url("https://x.org/a).") == "https://x.org/a"
    yes = [
        ("Git LFS", "https://git-lfs.com/"),
        ("S3", "https://docs.aws.amazon.com/AmazonS3/latest/API/ErrorResponses.html"),
        ("NetApp ONTAP", "https://www.netapp.com/ontap-data-management-software/"),
        ("PostgreSQL", "https://www.postgresql.org/"),
        (
            "Hugging Face base_model metadata",
            "https://huggingface.co/docs/hub/model-cards",
        ),
        ("Llama-3.2", "https://llama.com/docs/model-cards-and-prompt-formats/llama3_2"),
        ("xxHash128", "https://github.com/Cyan4973/xxHash"),
    ]
    for thing, url in yes:
        assert url_names(thing, url), (thing, url)
    no = [
        ("Zstandard", "http://www.rgoarchitects.com/Files/fallacies.pdf"),
        (
            "R2",
            "https://www.datasciencecentral.com/profiles/blogs/regression-analysis-how-do-i-interpret-r-squared",
        ),
        ("delta compression", "https://github.com/sisong/HDiffPatch"),
        ("Qwen2.5", "https://tongyi.aliyun.com/qianwen/"),
        ("", "https://x.org"),
    ]
    for thing, url in no:
        assert not url_names(thing, url), (thing, url)


def test_a_page_from_reference_lists_is_unconfirmed_when_its_address_names_something_else():
    from citescout.pipeline.things import CitedFor, _page

    row = CitedFor(
        node=None,
        is_page=True,
        count=3,
        url="http://www.rgoarchitects.com/Files/fallacies.pdf",
        raw_reference="Yann Collet. Smaller and faster data compression with zstandard. http://www. rgoarchitects. com/Files/fallacies. pdf, 2016.",
    )
    p = _page(row, "Zstandard")
    assert p is not None and p.verified is False  # listed for the author, never written
    assert p.title == "Smaller and faster data compression with zstandard"
    ok = _page(
        row._replace(
            url="https://facebook.github.io/zstd/.",
            raw_reference="Zstandard. https://facebook.github.io/zstd/. Accessed 2024.",
        ),
        "Zstandard",
    )
    assert ok is not None and ok.url == "https://facebook.github.io/zstd/"
    assert ok.title == "Zstandard"


async def test_lookup_name_joins_board_via_name_and_never_raises(idx):
    from citescout.agent.tools import CandidateBoard

    board = CandidateBoard(10)
    tb = box(idx, board=board)
    r = await tb.lookup_name("Zorp")
    assert r.candidates and all(
        "name" in board.get(c.node).found_by for c in r.candidates
    )
    none = await Toolbox(None, FakeEmbedder(), []).lookup_name("Zorp")
    assert none.candidates == [] and none.note


@pytest.fixture
def idx2(tmp_path):
    db = connect(tmp_path / "t2.sqlite")
    # Quill: title head; Other mentions it in the abstract only
    _add(db, 1, "Quill: a fast log", "A log.", "OSDI", "conference", 2010)
    _add(
        db,
        2,
        "Some other system",
        "We build on Quill for storage.",
        "SOSP",
        "conference",
        2012,
    )
    # Zyx: originator title lacks the name, two papers with Zyx mid-title cite it
    _add(
        db,
        3,
        "In Search of an Understandable Consensus Algorithm",
        "Zyx is a consensus algorithm for logs.",
        "ATC",
        "conference",
        2014,
    )
    _add(db, 4, "Verifying Zyx in Coq", "Proofs.", "PLDI", "conference", 2016)
    _add(db, 5, "Faster Zyx replication", "Speed.", "NSDI", "conference", 2017)
    # Qlib: original and follow-up (both title head), follow-up cites original
    _add(db, 6, "Qlib: a query library", "A library.", "VLDB", "conference", 2008)
    _add(
        db,
        7,
        "Qlib revisited: lessons learned",
        "Ten years on.",
        "VLDB",
        "conference",
        2018,
    )
    # clash: two unrelated Glint works
    _add(
        db,
        8,
        "Glint: a cooperative file system",
        "A peer to peer store of files.",
        "SOSP",
        "conference",
        2001,
    )
    _add(
        db,
        9,
        "Glint: a fair cpu scheduler",
        "A scheduler that shares processors.",
        "ATC",
        "conference",
        2007,
    )
    # a non-paper with the name in its title
    _add(db, 10, "Quill front matter", "", "SOSP", "conference", 2011)
    db.execute("UPDATE papers SET non_paper = 1 WHERE id = 10")
    for citing, cited in ((4, 3), (5, 3), (7, 6)):
        db.execute(
            "INSERT INTO refs (citing, cited_paper, src) VALUES (?,?,'openalex')",
            (citing, cited),
        )
    db.commit()
    compute_scores(db)
    build_fts(db)
    db.close()
    i = LocalIndex(tmp_path / "t2.sqlite", None)
    yield i
    i.close()


def first_titles(r):
    return [g.papers[0].title for g in r.groups]


async def test_title_head_beats_abstract_mention(idx2):
    r = await resolve_thing(slot("Quill"), SENT, box(idx2), None, EmptyContextIndex())
    assert first_titles(r) == ["Quill: a fast log"]
    # SENT is about something else: the sanity note, no ambiguity
    assert [n for n in r.notes if "ambiguous" in n] == []


async def test_originator_found_through_cited_by_candidates(idx2):
    r = await resolve_thing(slot("Zyx"), SENT, box(idx2), None, EmptyContextIndex())
    assert first_titles(r) == ["In Search of an Understandable Consensus Algorithm"]


async def test_follow_up_is_not_ambiguous(idx2):
    r = await resolve_thing(slot("Qlib"), SENT, box(idx2), None, EmptyContextIndex())
    assert first_titles(r) == ["Qlib: a query library"]
    assert not any("ambiguous" in n for n in r.notes)


async def test_genuine_clash_flagged(idx2):
    r = await resolve_thing(slot("Glint"), SENT, box(idx2), None, EmptyContextIndex())
    assert len(r.groups) == 2 and any("ambiguous" in n for n in r.notes)


async def test_property_overlap_breaks_clash(idx2):
    s = slot("Glint", prop="a peer to peer cooperative file system for sharing files")
    r = await resolve_thing(s, SENT, box(idx2), None, EmptyContextIndex())
    assert first_titles(r) == ["Glint: a cooperative file system"]
    assert not r.notes


async def test_no_strong_group_returns_empty_with_note(idx2):
    # "storage" occurs only in an abstract mention: weak, never enough alone
    r = await resolve_thing(slot("Storage"), SENT, box(idx2), None, EmptyContextIndex())
    assert r.groups == []
    assert any("no work introducing" in n for n in r.notes)


async def test_non_paper_never_returned(idx2):
    r = await Toolbox(idx2, FakeEmbedder(), []).lookup_name("Quill")
    assert "Quill front matter" not in [c.paper.title for c in r.candidates]


def test_title_acronym_matches():
    from citescout.pipeline.things import title_acronym_matches as ta

    assert ta("PBFT", "Practical Byzantine Fault Tolerance")
    assert ta("pbft", "Practical Byzantine Fault Tolerance: and more")
    assert ta(
        "LSM", "The Log-Structured Merge of the Trees"[:0] or "Log Structured Merge"
    )
    assert ta("CFS", "Completely Fair Scheduler")
    assert ta("ABC", "An Analysis of the Bit Counting")  # skip stop words
    # M2 (final review): the initials of a PREFIX of the content words also count
    assert ta("PBFT", "Practical Byzantine Fault Tolerance and Proactive Recovery")
    assert not ta("PBR", "Practical Byzantine Fault Tolerance and Proactive Recovery")
    assert not ta("AB", "Alpha Beta")  # too short to mean anything


@pytest.fixture
def idx3(tmp_path):
    db = connect(tmp_path / "t3.sqlite")
    # graph originator: its title and abstract lack the name; acronym of its title
    _add(
        db,
        30,
        "Practical Byzantine Fault Tolerance",
        "A replication algorithm.",
        "OSDI",
        "conference",
        1999,
    )
    for i in range(20, 25):
        _add(
            db,
            i,
            f"Variant {i} of PBFT",
            "A consensus variant.",
            "ICDCS",
            "conference",
            2020,
        )
        db.execute(
            "INSERT INTO refs (citing, cited_paper, src) VALUES (?,30,'openalex')", (i,)
        )
    # same-head follow-up without a citing edge
    _add(
        db,
        40,
        "Spanx: a global database",
        "A globally distributed database with external consistency and transactions.",
        "OSDI",
        "conference",
        2012,
    )
    _add(
        db,
        41,
        "Spanx: becoming a SQL system",
        "Spanx is a distributed database with SQL, consistency and transactions.",
        "SIGMOD",
        "conference",
        2017,
    )
    # a title merely starting with the name, and a hyphenated compound
    _add(
        db,
        50,
        "Mcx design on fast networks",
        "An evaluation of networks.",
        "ICPP",
        "conference",
        2011,
    )
    _add(
        db,
        51,
        "Mcx-Thor: an edge platform",
        "Edge computing.",
        "TSC",
        "conference",
        2026,
    )
    # subject-position intro vs "built on"
    _add(
        db,
        60,
        "A store for logs",
        "We present Quibble, a store for append-only logs.",
        "SOSP",
        "conference",
        2015,
    )
    _add(
        db,
        61,
        "Metadata at scale",
        "Our system is built on Frotz, a fast store, and is evaluated.",
        "FAST",
        "conference",
        2016,
    )
    db.commit()
    compute_scores(db)
    build_fts(db)
    db.close()
    i = LocalIndex(tmp_path / "t3.sqlite", None)
    yield i
    i.close()


async def test_graph_originator_found_by_title_acronym(idx3):
    r = await resolve_thing(slot("PBFT"), SENT, box(idx3), None, EmptyContextIndex())
    assert first_titles(r) == ["Practical Byzantine Fault Tolerance"]


async def test_graph_originator_respects_exclusion(idx3):
    r = await resolve_thing(
        slot("PBFT"), SENT, box(idx3, exclude={"p:30"}), None, EmptyContextIndex()
    )
    assert "Practical Byzantine Fault Tolerance" not in [
        p.title for g in r.groups for p in g.papers
    ]


async def test_same_head_followup_is_one_thing(idx3):
    r = await resolve_thing(slot("Spanx"), SENT, box(idx3), None, EmptyContextIndex())
    assert len(r.groups) == 1 and not any("ambiguous" in n for n in r.notes)
    assert [p.year for p in r.groups[0].papers] == [2012, 2017]


async def test_title_start_and_hyphen_compound_are_not_strong(idx3):
    for name in ("Mcx",):
        r = await resolve_thing(slot(name), SENT, box(idx3), None, EmptyContextIndex())
        assert r.groups == [] and any("no work introducing" in n for n in r.notes)


async def test_intro_needs_subject_position(idx3):
    r = await resolve_thing(slot("Quibble"), SENT, box(idx3), None, EmptyContextIndex())
    assert first_titles(r) == ["A store for logs"]
    r = await resolve_thing(slot("Frotz"), SENT, box(idx3), None, EmptyContextIndex())
    assert r.groups == []


async def test_unrelated_sentence_adds_check_note(idx3):
    s = "Linux schedules many tasks across processors."
    r = await resolve_thing(slot("Quibble"), s, box(idx3), None, EmptyContextIndex())
    assert any("different" in n for n in r.notes)
    r = await resolve_thing(
        slot("Quibble"),
        "We append records to Quibble logs for storage.",
        box(idx3),
        None,
        EmptyContextIndex(),
    )
    assert not any("different" in n for n in r.notes)


async def test_llm_called_when_no_context_evidence(idx3):
    from citescout.pipeline.things import _Titles

    llm = FakeLLM(lambda *a: _Titles(titles=[]))
    await resolve_thing(slot("Quibble"), SENT, box(idx3), llm, EmptyContextIndex())
    assert len(llm.calls) == 1


async def test_graph_originators_order_is_deterministic():
    import random
    from types import SimpleNamespace

    from citescout.pipeline.things import MAX_GRAPH_CANDIDATES, _graph_originators

    hits = [f"p:h{i}" for i in range(3)]
    cited = [f"p:r{i}" for i in range(MAX_GRAPH_CANDIDATES + 3)]  # all tie at 3
    tools = SimpleNamespace(index=object(), extra_tiers=None)
    outs = set()
    for seed in range(6):
        shuffled = cited[:]
        random.Random(seed).shuffle(shuffled)
        refs = {h: set(shuffled) for h in hits}
        outs.add(tuple(await _graph_originators(hits, {}, tools, refs)))
    assert outs == {tuple(sorted(cited)[:MAX_GRAPH_CANDIDATES])}


# === T4: a later paper ABOUT the thing (aspect documents) ===============================

WAFL = "Wafl: a write anywhere file layout"
ASPECT = "Checking Wafl metadata integrity"
ASPECT_SENT = "Recon and WAFL both check in-memory metadata."
ASPECT_PROP = "file system that checks metadata integrity in memory"


def _build_aspect_index(tmp_path, n_extra=0):
    db = connect(tmp_path / "t4.sqlite")
    _add(db, 1, WAFL, "We present Wafl, a file system layout.", "USENIX", "conference", 1994)  # fmt: skip
    _add(db, 2, ASPECT, "We check metadata integrity in memory for Wafl.", "FAST", "conference", 2018)  # fmt: skip
    _add(db, 3, "Wafl on flash", "Wafl runs on solid state devices.", "ATC", "conference", 2015)  # fmt: skip
    _add(db, 4, "Wafl snapshots at scale", "Snapshots of volumes.", "FAST", "conference", 2022)  # fmt: skip
    _add(db, 5, "Notes about Wafl metadata", "No citation of the original.", "FAST", "conference", 2019)  # fmt: skip
    for i in range(n_extra):
        _add(db, 100 + i, f"Wafl study number {i}", "Wafl aspects.", "FAST", "conference", 2016)  # fmt: skip
    citing = [2, 3, 4] + [100 + i for i in range(n_extra)]
    for c in citing:
        db.execute(
            "INSERT INTO refs (citing, cited_paper, src) VALUES (?,1,'openalex')", (c,)
        )
    db.commit()
    compute_scores(db)
    build_fts(db)
    db.close()
    return LocalIndex(tmp_path / "t4.sqlite", None)


@pytest.fixture
def idx4(tmp_path):
    i = _build_aspect_index(tmp_path)
    yield i
    i.close()


def aspect_titles(r):
    return [p.title for a in r.groups[0].aspects for p in a.papers]


async def test_aspect_documents_cite_the_winner_and_have_the_name_in_title(idx4):
    r = await resolve_thing(
        slot("WAFL", prop=ASPECT_PROP),
        ASPECT_SENT,
        box(idx4),
        None,
        EmptyContextIndex(),
    )
    assert [p.title for p in r.groups[0].papers] == [WAFL]
    # 2, 3, 4 cite the original; 5 does not
    assert sorted(aspect_titles(r)) == sorted(
        [ASPECT, "Wafl on flash", "Wafl snapshots at scale"]
    )
    assert r.groups[0].thing == "WAFL"


async def test_aspect_documents_respect_exclusion_and_cutoff(idx4):
    r = await resolve_thing(
        slot("WAFL"), ASPECT_SENT, box(idx4, exclude=frozenset({"p:2"})), None,
        EmptyContextIndex(),
    )  # fmt: skip
    assert ASPECT not in aspect_titles(r)
    r = await resolve_thing(
        slot("WAFL"), ASPECT_SENT, box(idx4), None, EmptyContextIndex(),
        before=date(2016, 1, 1),
    )  # fmt: skip
    assert aspect_titles(r) == ["Wafl on flash"]  # 2018 and 2022 are after the cutoff


async def test_aspect_documents_are_bounded(tmp_path):
    ix = _build_aspect_index(tmp_path, n_extra=15)
    calls: list[str] = []
    real = ix.neighbors

    def counting(node, direction, *a, **kw):
        calls.append(node)
        return real(node, direction, *a, **kw)

    ix.neighbors = counting
    try:
        r = await resolve_thing(
            slot("WAFL"), ASPECT_SENT, box(ix), None, EmptyContextIndex()
        )
    finally:
        ix.close()
    assert 0 < len(r.groups[0].aspects) <= 10
    assert max(calls.count(n) for n in set(calls)) == 1  # one neighbours query each


def _asp(title, abstract, year=2018):
    return _p(title, year, "conference", "FAST", abstract=abstract)


def _with_aspects(intro_abstract, *aspects, thing="WAFL"):
    g = _g([_p(WAFL, 1994, "conference", "USENIX", abstract=intro_abstract)])
    asp = [
        ThingGroup(papers=[a], nodes=[f"p:a{i}"], agreement=1, sources=["name"])
        for i, a in enumerate(aspects)
    ]
    return g.model_copy(update={"aspects": asp, "thing": thing})


SWAP_NOTE = (
    "cites a later paper about WAFL that matches the sentence; "
    "the original is listed second"
)


def test_aspect_swaps_above_both_thresholds_and_keeps_the_introducer_second():
    g = _with_aspects(
        "A file system layout.",
        _asp("Checking WAFL", "check metadata integrity in memory"),
    )
    d = choose_document(g, slot("WAFL", role="compare", prop=ASPECT_PROP), ASPECT_SENT)
    assert [p.title for p in d.papers] == ["Checking WAFL", WAFL]
    assert SWAP_NOTE in d.note


def test_aspect_no_swap_below_three_words():
    g = _with_aspects(
        "A file system layout.", _asp("Checking WAFL", "check metadata only")
    )
    d = choose_document(g, slot("WAFL", role="use", prop="check metadata"), ASPECT_SENT)
    assert [p.title for p in d.papers] == [WAFL] and "later paper" not in d.note


def test_aspect_no_swap_below_twice_the_introducers_overlap():
    g = _with_aspects(
        "Check metadata integrity in the layout.",  # the original shares 4 words
        _asp("Checking WAFL", "check metadata integrity in memory, also memory"),
    )
    d = choose_document(g, slot("WAFL", role="use", prop=ASPECT_PROP), ASPECT_SENT)
    assert d.papers[0].title == WAFL
    assert "later paper" not in d.note


def test_aspect_never_replaces_the_introducer_for_role_credit():
    g = _with_aspects(
        "A file system layout.",
        _asp("Checking WAFL", "check metadata integrity in memory"),
    )
    d = choose_document(g, slot("WAFL", role="credit", prop=ASPECT_PROP), ASPECT_SENT)
    assert [p.title for p in d.papers] == [WAFL] and d.note == ""


def test_aspect_choice_without_aspects_or_sentence_is_unchanged():
    g = _g([_p(WAFL, 1994, "conference", "USENIX")])
    assert [p.title for p in choose_document(g, slot("WAFL", prop="x")).papers] == [
        WAFL
    ]


def _paper(title):
    return Paper(title=title, year=2000, abstract="")


def test_title_head_tolerates_a_plural_on_the_last_token():
    from citescout.pipeline.things import _in_title, _title_head

    sing = _paper("End-To-End Arguments in System Design")
    assert _in_title("end-to-end argument", sing)  # term singular, title plural
    assert _title_head("end-to-end argument", _paper("End-to-End Arguments: why"))
    assert _title_head("end-to-end arguments", _paper("End-to-End Argument: why"))
    assert _title_head("Bus", _paper("Buses: a study"))
    assert _title_head("Bus", _paper("Bus: a study"))
    assert _in_title("end-to-end arguments", _paper("The End-To-End Argument"))


def test_title_head_plural_is_nothing_looser():
    from citescout.pipeline.things import _in_title, _title_head

    assert not _in_title("end-to-end argument", _paper("End-to-End Argumentation"))
    assert not _title_head("argument", _paper("Argumentation: a theory"))
    assert not _title_head("argument", _paper("Arguments over logs: a theory"))
    assert not _title_head("end argument", _paper("Ends: argument"))


def _owusu_index(tmp_path, build):
    from citescout.index.authors import build_author_index

    p = tmp_path / "o.sqlite"
    db = connect(p)
    _add(
        db,
        1,
        "Quiet pages",
        "Nothing relevant here.",
        "SOSP",
        "conference",
        2015,
        authors=["Kofi Owusu", "Ann Smith"],
    )
    _add(
        db,
        2,
        "Loud pages",
        "Other.",
        "SOSP",
        "conference",
        2016,
        authors=["Ann Smith"],
    )
    db.commit()
    compute_scores(db)
    build_fts(db, [])
    db.close()
    if build:
        build_author_index(p)
    return LocalIndex(p, None)


async def test_authors_slot_resolves_through_author_table(tmp_path):
    with _owusu_index(tmp_path, True) as i:
        s = slot("Owusu et al.", "authors", "credit")
        r = await resolve_thing(s, SENT, box(i), None, EmptyContextIndex())
        titles = [p.title for g in r.groups for p in g.papers]
        assert titles == ["Quiet pages"]


async def test_authors_slot_without_author_table_is_unchanged(tmp_path):
    with _owusu_index(tmp_path, False) as i:
        s = slot("Owusu et al.", "authors", "credit")
        r = await resolve_thing(s, SENT, box(i), None, EmptyContextIndex())
        assert r.groups == []


async def test_authors_slot_found_by_table_and_by_property_search(tmp_path):
    # regression: a work reached through both the author table ("authors") and the
    # property search ("name") has two source labels, which must sort
    with _owusu_index(tmp_path, True) as i:
        s = slot("Owusu et al.", "authors", "credit", prop="quiet pages")
        r = await resolve_thing(s, SENT, box(i), None, EmptyContextIndex())
        assert [p.title for g in r.groups for p in g.papers] == ["Quiet pages"]
        assert r.groups[0].sources == ["name", "authors"]


def _two_owusu_index(tmp_path):
    from citescout.index.authors import build_author_index

    p = tmp_path / "o2.sqlite"
    db = connect(p)
    _add(db, 1, "Quiet pages", "Paging without noise.", "SOSP", "conference", 2015,
         authors=["Kofi Owusu", "Ann Smith"])  # fmt: skip
    _add(db, 2, "Password inference using accelerometers", "Sensors leak keystrokes.",
         "SOSP", "conference", 2012, authors=["Kofi Owusu"])  # fmt: skip
    db.commit()
    compute_scores(db)
    build_fts(db, [])
    db.close()
    build_author_index(p)
    return LocalIndex(p, None)


async def test_several_works_by_the_authors_and_no_content_match_needs_a_check(
    tmp_path,
):
    # two works by Owusu, the sentence's property matches neither: the resolver must
    # not present the most-cited one as the answer
    with _two_owusu_index(tmp_path) as i:
        s = slot("Owusu et al.", "authors", "credit", prop="studied garbage collection")
        r = await resolve_thing(s, SENT, box(i), None, EmptyContextIndex())
        assert len(r.groups) == 2
        assert any(n.startswith("check:") for n in r.notes)


async def test_several_works_by_the_authors_with_a_content_match_is_not_flagged(
    tmp_path,
):
    with _two_owusu_index(tmp_path) as i:
        s = slot(
            "Owusu et al.",
            "authors",
            "credit",
            prop="inferred passwords from accelerometers",
        )
        r = await resolve_thing(s, SENT, box(i), None, EmptyContextIndex())
        assert r.groups[0].papers[0].title == "Password inference using accelerometers"
        assert not any(n.startswith("check:") for n in r.notes)


async def test_a_single_work_by_the_authors_is_not_flagged(tmp_path):
    with _owusu_index(tmp_path, True) as i:
        s = slot("Owusu et al.", "authors", "credit", prop="studied garbage collection")
        r = await resolve_thing(s, SENT, box(i), None, EmptyContextIndex())
        assert not any(n.startswith("check:") for n in r.notes)


async def test_two_works_by_the_authors_matching_equally_need_a_check(tmp_path):
    with _two_owusu_index(tmp_path) as i:
        s = slot("Owusu et al.", "authors", "credit", prop="pages keystrokes")
        r = await resolve_thing(s, SENT, box(i), None, EmptyContextIndex())
        assert len(r.groups) == 2
        assert (
            "check: several works by these authors match the sentence equally"
            in r.notes
        )


def test_aspect_no_swap_for_a_background_mention():
    # "X is the classic protocol for ...": a background mention cites the work that
    # introduced X, even when a later paper about X shares more words with the sentence
    # (found on the live site: "Paxos is the classic protocol for consensus" put a 2016
    # paper before The Part-Time Parliament)
    g = _with_aspects(
        "A file system layout.",
        _asp("Checking WAFL", "check metadata integrity in memory"),
    )
    d = choose_document(
        g, slot("WAFL", role="background", prop=ASPECT_PROP), ASPECT_SENT
    )
    assert d.papers[0].title == WAFL
    assert "later paper" not in d.note


def test_page_titles_from_garbled_reference_strings():
    from citescout.pipeline.bibtex import page_title as t

    # the address spaced out by PDF extraction, the organization first
    assert (
        t(
            "NetApp. Ontap data management software. https: //www.netapp.com/"
            "data-management/ontap- data-management-software/, 2024.",
            "NetApp ONTAP",
        )
        == "Ontap data management software"
    )
    assert (
        t(
            "Public Data Sets on AWS. http : / / aws . amazon . com / publicdatasets/. "
            "Accessed: 03/05/2012.",
            "Amazon S3",
        )
        == "Public Data Sets on AWS"
    )
    assert (
        t(
            "Yann Collet and contributors. Zstandard (zstd) real-time compression "
            "library. https://github.com/faceboo k/zstd, 2015.",
            "zstd",
        )
        == "Zstandard (zstd) real-time compression library"
    )
    assert (
        t("XetHub. From Files to Chunks: Improving HF Storage Efficiency. "
          "https://xethub.com/blog/x, 2024.", "Git LFS")
        == "From Files to Chunks: Improving HF Storage Efficiency"
    )  # fmt: skip
    # only the author names the thing: it stays, as a prefix of the title
    assert (
        t("PostgreSQL. Transaction isolation. https://www.postgresql.org/docs/x, 2024.",
          "PostgreSQL")
        == "PostgreSQL: Transaction isolation"
    )  # fmt: skip
    # a trailing date with its month goes; then the name in the author's spelling
    assert t("Postgresql, Oct. 2014. https://www.postgresql.org.", "PostgreSQL") == (
        "PostgreSQL"
    )
    # initials do not end the author part
    assert t("J. Smith and A. Jones. Some Tool. https://x.org", "Some Tool") == (
        "Some Tool"
    )


def test_page_addresses_lose_tracking_and_view_parameters():
    from citescout.pipeline.bibtex import clean_page_url

    assert (
        clean_page_url(
            "https://huggingface.co/Qwen/Qwen2.5-3B-Instruct?inference_provider=featherless-ai"
        )
        == "https://huggingface.co/Qwen/Qwen2.5-3B-Instruct"
    )
    assert (
        clean_page_url("https://huggingface.co/models?sort=downloads")
        == "https://huggingface.co/models"
    )
    assert clean_page_url("https://github.com/a/b#readme") == "https://github.com/a/b"
    assert clean_page_url("https://x.github.io/d/?s=1#/guide") == (
        "https://x.github.io/d/#/guide"  # a fragment may be a route there
    )
    # elsewhere a query may name the page: only trackers go
    assert (
        clean_page_url(
            "https://x.org/show_bug.cgi?id=938&inference_provider=a&fbclid=b"
        )
        == "https://x.org/show_bug.cgi?id=938"
    )


def test_an_encyclopedia_from_reference_lists_is_not_a_page():
    from citescout.pipeline.bibtex import not_an_origin
    from citescout.pipeline.things import CitedFor, _page

    row = CitedFor(
        node=None,
        raw_reference="Rolling Hash. https://en.wikipedia.org/wiki/ Rolling_hash.",
        url="https://en.wikipedia.org/wiki/Rolling_hash",
        is_page=True,
        count=1,
    )
    assert _page(row, "rolling hash") is None
    assert not_an_origin("https://de.wikipedia.org/wiki/X")
    assert not not_an_origin("https://www.netapp.com/wikipedia.org")


def test_choose_document_puts_the_published_version_before_the_preprint():
    pre = _p(
        "Learning both Weights", 2015, "preprint", "arXiv", "Pruning saves storage."
    )
    pub = _p("Learning both Weights", 2015, "conference", "NeurIPS", "We prune.")
    g = _g([pre, pub], counts={0: 9, 1: 1})  # the preprint is cited more for it
    for role in ("use", "baseline", "credit"):
        assert choose_document(g, slot("W", role=role)).papers[0].venue == "NeurIPS"
    # nor does a better-reading preprint abstract move it first
    d = choose_document(g, slot("W", role="compare", prop="storage savings"))
    assert [p.venue for p in d.papers] == ["NeurIPS", "arXiv"]
    # preprints only: the most cited one first, as before
    g2 = _g([pre, pre.model_copy(update={"year": 2016})], counts={0: 1, 1: 5})
    assert choose_document(g2, slot("W", role="use")).papers[0].year == 2016


def test_a_preprint_and_its_published_version_are_one_group():
    from citescout.pipeline.things import _cluster, _Entry

    nips = Paper(
        title="Learning both Weights and Connections for Efficient Neural Network",
        authors=["Song Han", "Jeff Pool"],
        year=2015,
        venue="NeurIPS",
        venue_kind="conference",
    )
    arxiv = Paper(
        title="Learning both Weights and Connections for Efficient Neural Networks",
        authors=["Han", "Pool"],
        year=2015,
        venue="arXiv",
        venue_kind="preprint",
        arxiv_id="1506.02626",
    )
    other = Paper(title="Deep Compression", authors=["Han"], year=2015)
    clusters = _cluster(
        [
            _Entry("p:2", arxiv, "name"),
            _Entry("p:1", nips, "name"),
            _Entry("p:3", other, "name"),
        ]
    )
    assert [[p.venue for p in c.papers] for c in clusters] == [
        ["NeurIPS", "arXiv"],
        [None],
    ]
