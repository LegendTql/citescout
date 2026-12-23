import sys

import pytest
from fakes import FakeEmbedder, FakeLLM, FakeRecords, FakeReranker, quoting_judge
from test_local_pipeline import analysis_llm

from citescout.config import Settings
from citescout.evaluation.latex import all_sentences
from citescout.models import Paper
from citescout.pipeline.claims import _ClaimItem, _ClaimsResponse
from citescout.pipeline.run import Deps, PaidClaimsCapError
from citescout.scan import scan_paper

TEX = r"""\documentclass{article}
\begin{document}
\section{Intro}
Page replacement caching policies decide which pages stay in memory \cite{pr}.

Garbage collection latency matters a lot for interactive services.
We also cite a missing entry in this long sentence \cite{ghost}.
\bibliography{refs}
\end{document}
"""
BIB = """@inproceedings{pr,
  author = {Ann Author and Bob B},
  title = {page replacement caching},
  booktitle = {SOSP},
  year = {2021},
}
"""
CLAIM_TEXT = "Garbage collection latency matters a lot for interactive services"


def files(tex=TEX, bib=BIB):
    return {"main.tex": tex, "refs.bib": bib}


def make_deps(index, claims=(CLAIM_TEXT,)):
    base = analysis_llm()

    def handler(system, user, schema):
        if schema is _ClaimsResponse:
            return _ClaimsResponse(
                claims=[_ClaimItem(text=c, kind="topic") for c in claims]
            )
        return base.handler(system, user, schema)

    rec = FakeRecords([])
    return Deps(
        sources=[],
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=FakeLLM(handler),
        judge_llm=quoting_judge(),
        embedder=FakeEmbedder(),
        index=index,
        reranker=FakeReranker(),
    )


def test_all_sentences_have_lines():
    s = all_sentences(TEX)
    assert [(x.line, x.keys) for x in s] == [(4, ["pr"]), (6, []), (7, ["ghost"])]
    assert s[0].section == "intro"


async def test_audit_ok_and_mismatch(tiny_index):
    bad = files(bib=BIB.replace("2021", "2022"))
    rep = await scan_paper(bad, make_deps(tiny_index), Settings(), audit=True)
    cite = next(i for i in rep.items if i.line == 4).cites[0]
    assert cite.status == "metadata_mismatch"  # bib says 2022, index has 2020
    assert "year" in cite.mismatches and "title" not in cite.mismatches
    assert cite.matched.index_id == 1
    assert cite.support == "supports"
    ok = await scan_paper(
        files(bib=BIB.replace("2021", "2020")),
        make_deps(tiny_index),
        Settings(),
    )
    assert next(i for i in ok.items if i.line == 4).cites[0].status == "exists"


async def test_audit_missing_bib_key(tiny_index):
    rep = await scan_paper(files(), make_deps(tiny_index), Settings())
    cite = next(i for i in rep.items if i.line == 7).cites[0]
    assert cite.key == "ghost" and cite.status == "unresolved_key"
    assert cite.matched is None and cite.support == "skipped"


async def test_audit_not_found_and_no_abstract(tiny_index):
    bib = BIB.replace("page replacement caching", "A Totally Unknown Paper Title")
    rep = await scan_paper(files(bib=bib), make_deps(tiny_index), Settings())
    assert next(i for i in rep.items if i.line == 4).cites[0].status == "not_found"
    rec = FakeRecords([])
    deps = make_deps(tiny_index)
    paper = Paper(
        title="A Totally Unknown Paper Title", year=2021, authors=["Ann Author"]
    )

    async def search_title(title, limit=3):
        return [paper]

    rec.search_title = search_title
    deps.crossref = rec
    rep = await scan_paper(files(bib=bib), deps, Settings())
    cite = next(i for i in rep.items if i.line == 4).cites[0]
    assert cite.status == "exists" and cite.support == "no_abstract"
    assert not any("Totally Unknown" in c[1] for c in deps.judge_llm.calls)


