from __future__ import annotations

import httpx
import pytest

from citescout.models import Paper
from citescout.pipeline.gate import check_existence, verify_existence
from citescout.sources.base import SourceError

TITLE = "The Design and Implementation of a Log-Structured File System"


def P(**kw) -> Paper:
    base = {
        "title": TITLE,
        "authors": ["Mendel Rosenblum", "John Ousterhout"],
        "year": 1992,
        "doi": "10.1145/121132.121137",
    }
    base.update(kw)
    return Paper(**base)


class FakeCrossref:
    def __init__(self, by_doi=None, hits=None, error=False):
        self._by_doi, self._hits, self.error = by_doi, hits or [], error

    async def by_doi(self, doi):
        if self.error:
            raise SourceError("api.crossref.org", 503)
        return self._by_doi

    async def search_title(self, title, limit=3):
        if self.error:
            raise SourceError("api.crossref.org", 503)
        return self._hits


class FakeDblp:
    def __init__(self, hits=None, error=False):
        self.hits, self.error = hits or [], error

    async def search_title(self, title, limit=3):
        if self.error:
            raise SourceError("dblp.org", 503)
        return self.hits


class FakeById:
    def __init__(self, paper=None):
        self.paper, self.calls = paper, []

    async def by_id(self, i):
        self.calls.append(i)
        return self.paper


def run(paper, crossref=None, dblp=None, arxiv=None, openalex=None):
    return verify_existence(
        paper,
        crossref=crossref or FakeCrossref(),
        dblp=dblp or FakeDblp(),
        arxiv=arxiv or FakeById(),
        openalex=openalex or FakeById(),
    )


async def test_gate_accepts_matching_record():
    out = await run(
        P(abstract="cand abs"),
        crossref=FakeCrossref(by_doi=P(venue="TOCS", venue_kind="journal")),
    )
    assert out is not None and out.venue == "TOCS" and out.abstract == "cand abs"


async def test_gate_authoritative_fields_win_and_found_by_union():
    auth = P(year=1992, found_by={"crossref"})
    out = await run(P(year=1993, found_by={"s2"}), crossref=FakeCrossref(by_doi=auth))
    assert out.year == 1992 and out.found_by == {"crossref", "s2"}


async def test_gate_rejects_title_mismatch():
    cr = FakeCrossref(by_doi=P(title="Completely Different Paper About Cats"))
    assert await run(P(), crossref=cr) is None


async def test_gate_rejects_missing_doi():
    assert await run(P(), crossref=FakeCrossref(by_doi=None)) is None


async def test_gate_rejects_author_mismatch():
    cr = FakeCrossref(by_doi=P(authors=["Jane Smith"]))
    assert await run(P(), crossref=cr) is None


async def test_gate_author_accents_ignored():
    cr = FakeCrossref(by_doi=P(authors=["José Núñez"]))
    assert await run(P(authors=["Jose Nunez"]), crossref=cr) is not None


async def test_gate_year_tolerance():
    assert (
        await run(P(year=2022), crossref=FakeCrossref(by_doi=P(year=2023))) is not None
    )
    assert await run(P(year=2020), crossref=FakeCrossref(by_doi=P(year=2023))) is None


async def test_gate_source_error_is_rejection():
    assert await run(P(), crossref=FakeCrossref(error=True)) is None


async def test_gate_adds_dblp_key():
    hit = Paper(
        title=TITLE,
        year=1992,
        venue="ACM Trans. Comput. Syst.",
        venue_kind="journal",
        dblp_key="journals/tocs/RosenblumO92",
    )
    out = await run(P(), crossref=FakeCrossref(by_doi=P()), dblp=FakeDblp([hit]))
    assert out.dblp_key == "journals/tocs/RosenblumO92"
    assert out.venue == "ACM Trans. Comput. Syst." and out.venue_kind == "journal"


async def test_gate_dblp_error_is_nonfatal():
    out = await run(P(), crossref=FakeCrossref(by_doi=P()), dblp=FakeDblp(error=True))
    assert out is not None and out.dblp_key is None


async def test_gate_ignores_dissimilar_dblp_hit():
    hit = Paper(title="Something else entirely", dblp_key="x/y")
    out = await run(P(), crossref=FakeCrossref(by_doi=P()), dblp=FakeDblp([hit]))
    assert out.dblp_key is None


async def test_gate_arxiv_id_path():
    ax = FakeById(P(doi=None, arxiv_id="1706.03762"))
    out = await run(P(doi=None, arxiv_id="1706.03762"), arxiv=ax)
    assert out is not None and ax.calls == ["1706.03762"]


