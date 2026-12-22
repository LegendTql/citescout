from fakes import FakeEmbedder, FakeLLM, FakeRecords, FakeReranker, quoting_judge

from citescout.evaluation.latex import parse_bib
from citescout.pipeline.run import Deps
from citescout.scan import (
    AuditResult,
    ScanItem,
    ScanPlan,
    ScanReport,
    _audit_key,
    is_non_paper,
)
from citescout.scan_report import render_markdown, to_json

BIB = r"""
@misc{fastertransformer, title={FasterTransformer},
  howpublished={\url{https://github.com/NVIDIA/FasterTransformer}}}
@misc{vllmarx, title={Some Thing}, eprint={2309.06180}}
@misc{withdoi, title={Some Thing}, doi={10.1/x}}
@misc{arxurl, title={Some Thing}, url={https://arxiv.org/abs/2309.06180}}
@misc{arxnote, title={Some Thing}, note={arXiv preprint 2309.06180}}
@misc{orurl, title={Some Thing}, url={https://openreview.net/forum?id=abc}}
@article{art, title={A Paper}, journal={J}, year={2020}}
"""


class Boom(FakeRecords):
    async def fetch(self, *a, **k):
        raise AssertionError("resolver must not be called")

    async def search(self, *a, **k):
        raise AssertionError("resolver must not be called")


def _deps(index=None):
    rec = Boom([])
    return Deps(
        sources=[],
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=FakeLLM(lambda s, u, sc: None),
        judge_llm=quoting_judge(),
        embedder=FakeEmbedder(),
        index=index,
        reranker=FakeReranker(),
    )


def test_parse_bib_keeps_type_url_howpublished():
    e = parse_bib(BIB)["fastertransformer"]
    assert e["type"] == "misc"
    assert e["howpublished"] == "https://github.com/NVIDIA/FasterTransformer"
    assert e["url"] == ""


async def test_misc_software_entry_not_checked():
    entries = parse_bib(BIB)
    r = await _audit_key("fastertransformer", entries, _deps())
    assert r.status == "not_a_paper" and r.matched is None


def test_misc_with_eprint_or_doi_is_checked():
    e = parse_bib(BIB)
    for k in ("vllmarx", "withdoi", "arxurl"):
        assert not is_non_paper(e[k]), k
    assert is_non_paper(e["fastertransformer"])


def test_misc_with_arxiv_note_is_checked():
    e = parse_bib(BIB)["arxnote"]
    assert e["note"] == "arXiv preprint 2309.06180"
    assert not is_non_paper(e)


def test_misc_with_openreview_url_is_checked():
    assert not is_non_paper(parse_bib(BIB)["orurl"])


def test_article_is_never_non_paper():
    e = parse_bib(BIB)
    assert not is_non_paper(e["art"])
    assert not is_non_paper({"title": "X"})  # .bbl entry, no type


def test_report_counts_not_a_paper_separately():
    items = [
        ScanItem(
            line=1,
            section="s",
            sentence="x",
            cites=[
                AuditResult(key="a", status="not_a_paper"),
                AuditResult(key="b", status="exists"),
                AuditResult(key="c", status="not_found"),
            ],
        )
    ]
    rep, plan = ScanReport(items=items), ScanPlan([], {}, [], [])
    md = render_markdown(rep, plan)
    assert "not a paper (website/software); not checked" in md
    assert "1 not papers" in md and "1 flagged" in md and "1 exist" in md
    s = to_json(rep, plan)["summary"]
    assert s["not_a_paper"] == 1 and s["flagged"] == 1 and s["exists"] == 1
    assert s["keys_by_status"] == {"not_a_paper": 1, "exists": 1, "not_found": 1}
