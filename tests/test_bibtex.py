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


# --- bibliography quality: every author, the published version, the right type ------


class FakeCrossref:
    """`by_doi` from a dict; records which DOIs were asked."""

    def __init__(self, records=None, error=None):
        self.records, self.error, self.asked = records or {}, error, []

    async def by_doi(self, doi):
        self.asked.append(doi)
        if self.error:
            raise self.error
        return self.records.get(doi)


RFC8478 = "Zstandard Compression and the application/zstd Media Type"


async def test_an_rfc_lists_its_editor_author_and_its_number():
    # OpenAlex (the external work's verified record) names Y. Collet only: Crossref
    # lists M. Kucherawy, the RFC's "Ed.", as its editor, and OpenAlex drops editors
    openalex = Paper(
        title=RFC8478,
        authors=["Y. Collet"],
        year=2018,
        doi="10.17487/rfc8478",
        openalex_id="W2765756720",
        source="external",
    )
    crossref = FakeCrossref(
        {
            "10.17487/rfc8478": Paper(
                title=RFC8478,
                authors=["Y. Collet", "M. Kucherawy"],
                year=2018,
                doi="10.17487/rfc8478",
            )
        }
    )
    out = await bibtex_for(openalex, "collet2018zstandard", FakeDblp(), crossref)
    assert crossref.asked == ["10.17487/rfc8478"]
    assert out.startswith("@misc{collet2018zstandard,")
    assert "author = {Y. Collet and M. Kucherawy}" in out
    assert "series = {Request for Comments}" in out
    assert "number = {8478}" in out and "howpublished = {RFC 8478}" in out
    assert "publisher = {RFC Editor}" in out
    assert "url = {https://www.rfc-editor.org/info/rfc8478}" in out
    # without a Crossref answer the entry is still an RFC, with what is verified
    alone = await bibtex_for(openalex, "k", FakeDblp(), FakeCrossref(error=OSError()))
    assert "author = {Y. Collet}" in alone and "number = {8478}" in alone


async def test_an_external_journal_paper_gets_volume_and_pages_from_crossref():
    huffman = Paper(
        title="A Method for the Construction of Minimum-Redundancy Codes",
        authors=["David A. Huffman"],
        year=1952,
        venue="Proceedings of the IRE",
        venue_kind="journal",
        doi="10.1109/jrproc.1952.273898",
        source="external",
    )
    record = huffman.model_copy(
        update={"volume": "40", "number": "9", "pages": "1098-1101", "source": "web"}
    )
    crossref = FakeCrossref({huffman.doi: record})
    out = await bibtex_for(huffman, "huffman1952method", FakeDblp(), crossref)
    assert out.startswith("@article{huffman1952method,")
    assert "volume = {40}" in out and "number = {9}" in out
    assert "pages = {1098--1101}" in out
    # a record of another title (a wrong DOI) adds nothing
    other = FakeCrossref({huffman.doi: record.model_copy(update={"title": "Other"})})
    out2 = await bibtex_for(huffman, "k", FakeDblp(), other)
    assert "volume" not in out2 and "pages" not in out2


def test_completion_from_crossref_never_drops_or_invents_a_name():
    from citescout.pipeline.bibtex import complete_from_crossref

    p = Paper(title="T One", authors=["Ann Lee", "Bob Ray"], year=2020)
    fewer = Paper(title="T One", authors=["A. Lee"], year=2020)
    assert complete_from_crossref(p, fewer).authors == ["Ann Lee", "Bob Ray"]
    other = Paper(title="T One", authors=["C. Doe", "E. Fox", "G. Hu"], year=2020)
    assert complete_from_crossref(p, other).authors == ["Ann Lee", "Bob Ray"]
    more = Paper(title="T One", authors=["A. Lee", "B. Ray", "C. Doe"], year=2020)
    assert complete_from_crossref(p, more).authors == ["A. Lee", "B. Ray", "C. Doe"]
    assert complete_from_crossref(p, None) is p