async def test_gate_arxiv_doi_uses_arxiv_not_crossref():
    ax = FakeById(P(doi="10.48550/arxiv.1706.03762", arxiv_id="1706.03762"))
    cand = P(doi="10.48550/arxiv.1706.03762", arxiv_id="1706.03762")
    out = await run(cand, crossref=FakeCrossref(by_doi=None), arxiv=ax)
    assert out is not None


async def test_gate_openalex_path():
    oa = FakeById(P(doi=None, openalex_id="W1"))
    out = await run(P(doi=None, openalex_id="W1"), openalex=oa)
    assert out is not None and oa.calls == ["W1"]


async def test_gate_title_search_picks_best_passing_hit():
    wrong_author = P(authors=["Jane Smith"])
    good = P(title=TITLE)
    out = await run(P(doi=None), crossref=FakeCrossref(hits=[wrong_author, good]))
    assert out is not None and out.authors[0] == "Mendel Rosenblum"


async def test_gate_title_search_none_when_no_hit_passes():
    assert (
        await run(P(doi=None), crossref=FakeCrossref(hits=[P(title="Nope nothing")]))
        is None
    )


async def test_gate_title_search_error():
    assert await run(P(doi=None), crossref=FakeCrossref(error=True)) is None


async def test_gate_candidate_dblp_key_dropped_when_dblp_errors():
    out = await run(
        P(dblp_key="bogus/key"),
        crossref=FakeCrossref(by_doi=P()),
        dblp=FakeDblp(error=True),
    )
    assert out is not None and out.dblp_key is None


async def test_gate_candidate_dblp_key_dropped_when_no_hit():
    out = await run(P(dblp_key="bogus/key"), crossref=FakeCrossref(by_doi=P()))
    assert out.dblp_key is None


async def test_gate_arxiv_path_doi_comes_from_record():
    ax = FakeById(P(doi="10.5555/published", arxiv_id="1706.03762"))
    out = await run(P(doi="10.48550/arxiv.1706.03762", arxiv_id="1706.03762"), arxiv=ax)
    assert out.doi == "10.5555/published"
    ax = FakeById(P(doi=None, arxiv_id="1706.03762"))
    out = await run(P(doi="10.48550/arxiv.1706.03762", arxiv_id="1706.03762"), arxiv=ax)
    assert out.doi is None


async def test_gate_arxiv_id_derived_from_arxiv_doi_without_crossref():
    class Boom(FakeCrossref):
        async def by_doi(self, doi):
            raise AssertionError("crossref must not be called")

    ax = FakeById(P(doi="10.48550/arxiv.1706.03762", arxiv_id="1706.03762"))
    out = await run(
        P(doi="10.48550/arxiv.1706.03762", arxiv_id=None), crossref=Boom(), arxiv=ax
    )
    assert out is not None and ax.calls == ["1706.03762"]


async def test_gate_unexpected_exception_rejects_paper(caplog):
    class Bad(FakeCrossref):
        async def by_doi(self, doi):
            raise KeyError("malformed")

    assert await run(P(), crossref=Bad()) is None
    assert "existence check failed" in caplog.text


async def test_gate_dblp_unexpected_exception_nonfatal():
    class Bad(FakeDblp):
        async def search_title(self, title, limit=3):
            raise ValueError("bad")

    assert await run(P(), crossref=FakeCrossref(by_doi=P()), dblp=Bad()) is not None


def check(paper, crossref=None, **kw):
    return check_existence(
        paper,
        crossref=crossref or FakeCrossref(),
        dblp=kw.get("dblp") or FakeDblp(),
        arxiv=kw.get("arxiv") or FakeById(),
        openalex=kw.get("openalex") or FakeById(),
    )


class RaisingCrossref:
    def __init__(self, exc):
        self.exc = exc

    async def by_doi(self, doi):
        raise self.exc

    async def search_title(self, title, limit=3):
        raise self.exc


async def test_outcome_verified():
    out = await check(P(), FakeCrossref(by_doi=P()))
    assert out.status == "verified" and out.paper is not None


async def test_outcome_rejected_when_record_absent():
    out = await check(P(), FakeCrossref(by_doi=None))
    assert out.status == "rejected" and out.paper is None and out.reason


async def test_outcome_rejected_on_title_mismatch():
    out = await check(
        P(), FakeCrossref(by_doi=P(title="Completely Different Paper About Cats"))
    )
    assert out.status == "rejected" and out.paper is None


@pytest.mark.parametrize(
    "exc",
    [httpx.ReadTimeout("t"), SourceError("api.crossref.org", 503), KeyError("x")],
)
async def test_outcome_unverified_on_resolver_error(exc):
    out = await check(P(), RaisingCrossref(exc))
    assert out.status == "unverified" and out.paper is None and out.reason


