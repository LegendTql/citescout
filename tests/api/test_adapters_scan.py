from citescout.api.adapters import scan_result
from citescout.api.schema import ScanResult, json_schema
from citescout.models import Paper, Recommendation, ScoreBreakdown
from citescout.scan import AuditResult, ScanItem, ScanPlan, ScanReport

KINDS = [
    "missing_citation",
    "cite_not_found",
    "cite_metadata_mismatch",
    "cite_unsupported",
    "cite_unverified",
    "cite_not_a_paper",
]


COUNTERS = {
    "skipped_claims",
    "skipped_audits",
    "unmapped_claims",
    "detection_chunks_skipped",
    "author_supply_slots",
}


def rec(title, key):
    return Recommendation(
        paper=Paper(title=title, year=2020, venue="OSDI", authors=["A B"]),
        cite_key=key,
        bibtex=f"@article{{{key}}}",
        verdict="supports",
        reason="r",
        evidence="q",
        depth="abstract",
        score=ScoreBreakdown(
            recency=0, venue_kind=0, ccf_tier=0, citations=0, local_citations=0,
            total=0.5,
        ),
    )  # fmt: skip


def plan():
    return ScanPlan(sentences=[], entries={}, chunks=[], occurrences=[])


def test_issue_per_problem_cite():
    cites = [
        AuditResult(key="ok", status="exists", support="supports"),
        AuditResult(key="nf", status="not_found"),
        AuditResult(key="<unresolved key>", status="unresolved_key"),
        AuditResult(key="mm", status="metadata_mismatch", mismatches=["year"]),
        AuditResult(key="uv", status="unverified", notes=["crossref down"]),
        AuditResult(key="web", status="not_a_paper"),
        AuditResult(key="no", status="exists", support="no"),
    ]
    item = ScanItem(
        file="intro.tex", line=3, section="Intro", sentence="S.", cites=cites
    )
    r = scan_result(ScanReport(items=[item]), plan(), seconds=1.0)
    kinds = sorted(i.kind for i in r.issues)
    assert kinds == sorted(
        [
            "cite_not_found",
            "cite_not_found",
            "cite_metadata_mismatch",
            "cite_unverified",
            "cite_not_a_paper",
            "cite_unsupported",
        ]
    )
    assert r.summary["cite_ok"] == 1
    assert any(
        "key not in .bib" in d
        for i in r.issues
        if i.cite_key == "<unresolved key>"
        for d in i.details
    )
    assert any("year" in d for i in r.issues if i.cite_key == "mm" for d in i.details)
    assert r.cost.seconds == 1.0


def test_missing_citation_issue_has_slots():
    item = ScanItem(
        file="intro.tex",
        line=12,
        section="Intro",
        sentence="Caching matters.",
        needs_citation=True,
        suggestions=[rec("Paper One", "one"), rec("Paper Two", "two")],
        bib_keys={"one": "<mapped key>"},
    )
    r = scan_result(ScanReport(items=[item], tokens=7), plan(), seconds=0.5)
    (i,) = [x for x in r.issues if x.kind == "missing_citation"]
    assert len(i.slots) == 1 and len(i.slots[0].candidates) == 2
    assert i.slots[0].candidates[0].existing_bib_key == "<mapped key>"
    assert i.slots[0].candidates[1].existing_bib_key is None
    assert (i.file, i.line) == ("intro.tex", 12)
    assert i.cite_key is None
    assert r.cost.tokens == 7


def test_summary_has_every_kind_even_when_zero():
    r = scan_result(ScanReport(items=[]), plan(), seconds=0.0)
    assert r.issues == []
    assert set(r.summary) == set(KINDS) | {"cite_ok"} | COUNTERS
    assert all(v == 0 for v in r.summary.values())
    assert ScanResult.model_validate_json(r.model_dump_json()) == r


def test_plan_notes_and_schema():
    p = plan()
    p.notes = ["several main files"]
    r = scan_result(ScanReport(items=[]), p, seconds=0.0)
    assert r.notes == ["several main files"]
    d = json_schema()["$defs"]
    for n in ["ScanIssue", "ScanResult", "VerifyResult", "SearchResult"]:
        assert "issues" in d["ScanResult"]["required"] and n in d
    assert d["ScanRequest"]["required"] == ["project_id"]
    assert d["SearchRequest"]["required"] == ["query"]


def test_summary_carries_report_counters():
    rep = ScanReport(
        items=[],
        skipped_claims=1,
        skipped_audits=2,
        unmapped_claims=3,
        detection_chunks_skipped=4,
        author_supply_slots=5,
    )
    r = scan_result(rep, plan(), seconds=0.0)
    assert {k: r.summary[k] for k in COUNTERS} == {
        "skipped_claims": 1,
        "skipped_audits": 2,
        "unmapped_claims": 3,
        "detection_chunks_skipped": 4,
        "author_supply_slots": 5,
    }