async def test_scan_suggests_for_uncited_claims(tiny_index):
    rep = await scan_paper(files(), make_deps(tiny_index), Settings(), audit=False)
    assert rep.planned_claims == 1 and rep.skipped_claims == 0
    assert rep.tokens > 0
    (it,) = rep.items
    assert it.line == 6 and it.needs_citation and not it.cites
    assert it.suggestions
    assert all(r.paper.source in ("index", "external") for r in it.suggestions)


async def test_scan_stops_at_max_claims(tiny_index):
    claims = (CLAIM_TEXT, "We also cite a missing entry in this long sentence")
    rep = await scan_paper(
        files(tex=TEX.replace(r" \cite{ghost}", "")),
        make_deps(tiny_index, claims),
        Settings(),
        max_claims=1,
        audit=False,
    )
    assert rep.planned_claims == 2 and rep.skipped_claims == 1
    assert len(rep.items) == 1


async def test_paid_cap_raises_before_search(tiny_index):
    s = Settings(max_paid_claims=1)  # default endpoints are DeepSeek: paid
    deps = make_deps(tiny_index, (CLAIM_TEXT, "We also cite a missing entry"))
    with pytest.raises(PaidClaimsCapError):
        await scan_paper(files(tex=TEX.replace(r" \cite{ghost}", "")), deps, s)
    assert all(c[2] is _ClaimsResponse for c in deps.fast_llm.calls)
    assert not any("Totally Unknown" in c[1] for c in deps.judge_llm.calls)


def test_scan_imports_without_index_deps():
    import subprocess

    code = "import sys, citescout.scan;assert not {'numpy','faiss'} & set(sys.modules)"
    subprocess.run([sys.executable, "-c", code], check=True)


# --- fix round 1 ---------------------------------------------------------------

from citescout.scan import _mismatches, plan_scan, run_scan
from citescout.sources.base import SourceError


def _paper(**kw):
    base = {"title": "T", "authors": ["Ann van der Berg"], "year": 2023, "venue": "V"}
    return Paper(**{**base, **kw})


async def test_plan_scan_makes_no_llm_calls(tiny_index):
    deps = make_deps(tiny_index)
    plan = await plan_scan(files(), deps, Settings())
    assert not deps.fast_llm.calls and not deps.judge_llm.calls
    assert len(plan.chunks) == 1 and plan.audit_judgements == 2
    assert plan.llm_calls_upper_bound(max_audit=100, max_claims=50) == 1 + 2 + 50
    assert plan.llm_calls_upper_bound(max_audit=1, max_claims=3) == 1 + 1 + 3


async def test_run_scan_cap_raised_before_any_call(tiny_index):
    deps = make_deps(tiny_index)
    plan = await plan_scan(files(), deps, Settings(max_paid_claims=5))
    with pytest.raises(PaidClaimsCapError):
        await run_scan(plan, deps, Settings(max_paid_claims=5), max_claims=10)
    assert not deps.fast_llm.calls and not deps.judge_llm.calls


async def test_max_audit_respected(tiny_index):
    tex = TEX.replace("\\cite{ghost}", "\\cite{pr}")
    deps = make_deps(tiny_index)
    plan = await plan_scan(files(tex=tex), deps, Settings())
    rep = await run_scan(plan, deps, Settings(), max_audit=1, max_claims=0)
    cites = [c for i in rep.items for c in i.cites]
    assert sorted(c.support for c in cites) == ["skipped", "supports"]
    assert rep.skipped_audits == 1


async def test_unverified_and_lookup_failed_are_not_not_found(tiny_index):
    bib = BIB.replace("page replacement caching", "A Totally Unknown Paper Title")
    deps = make_deps(tiny_index)

    async def boom(title, limit=3):
        raise SourceError("crossref", 500)

    deps.crossref.search_title = boom
    rep = await scan_paper(files(bib=bib), deps, Settings(), max_claims=0)
    cite = next(i for i in rep.items if i.line == 4).cites[0]
    assert cite.status == "unverified" and cite.notes == ["lookup failed: crossref"]