MODEL_CARDS = Paper(
    title="Model Cards for Model Reporting",
    authors=["Mitchell", "Wu", "Zaldivar"],
    year=2018,
    venue="arXiv",
    venue_kind="preprint",
    doi="10.1145/3287560.3287596",  # the arXiv record carries the publisher's DOI
    arxiv_id="1810.03993",
    dblp_key="arxiv:1810.03993",
    source="index",
)
FAT19 = Paper(
    title="Model Cards for Model Reporting",
    authors=["Margaret Mitchell", "Simone Wu", "Andrew Zaldivar"],
    year=2019,
    venue="Proceedings of the Conference on Fairness, Accountability, and Transparency",
    venue_kind="conference",
    doi="10.1145/3287560.3287596",
    pages="220-229",
)


async def test_a_preprint_with_a_publishers_doi_is_written_as_its_published_version():
    crossref = FakeCrossref({MODEL_CARDS.doi: FAT19})
    out = await bibtex_for(MODEL_CARDS, "mitchell2018model", FakeDblp(), crossref)
    assert out.startswith("@inproceedings{mitchell2018model,")
    assert "booktitle = {Proceedings of the Conference on Fairness" in out
    assert "year = {2019}" in out and "pages = {220--229}" in out
    assert "author = {Margaret Mitchell and Simone Wu and Andrew Zaldivar}" in out
    assert "eprint" not in out and "arXiv preprint" not in out
    # the DOI's record is another work, or Crossref fails: the preprint as it is
    for cr in (
        FakeCrossref({MODEL_CARDS.doi: FAT19.model_copy(update={"title": "Else"})}),
        FakeCrossref(error=OSError("down")),
    ):
        out = await bibtex_for(MODEL_CARDS, "k", FakeDblp(), cr)
        assert out.startswith("@misc{k,") and "eprint = {1810.03993}" in out


async def test_an_index_preprint_with_an_arxiv_doi_and_published_rows_stay_offline():
    crossref = FakeCrossref({})
    pre = MODEL_CARDS.model_copy(update={"doi": "10.48550/arxiv.1810.03993"})
    await bibtex_for(pre, "k", FakeDblp(), crossref)
    pub = MODEL_CARDS.model_copy(
        update={"venue": "SOSP", "venue_kind": "conference", "dblp_key": "conf/x/1"}
    )
    await bibtex_for(pub, "k", FakeDblp(), crossref)
    assert crossref.asked == []
    # no Crossref given and none on the DBLP client: no lookup at all
    out = await bibtex_for(MODEL_CARDS, "k", FakeDblp())
    assert "eprint = {1810.03993}" in out


def test_a_jmlr_proceedings_paper_is_inproceedings_not_a_journal_article():
    # DBLP files AISTATS 2010 under journals/jmlr; the record has no volume
    glorot = Paper(
        title="Understanding the difficulty of training deep feedforward neural networks",
        authors=["Xavier Glorot", "Yoshua Bengio"],
        year=2010,
        venue="JMLR",
        venue_kind="journal",
        dblp_key="journals/jmlr/GlorotB10",
        pages="249-256",
        source="index",
    )
    out = bibtex_from_index(
        glorot,
        "glorot2010understanding",
        "Journal of Machine Learning Research",
        "JMLR",
    )
    assert out.startswith("@inproceedings{glorot2010understanding,")
    assert "booktitle = {JMLR Workshop and Conference Proceedings}" in out
    assert "pages = {249--256}" in out and "journal" not in out
    # a JMLR article (it has a volume) stays an article
    article = glorot.model_copy(
        update={"volume": "13", "dblp_key": "journals/jmlr/X12"}
    )
    out = bibtex_from_index(article, "k", "Journal of Machine Learning Research")
    assert out.startswith("@article{k,") and "volume = {13}" in out


