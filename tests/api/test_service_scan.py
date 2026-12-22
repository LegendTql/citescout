import pytest
from test_scan import CLAIM_TEXT, files, make_deps

from citescout import scan as scan_mod
from citescout.api.schema import ScanRequest
from citescout.api.service import run_scan
from citescout.config import Settings
from citescout.pipeline.run import PaidClaimsCapError

REQ = ScanRequest(project_id="p", max_claims=5, max_audit=7)


async def test_progress_order_and_result(tiny_index):
    seen = []
    r = await run_scan(
        files(),
        None,
        REQ,
        make_deps(tiny_index),
        Settings(),
        on_progress=lambda *a: seen.append(a),
    )
    assert seen[0] == ("plan", 1, 1)
    assert seen[1:3] == [("scan", 0, 1), ("scan", 1, 1)]
    assert r.schema_version == "1" and r.summary["missing_citation"] >= 0


async def test_progress_none_works(tiny_index):
    r = await run_scan(files(), "main.tex", REQ, make_deps(tiny_index), Settings())
    assert r.cost.seconds >= 0


async def test_no_index_forces_max_claims_zero(tiny_index, monkeypatch):
    asked = {}
    orig = scan_mod.run_scan

    async def spy(plan, deps, settings, **kw):
        asked.update(kw)
        return await orig(plan, deps, settings, **kw)

    monkeypatch.setattr(scan_mod, "run_scan", spy)
    deps = make_deps(None, (CLAIM_TEXT,))
    r = await run_scan(files(), None, REQ, deps, Settings())
    assert asked["max_claims"] == 0 and asked["max_audit"] == 7
    assert r.summary["missing_citation"] == 0
    assert any("no local index" in n for n in r.notes)


async def test_paid_cap_propagates(tiny_index):
    deps = make_deps(tiny_index)
    with pytest.raises(PaidClaimsCapError):
        await run_scan(files(), None, REQ, deps, Settings(max_paid_claims=1))


TEX_ONE = r"""\documentclass{article}
\begin{document}
\input{sec/intro}
\input{sec/other}
\bibliography{refs}
\end{document}
"""
INTRO = (
    "Page replacement caching policies decide which pages stay in memory \\cite{pr}.\n"
)
OTHER = "We also cite a missing entry in this long sentence \\cite{ghost}.\n"


def multi_files():
    return {
        "main.tex": TEX_ONE,
        "sec/intro.tex": INTRO,
        "sec/other.tex": OTHER,
        "refs.bib": files()["refs.bib"],
    }


async def test_only_limits_sentences_and_audits(tiny_index):
    plan = await scan_mod.plan_scan(
        multi_files(),
        make_deps(tiny_index),
        Settings(),
        main="main.tex",
        only="other.tex",
    )
    assert {f for f, _ in plan.positions} == {"sec/other.tex"}
    assert [k for _, k in plan.occurrences] == ["ghost"]
    assert "pr" in plan.entries  # the .bib is still read


async def test_only_none_is_everything(tiny_index):
    plan = await scan_mod.plan_scan(
        multi_files(), make_deps(tiny_index), Settings(), main="main.tex"
    )
    assert {f for f, _ in plan.positions} >= {"sec/intro.tex", "sec/other.tex"}


async def test_only_exact_path_and_issues_in_that_file(tiny_index):
    req = ScanRequest(project_id="p", only="sec/intro.tex")
    r = await run_scan(
        multi_files(), "main.tex", req, make_deps(tiny_index), Settings()
    )
    assert r.issues == [] or {i.file for i in r.issues} == {"sec/intro.tex"}
    req = ScanRequest(project_id="p", only="sec/other.tex")
    r = await run_scan(
        multi_files(), "main.tex", req, make_deps(tiny_index), Settings()
    )
    assert any(i.kind == "cite_not_found" for i in r.issues)
    assert {i.file for i in r.issues} == {"sec/other.tex"}


def test_resolve_only():
    f = multi_files()
    assert scan_mod.resolve_only(f, "sec/intro.tex") == "sec/intro.tex"
    assert scan_mod.resolve_only(f, "intro.tex") == "sec/intro.tex"
    for bad in ("nope.tex", "refs.bib"):
        with pytest.raises(ValueError, match="main.tex"):
            scan_mod.resolve_only(f, bad)
    f["a/intro.tex"] = "x"
    with pytest.raises(ValueError, match="a/intro.tex"):
        scan_mod.resolve_only(f, "intro.tex")