async def test_outcome_dblp_error_still_verified():
    out = await check(P(), FakeCrossref(by_doi=P()), dblp=FakeDblp(error=True))
    assert out.status == "verified"


SPANNER_FULL = "Spanner: Google's Globally-Distributed Database"
F2FS_FULL = "F2FS: A New File System for Flash Storage"


@pytest.mark.parametrize(
    "cand_title,record_title",
    [
        (SPANNER_FULL, "Spanner"),
        ("Spanner", SPANNER_FULL),
        (F2FS_FULL, "F2FS"),
        ("F2FS", F2FS_FULL),
    ],
)
async def test_gate_accepts_main_title_match(cand_title, record_title):
    cand = P(title=cand_title, authors=["James C. Corbett"], year=2013)
    record = P(title=record_title, authors=["James C. Corbett"], year=2013)
    out = await run(cand, crossref=FakeCrossref(by_doi=record))
    assert out is not None


async def test_gate_main_titles_alone_do_not_match():
    cand = P(title="Spanner: A Tool for Wrench Analysis", authors=["J. Corbett"])
    record = P(title=SPANNER_FULL, authors=["J. Corbett"])
    assert await run(cand, crossref=FakeCrossref(by_doi=record)) is None


async def test_gate_keeps_candidate_abstract():
    # Evidence was checked against the candidate's abstract: it must survive.
    cand = P(abstract="Candidate abstract the judge quoted from.")
    record = P(abstract="A different authoritative abstract.")
    out = await run(cand, crossref=FakeCrossref(by_doi=record))
    assert out.abstract == "Candidate abstract the judge quoted from."
    out = await run(P(abstract=None), crossref=FakeCrossref(by_doi=record))
    assert out.abstract == "A different authoritative abstract."


def _hit(key, **kw):
    base = {"title": TITLE, "year": 1992, "dblp_key": key}
    base.update(kw)
    return Paper(**base)


async def test_gate_dblp_rejects_hit_with_different_doi():
    hit = _hit("conf/x/Other92", doi="10.9/other", venue_kind="journal")
    out = await run(P(), crossref=FakeCrossref(by_doi=P()), dblp=FakeDblp([hit]))
    assert out.dblp_key is None


async def test_gate_dblp_skips_corr_for_published_paper():
    record = P(venue="TOCS", venue_kind="journal")
    corr = _hit("journals/corr/abs-1234", venue="CoRR", venue_kind="preprint")
    out = await run(P(), crossref=FakeCrossref(by_doi=record), dblp=FakeDblp([corr]))
    assert out.dblp_key is None
    pub = _hit("journals/tocs/RosenblumO92", venue_kind="journal")
    out = await run(
        P(), crossref=FakeCrossref(by_doi=record), dblp=FakeDblp([corr, pub])
    )
    assert out.dblp_key == "journals/tocs/RosenblumO92"


async def test_gate_dblp_corr_allowed_for_preprint():
    arxiv_rec = P(
        doi="10.48550/arxiv.2301.00001",
        arxiv_id="2301.00001",
        venue_kind="preprint",
    )
    corr = _hit(
        "journals/corr/abs-2301-00001",
        doi="10.48550/arXiv.2301.00001",
        venue="CoRR",
        venue_kind="preprint",
    )
    out = await run(
        P(doi=None, arxiv_id="2301.00001"),
        arxiv=FakeById(arxiv_rec),
        dblp=FakeDblp([corr]),
    )
    assert out.dblp_key == "journals/corr/abs-2301-00001"


async def test_gate_dblp_prefers_matching_venue_kind():
    record = P(venue="SOSP", venue_kind="conference")
    journal = _hit("journals/tocs/RosenblumO92", venue_kind="journal")
    conf = _hit(
        "conf/sosp/RosenblumO91",
        title=TITLE + ".",
        venue_kind="conference",
        year=1991,
    )
    out = await run(
        P(), crossref=FakeCrossref(by_doi=record), dblp=FakeDblp([journal, conf])
    )
    assert out.dblp_key == "conf/sosp/RosenblumO91"


class ExplodingSource:
    """Any call is a failure: the index path must be offline."""

    def __getattr__(self, name):
        raise AssertionError(f"unexpected network call: {name}")


def _index_paper(**kw) -> Paper:
    base = {
        "title": "Some Index Paper",
        "authors": ["Ann Lee"],
        "year": 2021,
        "venue": "SOSP",
        "venue_kind": "conference",
        "dblp_key": "conf/sosp/Lee21",
        "doi": "10.1145/1.2",
        "pages": "1-15",
        "source": "index",
        "index_id": 7,
    }
    base.update(kw)
    return Paper(**base)