def test_junk_authors_are_never_written_and_never_make_the_key():
    # the arXiv listing "Qwen: An Yang, Baosong Yang, ..."
    qwen = Paper(
        title="Qwen2.5 Technical Report",
        authors=["Qwen", ":", "An Yang", "Baosong Yang"],
        year=2024,
        venue_kind="preprint",
        arxiv_id="2412.15115",
        dblp_key="arxiv:2412.15115",
        source="index",
    )
    out = bibtex_from_index(qwen, "k", None)
    assert "author = {An Yang and Baosong Yang}," in out
    assert make_cite_key(qwen, set()) == "yang2024qwen2"
    # a team stays one braced author
    gemma = qwen.model_copy(update={"authors": ["Gemma Team", "Thomas Mesnard"]})
    assert "author = {{Gemma Team} and Thomas Mesnard}," in bibtex_from_index(
        gemma, "k", None
    )


def _v(title, authors, year, **kw):
    return Paper(title=title, authors=authors, year=year, **kw)


JAIN = ["Kamal Jain", "Vijay V. Vazirani"]
ARYA = ["Vijay Arya", "Naveen Garg", "Rohit Khandekar", "Adam Meyerson"]


def test_versions_of_one_work():
    from citescout.pipeline.bibtex import versions_of_one_work as same

    han_nips = _v(
        "Learning both Weights and Connections for Efficient Neural Network",
        ["Song Han", "Jeff Pool", "John Tran", "William J. Dally"],
        2015,
        venue_kind="conference",
    )
    han_arxiv = _v(
        "Learning both Weights and Connections for Efficient Neural Networks",
        ["Han", "Pool", "Tran", "Dally"],
        2015,
        venue_kind="preprint",
        arxiv_id="1506.02626",
    )
    assert same(han_nips, han_arxiv) and same(han_arxiv, han_nips)
    focs = _v(
        "Primal-Dual Approximation Algorithms for Metric Facility Location and "
        "k-Median Problems",
        JAIN,
        1999,
    )
    jacm = _v(
        "Approximation algorithms for metric facility location and k-Median problems "
        "using the primal-dual schema and Lagrangian relaxation",
        JAIN,
        2001,
    )
    assert same(focs, jacm)  # the journal version's longer title
    stoc = _v(
        "Local search heuristic for k-median and facility location problems", ARYA, 2001
    )
    sicomp = _v(
        "Local Search Heuristics for k-Median and Facility Location Problems",
        ARYA,
        2004,
    )
    assert same(stoc, sicomp)
    vazirani = _v(
        "Primal-Dual Schema Based Approximation Algorithms (Abstract)",
        ["Vijay V. Vazirani"],
        1995,
    )
    assert not same(vazirani, focs) and not same(vazirani, jacm)
    # another version number is another work
    llama = _v(
        "LLaMA: Open and Efficient Foundation Language Models", ["Touvron"], 2023
    )
    llama2 = _v(
        "Llama 2: Open Foundation and Fine-Tuned Chat Models", ["Touvron"], 2023
    )
    assert not same(llama, llama2)
    assert not same(
        _v("Qwen2 Technical Report", ["An Yang"], 2024),
        _v("Qwen2.5 Technical Report", ["An Yang"], 2024),
    )
    # one DOI or one arXiv id: one work, whatever the titles say
    assert same(
        _v("A", ["X Y"], 2019, doi="10.1/a"), _v("B", ["Z W"], 2020, doi="10.1/A")
    )
    assert same(_v("A", [], 2019, arxiv_id="1.2"), _v("B", [], 2021, arxiv_id="1.2"))
    # too far apart, or other people
    assert not same(_v(stoc.title, ARYA, 2001), _v(sicomp.title, ARYA, 2007))
    assert not same(stoc, sicomp.model_copy(update={"authors": ["Ann Lee", "Bob Ray"]}))
    # without authors on one side: the same words within a year only
    bare = sicomp.model_copy(update={"authors": [], "year": 2004})
    assert same(bare, sicomp.model_copy(update={"year": 2005}))
    assert same(bare, stoc.model_copy(update={"year": 2004}))  # a plural "s" aside
    assert not same(bare, stoc)  # three years apart
    assert not same(jacm.model_copy(update={"authors": []}), focs)