def test_mismatch_false_positives():
    e = {"title": "T", "year": "2023", "author": "van der Berg, Ann", "venue": "OSDI"}
    m, notes = _mismatches(e, _paper(venue="USENIX Symposium on Operating Systems"))
    assert m == [] and any(n.startswith("venue differs") for n in notes)
    e["year"] = "2022"
    e["venue"] = "arXiv preprint"
    assert _mismatches(e, _paper(year=2025))[0] == []  # bib is a preprint
    e = {"title": "T", "year": "2020", "author": "Smith J", "venue": ""}
    assert _mismatches(e, _paper(year=2020, authors=["John Smith"]))[0] == []
    e["author"] = "Ann van der Berg and others"
    assert _mismatches(e, _paper(year=2021))[0] == []  # 1 year apart
    assert _mismatches(e, _paper(year=2023))[0] == ["year"]
    e["author"] = "Jones, Bob"
    assert _mismatches(e, _paper(year=2020))[0] == ["author"]
    e = {"title": "T: sub", "year": "2020", "author": "", "venue": ""}
    m, notes = _mismatches(e, _paper(title="T", year=2020))
    assert m == []


async def test_unmapped_claim_dropped_and_counted(tiny_index):
    deps = make_deps(tiny_index, ("Something the paper never said at all",))
    extra = " Another quite unrelated statement about completely different topics follows here."
    tex = TEX.replace("services.", "services." + extra)
    rep = await scan_paper(files(tex=tex), deps, Settings(), audit=False)
    assert rep.unmapped_claims == 1 and rep.planned_claims == 0 and not rep.items


# --- final review W2: the audit shows what it found ---------------------------

from citescout.scan import AuditResult, ScanItem, ScanPlan, ScanReport
from citescout.scan_report import render_markdown, to_json


async def test_doi_pointing_to_a_different_paper_is_a_mismatch(tiny_index):
    # 10.1/b is the external work "Belady OPT", not the bib's title
    bib = BIB.replace("year = {2021},", "year = {2020},\n  doi = {10.1/B},")
    deps = make_deps(tiny_index)
    rep = await scan_paper(files(bib=bib), deps, Settings(), max_claims=0)
    cite = next(i for i in rep.items if i.line == 4).cites[0]
    assert cite.status == "metadata_mismatch"
    assert cite.mismatches == ["title (DOI points to a different paper: 'Belady OPT')"]
    assert cite.support == "skipped"  # the wrong paper is not judged
    plan = await plan_scan(files(bib=bib), deps, Settings())
    md = render_markdown(rep, plan)
    assert "main.tex:4" in md and "DOI points to a different paper" in md


def _report(*cites: AuditResult) -> tuple[ScanReport, ScanPlan]:
    items = [
        ScanItem(line=n, section="intro", sentence=f"sentence {n}", cites=[c])
        for n, c in enumerate(cites, start=1)
    ]
    return ScanReport(items=items), ScanPlan([], {}, [], [])


def test_support_no_and_partial_are_listed_supports_is_not():
    rep, plan = _report(
        AuditResult(key="a", status="exists", support="no"),
        AuditResult(key="b", status="exists", support="partial"),
        AuditResult(key="c", status="exists", support="supports"),
    )
    md = render_markdown(rep, plan)
    assert "**Line 1:**" in md and "**Line 2:**" in md and "**Line 3:**" not in md
    assert (
        "⚠ support: no — the cited paper's abstract does not support this sentence"
        in md
    )
    assert "◐ support: partial" in md
    assert "1 sentence(s) with only verified citations not listed" in md
    assert "✅ exists" in md and "✅ ok" not in md
    assert "Support: 1 supports, 1 partial, 1 no" in md
    summary = to_json(rep, plan)["summary"]
    assert summary["exists"] == 3 and "ok" not in summary
    assert summary["support"] == {"supports": 1, "partial": 1, "no": 1}


# --- final review W3: scan cost honesty ----------------------------------------

TWO_SECTIONS = r"""\documentclass{article}
\begin{document}
\section{Intro}
Garbage collection latency matters a lot for interactive services.
\section{Design}
Flash storage wear limits the lifetime of solid state drives.
\end{document}
"""
FLASH_TEXT = "Flash storage wear limits the lifetime of solid state drives"