async def test_index_paper_verified_offline():
    paper = _index_paper()
    out = await check_existence(
        paper,
        crossref=ExplodingSource(),
        dblp=ExplodingSource(),
        arxiv=ExplodingSource(),
        openalex=ExplodingSource(),
    )
    assert out.status == "verified" and out.paper is not None
    assert out.paper.dblp_key == "conf/sosp/Lee21"
    assert out.paper.doi == "10.1145/1.2" and out.paper.pages == "1-15"
    assert out.paper.title == paper.title and out.paper.source == "index"
    assert not out.dblp_failed


async def test_index_paper_without_doi_gets_no_doi():
    out = await check_existence(
        _index_paper(doi=None),
        crossref=ExplodingSource(),
        dblp=ExplodingSource(),
        arxiv=ExplodingSource(),
        openalex=ExplodingSource(),
    )
    assert out.status == "verified" and out.paper.doi is None


def _external(**kw) -> Paper:
    base = {
        "title": "Candidate Title",
        "authors": ["Cand Author"],
        "year": 2000,
        "doi": "10.9/fake",
        "venue": "Fake Venue",
        "venue_kind": "journal",
        "openalex_id": "W42",
        "source": "external",
        "found_by": {"co_cited"},
    }
    base.update(kw)
    return Paper(**base)


async def test_external_verified_via_openalex():
    record = Paper(
        title="Candidate Title",
        authors=["Cand Author"],
        year=2001,
        doi="10.1/real",
        venue="Real Journal",
        venue_kind="journal",
        openalex_id="W42",
    )
    oa = FakeById(record)
    out = await check(_external(), openalex=oa)
    assert oa.calls == ["W42"]
    assert out.status == "verified"
    p = out.paper
    assert (p.title, p.year, p.doi, p.venue, p.authors) == (
        "Candidate Title",
        2001,
        "10.1/real",
        "Real Journal",
        ["Cand Author"],
    )
    assert p.source == "external" and p.openalex_id == "W42"
    assert p.found_by == {"co_cited"}


async def test_external_record_without_doi_does_not_inherit_candidate_doi():
    record = Paper(title="Candidate Title", openalex_id="W42")
    out = await check(_external(), openalex=FakeById(record))
    assert out.status == "verified"
    assert out.paper.doi is None and out.paper.year is None and out.paper.venue is None


async def test_external_missing_rejected():
    out = await check(_external(), openalex=FakeById(None))
    assert out.status == "rejected"


async def test_external_without_openalex_id_rejected():
    out = await check(_external(openalex_id=None))
    assert out.status == "rejected"


async def test_external_lookup_error_unverified():
    class Failing:
        async def by_id(self, i):
            raise SourceError("api.openalex.org", 503)

    out = await check(_external(), openalex=Failing())
    assert out.status == "unverified"


async def test_external_keeps_candidate_abstract():
    record = Paper(title="Candidate Title", abstract="record abs", openalex_id="W42")
    out = await check(_external(abstract="judged abs"), openalex=FakeById(record))
    assert out.status == "verified" and out.paper.abstract == "judged abs"
    out = await check(_external(abstract=None), openalex=FakeById(record))
    assert out.paper.abstract == "record abs"


async def test_external_title_mismatch_rejected():
    record = Paper(title="A Completely Different Work On Graphs", openalex_id="W42")
    out = await check(_external(), openalex=FakeById(record))
    assert out.status == "rejected" and "mismatch" in out.reason


async def test_external_author_mismatch_rejected():
    record = Paper(title="Candidate Title", authors=["Other Person"], openalex_id="W42")
    out = await check(_external(), openalex=FakeById(record))
    assert out.status == "rejected"


@pytest.mark.parametrize("missing", ["index_id", "dblp_key"])
async def test_index_paper_missing_row_or_key_rejected(missing):
    out = await check_existence(
        _index_paper(**{missing: None}),
        crossref=ExplodingSource(),
        dblp=ExplodingSource(),
        arxiv=ExplodingSource(),
        openalex=ExplodingSource(),
    )
    assert out.status == "rejected" and out.paper is None


async def test_preprint_index_row_reason_names_arxiv_not_dblp():
    out = await check_existence(
        _index_paper(
            dblp_key="arxiv:2401.00001",
            venue="arXiv",
            venue_kind="preprint",
            arxiv_id="2401.00001",
        ),
        crossref=ExplodingSource(),
        dblp=ExplodingSource(),
        arxiv=ExplodingSource(),
        openalex=ExplodingSource(),
    )
    assert out.status == "verified"
    assert "arxiv" in out.reason.lower() and "dblp" not in out.reason.lower()
    dblp = await check_existence(
        _index_paper(),
        crossref=ExplodingSource(),
        dblp=ExplodingSource(),
        arxiv=ExplodingSource(),
        openalex=ExplodingSource(),
    )
    assert dblp.reason == "verified (index)"
