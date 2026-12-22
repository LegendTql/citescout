from __future__ import annotations

from pathlib import Path

from citescout.models import Paper
from citescout.pipeline.bibtex import bibtex_for, bibtex_from_index, make_cite_key
from citescout.sources.base import SourceError

FIX = Path(__file__).parent / "fixtures" / "dblp_rec.bib"
LFS = "The Design and Implementation of a Log-Structured File System"


def test_cite_key_and_collision():
    p = Paper(title=LFS, authors=["Mendel Rosenblum"], year=1992)
    taken: set[str] = set()
    assert make_cite_key(p, taken) == "rosenblum1992design"
    assert make_cite_key(p, taken) == "rosenblum1992designb"
    assert make_cite_key(p, taken) == "rosenblum1992designc"
    assert {"rosenblum1992design", "rosenblum1992designb"} <= taken
    n = make_cite_key(
        Paper(title="Ñandú systems", authors=["José Núñez"], year=2020), taken
    )
    assert n.startswith("nunez")


def test_cite_key_no_year_no_author():
    assert (
        make_cite_key(Paper(title="Towards a Theory", authors=["A. B. O'Neil"]), set())
        == "oneiltheory"
    )
    assert make_cite_key(Paper(title="The of"), set()).isascii()


class FakeDblp:
    def __init__(self, error=False):
        self.error = error

    async def bibtex(self, key):
        if self.error:
            raise SourceError("dblp.org", 503)
        return FIX.read_text()


async def test_bibtex_from_dblp_rekeyed():
    p = Paper(title="Attention is All you Need", dblp_key="conf/nips/VaswaniSPUJGKP17")
    out = await bibtex_for(p, "vaswani2017attention", FakeDblp())
    assert out.startswith("@inproceedings{vaswani2017attention,")
    assert "DBLP:conf" not in out.splitlines()[0]
    assert "biburl" in out


async def test_bibtex_built_escapes():
    p = Paper(
        title="R&D at 100% speed_up",
        authors=["A B"],
        year=2020,
        venue="Proc. of A&B",
        venue_kind="conference",
        doi="10.1/x",
    )
    out = await bibtex_for(p, "b2020r", FakeDblp())
    assert out.startswith("@inproceedings{b2020r,")
    assert r"R\&D at 100\% speed\_up" in out
    assert "title = {{" in out
    assert r"booktitle = {Proc. of A\&B}" in out
    assert "doi = {10.1/x}" in out and "author = {A B}" in out


async def test_bibtex_falls_back_when_dblp_fails():
    p = Paper(
        title="T",
        authors=["A B", "C D"],
        year=2019,
        venue="J",
        venue_kind="journal",
        dblp_key="journals/x/1",
    )
    out = await bibtex_for(p, "b2019t", FakeDblp(error=True))
    assert out.startswith("@article{b2019t,")
    assert "author = {A B and C D}" in out and "journal = {J}" in out


async def test_bibtex_preprint_misc():
    p = Paper(
        title="T",
        authors=["A B"],
        year=2017,
        venue_kind="preprint",
        arxiv_id="1706.03762",
    )
    out = await bibtex_for(p, "k", FakeDblp())
    assert out.startswith("@misc{k,")
    assert "eprint = {1706.03762}" in out and "archivePrefix = {arXiv}" in out


def test_cite_key_keeps_digits():
    p = Paper(title="3D Gaussian Splatting", authors=["Bernhard Kerbl"], year=2023)
    assert make_cite_key(p, set()) == "kerbl20233d"