# A title or a name with a character pdflatex cannot print stopped the user's build
# ("Unicode character ∆ (U+2206) not set up for use with LaTeX").
TRICKY = "SineNet∆: α-Fair ≤ 2× faster, x⁴ and H₂O, «quoted», Đorđe, 中文"


def test_characters_pdflatex_cannot_print_are_written_as_latex():
    from citescout.pipeline.bibtex import page_bibtex, tex_unicode

    out = tex_unicode(TRICKY)
    assert out.startswith(
        "SineNet{\\ensuremath{\\Delta}}: {\\ensuremath{\\alpha}}-Fair"
    )
    assert "{\\ensuremath{\\leq}} 2× faster" in out  # × is printable: kept
    assert "x{\\ensuremath{^{4}}} and H{\\ensuremath{_{2}}}O" in out
    assert "``quoted''" in out and "Dorde" in out and "Zhong Wen" in out
    # what pdflatex prints is kept as it is, and ASCII text is untouched
    assert tex_unicode("José Núñez, Łukasz – “x” → y") == "José Núñez, Łukasz – “x” → y"
    assert tex_unicode("100\\% \\& x") == "100\\% \\& x"
    entry = bibtex_from_index(
        Paper(title=TRICKY, authors=["Ωmega Wąs"], year=2025, venue="OSDI"), "k", "OSDI"
    )
    assert "∆" not in entry and "Ω" not in entry and "ą" not in entry
    assert "{\\ensuremath{\\Omega}}mega Was" in entry
    assert "{\\ensuremath{\\Delta}}" in page_bibtex(TRICKY, "https://example.org", "k")


MATH_TITLE = "Self-attention Does Not Need $O(n^2)$ Memory"


def test_inline_math_of_a_record_stays_math_and_a_stray_caret_is_escaped():
    # the title as DBLP and arXiv give it; "\\$O(n^2)\\$" stopped the build
    from citescout.pipeline.bibtex import _escape

    assert _escape(MATH_TITLE) == MATH_TITLE
    assert _escape("$k$-means at scale") == "$k$-means at scale"
    assert (
        _escape("From $5 to $10: cheap clusters")
        == "From \\$5 to \\$10: cheap clusters"
    )
    assert _escape("Costs $5-$10") == "Costs \\$5-\\$10"
    assert _escape("x^2 & y_1") == "x\\textasciicircum{}2 \\& y\\_1"
    assert _escape("$α$-fair") == "${\\ensuremath{\\alpha}}$-fair"


def test_converted_characters_compile_with_pdflatex(tmp_path):
    import shutil
    import subprocess

    import pytest

    from citescout.pipeline.bibtex import _escape, tex_unicode

    if not shutil.which("pdflatex"):
        pytest.skip("pdflatex is not installed")
    (tmp_path / "t.tex").write_text(
        "\\documentclass{article}\\begin{document}\n"
        + tex_unicode(TRICKY + " Ąą Ŋŋ ſ ϑ ϕ ς ∑∏√∂∀∃⟨⟩ℓ")
        + "\n\n"
        + " ".join(_escape(t) for t in (MATH_TITLE, "$α$-fair", "x^2 & y_1 $5 to $10"))
        + "\n\\end{document}\n",
        encoding="utf-8",
    )
    run = subprocess.run(
        [
            "pdflatex",
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-no-shell-escape",
            "t.tex",
        ],
        cwd=tmp_path,
        capture_output=True,
        timeout=120,
        check=False,
    )
    assert run.returncode == 0, run.stdout.decode(errors="replace")[-800:]