def _echo_deps(index):
    """Claim detection returns the known claims that occur in the chunk."""
    deps = make_deps(index)
    base = deps.fast_llm.handler

    def handler(system, user, schema):
        if schema is _ClaimsResponse:
            return _ClaimsResponse(
                claims=[
                    _ClaimItem(text=c, kind="topic")
                    for c in (CLAIM_TEXT, FLASH_TEXT)
                    if c in user
                ]
            )
        return base(system, user, schema)

    deps.fast_llm = FakeLLM(handler)
    return deps


def _detections(deps):
    return sum(1 for c in deps.fast_llm.calls if c[2] is _ClaimsResponse)


async def test_max_claims_zero_makes_no_detection_call(tiny_index):
    deps = make_deps(tiny_index)
    plan = await plan_scan(files(), deps, Settings())
    assert plan.llm_calls_upper_bound(max_audit=100, max_claims=0) == 2
    rep = await run_scan(plan, deps, Settings(), max_claims=0)
    assert _detections(deps) == 0
    assert rep.planned_claims == 0 and rep.detection_chunks_skipped == 1


async def test_detection_stops_once_max_claims_are_mapped(tiny_index):
    deps = _echo_deps(tiny_index)
    plan = await plan_scan(files(tex=TWO_SECTIONS), deps, Settings())
    assert plan.detection_chunks == 2
    rep = await run_scan(plan, deps, Settings(), max_claims=1)
    assert _detections(deps) == 1
    assert rep.detection_chunks_skipped == 1
    assert rep.planned_claims == 1 and rep.skipped_claims == 0
    full = _echo_deps(tiny_index)
    rep = await run_scan(plan, full, Settings(), max_claims=2)
    assert _detections(full) == 2 and rep.detection_chunks_skipped == 0


async def test_estimate_tokens_and_dollars(tiny_index):
    from citescout.scan import estimate_text

    plan = await plan_scan(files(), make_deps(tiny_index), Settings())
    # 1 detection chunk, 2 audits
    assert plan.estimate_tokens(max_audit=50, max_claims=20) == (
        20 * 25_000 + 2 * 1_500 + 1 * 2_000
    )
    assert plan.estimate_tokens(max_audit=1, max_claims=2, mode="agent") == (
        2 * 35_000 + 1 * 1_500 + 2_000
    )
    assert plan.estimate_tokens(max_audit=50, max_claims=0) == 2 * 1_500
    # 0.8M x (0.85 x $0.30 + 0.15 x $1.20) per million = $0.35
    text = estimate_text(800_000, Settings())
    assert text == "estimated ~0.8M tokens (≈ $0.35); actual use may differ"
    assert estimate_text(28_000, Settings()).startswith("estimated ~28k tokens")


def test_scan_defaults_fit_the_default_paid_cap():
    import inspect

    from citescout.scan import run_scan as rs
    from citescout.scan import scan_paper as sp

    for fn in (rs, sp):
        ps = inspect.signature(fn).parameters
        assert ps["max_claims"].default == 20 and ps["max_audit"].default == 50


SECTIONED = r"""\documentclass{article}
\title{Zorp}
\begin{document}
\begin{abstract}We present a new system for storing logs at scale.\end{abstract}
\section{Introduction}
Logs are produced by every service in a modern data center.
\section{Background and Related Work}
\subsection{Compression}
General purpose compressors exploit local redundancy in the data.
\section{Design}
Our design keeps a fingerprint for every tensor it stores.
\end{document}
"""