def test_bibtex_from_index_conference_and_journal():
    conf = Paper(
        title="R&D Paper",
        authors=["Ann Lee", "Bob Ray"],
        year=2021,
        venue="SOSP",
        venue_kind="conference",
        dblp_key="conf/sosp/Lee21",
        doi="10.1145/1.2",
        pages="1-15",
        source="index",
    )
    out = bibtex_from_index(conf, "lee2021r", "ACM Symposium on Operating Systems")
    assert out.startswith("@inproceedings{lee2021r,")
    assert "booktitle = {ACM Symposium on Operating Systems}" in out
    assert r"title = {{R\&D Paper}}" in out
    assert "author = {Ann Lee and Bob Ray}" in out
    assert "pages = {1--15}" in out and "doi = {10.1145/1.2}" in out
    fallback = bibtex_from_index(conf, "k", None)
    assert "booktitle = {SOSP}" in fallback
    jr = conf.model_copy(
        update={"venue": "TOCS", "venue_kind": "journal", "pages": None, "doi": None}
    )
    out = bibtex_from_index(jr, "k", "ACM Transactions on Computer Systems")
    assert out.startswith("@article{k,")
    assert "journal = {ACM Transactions on Computer Systems}" in out
    assert "pages" not in out and "doi" not in out
    assert "= {}" not in out


async def test_bibtex_for_index_paper_is_offline_and_uses_ccf_name():
    class Exploding:
        async def bibtex(self, key):
            raise AssertionError("DBLP must not be called for index papers")

    p = Paper(
        title="A Systems Paper",
        authors=["Ann Lee"],
        year=2021,
        venue="SOSP",
        venue_kind="conference",
        dblp_key="conf/sosp/Lee21",
        source="index",
    )
    out = await bibtex_for(p, "lee2021systems", Exploding())
    assert out.startswith("@inproceedings{lee2021systems,")
    # the venue table's name with the edition a reader recognises
    assert (
        "booktitle = {ACM Symposium on Operating Systems Principles (SOSP '21)}" in out
    )


async def test_bibtex_external_partial_fields_misc():
    p = Paper(
        title="Only A Title",
        authors=["Ann Lee"],
        openalex_id="W1",
        source="external",
        venue_kind="conference",
    )
    out = await bibtex_for(p, "lee", FakeDblp())
    assert out.startswith("@misc{lee,")
    assert "year" not in out and "booktitle" not in out and "doi" not in out
    assert "title = {{Only A Title}}" in out
    assert "= {}" not in out


async def test_bibtex_external_misc_with_venue_howpublished():
    p = Paper(
        title="T",
        year=2020,
        venue="Some Venue",
        doi="10.1/x",
        openalex_id="W1",
        source="external",
    )
    out = await bibtex_for(p, "k", FakeDblp())
    assert out.startswith("@misc{k,")
    assert "howpublished = {Some Venue}" in out and "year = {2020}" in out
    assert "doi = {10.1/x}" in out


def test_no_empty_fields_for_blank_values():
    p = Paper(title="T", authors=["  "], venue="  ", venue_kind="conference", year=1)
    assert "= {}" not in bibtex_from_index(p, "k", None)


def test_pages_escaped_and_normalized():
    p = Paper(title="T", venue_kind="journal", venue="J", pages="12-34", source="index")
    assert "pages = {12--34}" in bibtex_from_index(p, "k", None)
    p = p.model_copy(update={"pages": "12--34"})
    assert "pages = {12--34}" in bibtex_from_index(p, "k", None)
    p = p.model_copy(update={"pages": "5\u201310"})
    assert "pages = {5--10}" in bibtex_from_index(p, "k", None)
    p = p.model_copy(update={"pages": "e1&2"})
    assert r"pages = {e1\&2}" in bibtex_from_index(p, "k", None)


async def test_bibtex_external_without_year_is_misc():
    p = Paper(
        title="T",
        venue="J",
        venue_kind="journal",
        openalex_id="W1",
        source="external",
    )
    out = await bibtex_for(p, "k", FakeDblp())
    assert out.startswith("@misc{k,") and "year" not in out


# --- W6 (R8/M3): BibTeX for preprint and workshop index rows -------------------------


def test_bibtex_from_index_preprint_has_eprint():
    p = Paper(
        title="A Preprint",
        authors=["Lee"],
        year=2024,
        venue="arXiv",
        venue_kind="preprint",
        doi="10.48550/arxiv.2401.00001",
        arxiv_id="2401.00001",
        dblp_key="arxiv:2401.00001",
        source="index",
    )
    out = bibtex_from_index(p, "k", None)
    assert out.startswith("@misc{k,")
    assert "eprint = {2401.00001}" in out and "archivePrefix = {arXiv}" in out


