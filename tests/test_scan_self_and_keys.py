from test_scan import CLAIM_TEXT, files, make_deps

from citescout.config import Settings
from citescout.evaluation.latex import document_title
from citescout.index.db import title_key
from citescout.models import (
    ClaimResult,
    ClaimTrace,
    Paper,
    Recommendation,
    ScoreBreakdown,
)
from citescout.scan import plan_scan, run_scan
from citescout.scan_report import render_markdown, to_json

TITLE = "A Study of Garbage Collection"
TEX = rf"""\documentclass{{article}}
\title[short]{{A Study of \\ Garbage {{Collection}}}}
\begin{{document}}
\section{{Intro}}
{CLAIM_TEXT}.
\end{{document}}
"""


def test_document_title_parsing():
    assert document_title(TEX) == TITLE
    assert document_title(r"\title{Plain}") == "Plain"
    assert document_title("no title here") is None


def _rec(title, doi=None, key="sug2020"):
    score = ScoreBreakdown(
        recency=0, venue_kind=0, ccf_tier=0, citations=0, local_citations=0, total=0
    )
    return Recommendation(
        paper=Paper(title=title, doi=doi),
        cite_key=key,
        bibtex=f"@article{{{key}, title={{{title}}}}}",
        verdict="supports",
        reason="r",
        evidence="e",
        depth="abstract",
        score=score,
    )


def _fake(monkeypatch, recs, seen=None):
    async def fake(claim, deps, settings, published_before=None, **kw):
        if seen is not None:
            seen.append(kw)
        return ClaimResult(
            claim=claim, recommendations=recs, cite_command="\\cite", trace=ClaimTrace()
        )

    monkeypatch.setattr("citescout.pipeline.local.find_for_claim_local", fake)


async def test_scan_excludes_own_paper(tiny_index, monkeypatch):
    seen: list[dict] = []
    _fake(monkeypatch, [], seen)
    deps = make_deps(tiny_index)
    plan = await plan_scan(files(tex=TEX), deps, Settings())
    assert plan.self_title == TITLE
    assert title_key(TITLE) in plan.exclude_keys
    await run_scan(plan, deps, Settings())
    assert seen and title_key(TITLE) in seen[0]["exclude_keys"]
    assert "exclude" in seen[0]


async def _scan_with_bib(tiny_index, monkeypatch, bib, rec):
    _fake(monkeypatch, [rec])
    deps = make_deps(tiny_index)
    plan = await plan_scan(files(tex=TEX, bib=bib), deps, Settings())
    return plan, await run_scan(plan, deps, Settings())


def _suggested(rep):
    return [r for it in rep.items for r in it.suggestions]


async def test_suggestion_mapped_to_existing_key_by_doi(tiny_index, monkeypatch):
    bib = "@article{zeta, title={Other words}, doi={10.1/ABC}, year={2020}}\n"
    _plan, rep = await _scan_with_bib(
        tiny_index, monkeypatch, bib, _rec("Something", doi="10.1/abc")
    )
    (it,) = [i for i in rep.items if i.suggestions]
    assert it.bib_keys == {"sug2020": "zeta"}


async def test_suggestion_mapped_by_exact_title(tiny_index, monkeypatch):
    bib = "@article{b, title={Zed: Systems}, year={2020}}\n@article{a, title={zed systems}}\n"
    _plan, rep = await _scan_with_bib(tiny_index, monkeypatch, bib, _rec("Zed Systems"))
    (it,) = [i for i in rep.items if i.suggestions]
    assert it.bib_keys == {"sug2020": "a"}  # first in sorted key order


async def test_mapped_suggestion_not_in_bibtex_appendix(tiny_index, monkeypatch):
    bib = "@article{zeta, title={Zed Systems}}\n"
    plan, rep = await _scan_with_bib(tiny_index, monkeypatch, bib, _rec("Zed Systems"))
    md = render_markdown(rep, plan)
    assert "\\cite{zeta}" in md and "already in your .bib" in md
    assert "sug2020" not in md
    assert "## BibTeX" not in md
    assert to_json(rep, plan)["bibtex"] == []
    assert to_json(rep, plan)["items"][0]["bib_keys"] == {"sug2020": "zeta"}


async def test_unmapped_suggestion_unchanged(tiny_index, monkeypatch):
    plan, rep = await _scan_with_bib(tiny_index, monkeypatch, "", _rec("Brand New"))
    md = render_markdown(rep, plan)
    assert "\\cite{sug2020}" in md and "## BibTeX" in md
    assert "already in your .bib" not in md


async def test_scan_excludes_own_paper_when_the_title_uses_a_macro(tiny_index):
    # "\sys: ..." must be read as "Zorp: ..." or the paper's own preprint is suggested
    tex = TEX.replace(
        "\\title[short]{A Study of \\\\ Garbage {Collection}}",
        "\\newcommand{\\topic}{Garbage Collection}\n\\title{A Study of \\topic}",
    )
    assert "\\topic}" in tex
    plan = await plan_scan(files(tex=tex), make_deps(tiny_index), Settings())
    assert plan.self_title == TITLE
    assert title_key(TITLE) in plan.exclude_keys