async def test_plan_scan_keeps_only_the_chosen_sections_and_never_the_abstract():
    from citescout.scan import resolve_sections

    files = {"main.tex": SECTIONED}
    deps = make_deps(None)
    plan = await plan_scan(files, deps, Settings(), sections=["Introduction", "backgr"])
    assert [s.top for s in plan.sentences] == [
        "introduction",
        "background and related work",
    ]
    assert any(
        n.startswith("sections scanned: background and related work, introduction")
        for n in plan.notes
    )
    whole = await plan_scan(files, deps, Settings())
    assert any(s.abstract for s in whole.sentences)  # read, but never a candidate
    assert not any(whole.sentences[i].abstract for chunk in whole.chunks for i in chunk)
    tops = [s.top for s in whole.sentences]
    assert resolve_sections(tops, ["DESIGN"]) == {"design"}
    with pytest.raises(
        ValueError,
        match="is not a section of the paper; its sections: introduction, background",
    ):
        resolve_sections(tops, ["Evaluation"])
    with pytest.raises(ValueError, match="matches several"):
        resolve_sections(["design", "design goals"], ["des"])


CLOSING = r"""\documentclass{article}
\title{Zorp}
\begin{document}
\section{Introduction}
Logs are produced by every service in a modern data center.
\section{Related Work}
Prior systems compress logs with general purpose compressors.
\begin{acks}
We thank the reviewers for their very helpful comments.
\end{acks}
\section{Conclusions and Future Work}
We presented a system that stores logs compactly at scale.
\section*{Acknowledgements}
This work was supported by a generous grant from somebody.
\end{document}
"""


async def test_the_conclusion_and_acknowledgments_are_never_candidates(tiny_index):
    from citescout.scan import CLOSING_NOTE, is_closing_section

    plan = await plan_scan({"main.tex": CLOSING}, make_deps(tiny_index), Settings())
    tops = [s.top for s in plan.sentences]
    assert tops == [
        "introduction",
        "related work",
        "acknowledgments",
        "conclusions and future work",
        "acknowledgements",
    ]
    cand = [plan.sentences[i].top for chunk in plan.chunks for i in chunk]
    assert cand == ["introduction", "related work"]
    assert CLOSING_NOTE in plan.notes
    assert is_closing_section("Concluding Remarks") and is_closing_section(
        "Acknowledgment"
    )
    assert not is_closing_section(
        "Conclusive evidence in practice".replace("Conclu", "Evaluation: conclu")
    )
    assert not is_closing_section("Design") and not is_closing_section("")


FLOATS = r"""\documentclass{article}
\title{Zorp}
\begin{document}
\section{Design}
Our design uses fingerprints for every tensor it stores.
\begin{figure}
\begin{tikzpicture}
\draw (a.north) ++ (0,1.2em) node[anchor=south east] (t) {the pairing decision is made here};
\end{tikzpicture}
\caption{The design scope of the system is shown here~\cite{capt}.}
\end{figure}
\begin{table}\caption{Storage size per method in bytes.}
\begin{tabular}{lcc} Method & Tensors & Size of all data \\ ZipNN~\cite{zipnn} & 741 & 16 B \end{tabular}
\end{table}
\begin{algorithm}\begin{algorithmic}
\State Initialize all bits to zero for each position.
\end{algorithmic}\end{algorithm}
Text after the floats continues as usual\footnote{A footnote with real prose in it.} and ends here.
\end{document}
"""


async def test_captions_and_tables_are_candidates_drawings_and_pseudocode_never(
    tiny_index,
):
    # a caption or a table may cite the names of what it shows (the analysis keeps
    # only those); drawings and pseudo-code never carry a citation
    from citescout.scan import NONPROSE_NOTE

    plan = await plan_scan(
        {"main.tex": FLOATS}, make_deps(tiny_index), Settings(), suggest_cited=True
    )
    parts = [(s.part, s.keys) for s in plan.sentences]
    assert ("caption", ["capt"]) in parts and (
        "table",
        ["zipnn"],
    ) in parts  # still read
    assert {p for p, _ in parts} == {"", "drawing", "caption", "table", "algorithm"}
    cand = [plan.sentences[i] for chunk in plan.chunks for i in chunk]
    assert cand and {s.part for s in cand} == {"", "caption", "table"}
    assert [s.text[:20] for s in cand if not s.part] == [
        "Our design uses fing",
        "A footnote with real",
        "Text after the float",
    ]
    assert NONPROSE_NOTE in plan.notes
    # the existing citations in a caption and a table are still audited
    assert sorted(k for _, k in plan.occurrences) == ["capt", "zipnn"]