def test_bibtex_from_index_workshop_is_inproceedings():
    p = Paper(
        title="A Workshop Paper",
        year=2023,
        venue="HotStorage",
        venue_kind="workshop",
        dblp_key="conf/hotstorage/X23",
        source="index",
    )
    out = bibtex_from_index(p, "k", None)
    assert out.startswith("@inproceedings{k,")
    assert "booktitle = {HotStorage}" in out
    assert "eprint" not in out


def _entry(**kw):
    from citescout.pipeline.bibtex import bibtex_from_index

    base = {"title": "T", "authors": ["Ann Lee"], "year": 2025, "source": "index"}
    base.update(kw)
    abbr = base.pop("abbr", None)
    name = base.pop("name", None)
    return bibtex_from_index(Paper(**base), "k", name, abbr)


def test_a_journal_first_venue_is_a_journal_article_with_volume_and_article_number():
    out = _entry(
        venue="SIGMOD", venue_kind="conference", dblp_key="journals/pacmmod/XiangW25",
        pages="344:1-344:26", volume="3", number="6", name="ACM SIGMOD Conference",
        abbr="SIGMOD",
    )  # fmt: skip
    assert out.startswith("@article{k,")
    assert "journal = {Proceedings of the ACM on Management of Data}" in out
    assert "volume = {3}" in out and "number = {6}" in out
    assert "articleno = {344}" in out and "numpages = {26}" in out
    assert "pages = {344:1--344:26}" in out
    pvldb = _entry(
        venue="VLDB",
        venue_kind="conference",
        dblp_key="journals/pvldb/X25",
        pages="2941-2954",
    )
    assert "journal = {Proceedings of the VLDB Endowment}" in pvldb
    assert "pages = {2941--2954}" in pvldb  # a page range stays one


def test_a_findings_paper_is_findings_whatever_the_venue_row_says():
    out = _entry(
        venue="ACL", venue_kind="conference", dblp_key="conf/acl/ChenWXZC25",
        doi="10.18653/v1/2025.findings-acl.554",
        name="Annual Meeting of the Association for Computational Linguistics", abbr="ACL",
    )  # fmt: skip
    assert (
        "booktitle = {Findings of the Association for Computational Linguistics: ACL 2025}"
        in out
    )
    main = _entry(venue="ACL", venue_kind="conference", dblp_key="conf/acl/X25",
                  doi="10.18653/v1/2025.acl-long.1", name="Annual Meeting of the ACL", abbr="ACL")  # fmt: skip
    assert "booktitle = {Annual Meeting of the ACL (ACL '25)}" in main


def test_a_conference_name_gets_its_edition_once():
    from citescout.pipeline.bibtex import with_edition

    assert (
        with_edition("USENIX Symposium on OSDI", "OSDI", 2024)
        == "USENIX Symposium on OSDI (OSDI '24)"
    )
    assert with_edition("Proc. of OSDI 2024", "OSDI", 2024) == "Proc. of OSDI 2024"
    assert (
        with_edition("Name", None, 2024) == "Name"
        and with_edition("Name", "X", None) == "Name"
    )
    assert with_edition("Proc. SOSP '09", "SOSP", 2009) == "Proc. SOSP '09"


def test_a_preprint_prints_its_arxiv_number_and_a_team_is_one_author():
    out = _entry(
        title="Gemma 3", authors=["Gemma Team", "Aishwarya Kamath"], venue="arXiv",
        venue_kind="preprint", arxiv_id="2503.19786", dblp_key="arxiv:2503.19786",
    )  # fmt: skip
    assert out.startswith("@misc{k,")
    assert "howpublished = {arXiv preprint arXiv:2503.19786}" in out
    assert "eprint = {2503.19786}" in out
    assert "author = {{Gemma Team} and Aishwarya Kamath}" in out
