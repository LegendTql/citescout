from test_run import CLAIM, make_deps, mk

from citescout.config import Settings
from citescout.models import ClaimResult
from citescout.pipeline.run import find_for_claim
from citescout.render import to_bib, to_json, to_markdown


async def _result() -> ClaimResult:
    deps = make_deps([mk(1), mk(2)], [CLAIM.text])
    return await find_for_claim(CLAIM, deps, Settings(), this_year=2026)


async def test_to_bib_dedupes():
    res = await _result()
    bib = to_bib([res, res])
    assert bib.count("@") == len(res.recommendations)
    assert len(res.recommendations) >= 1


async def test_markdown_contains_evidence_and_depth():
    res = await _result()
    md = to_markdown([res])
    assert CLAIM.text in md
    assert res.cite_command in md
    assert "classify nodes well" in md
    assert "verified: abstract" in md
    assert "tokens:" in md and "degraded sources: none" in md
    assert "dropped by gate: 0" in md


async def test_json_roundtrip():
    import json

    data = json.loads(to_json([await _result()]))
    assert data[0]["claim"]["text"] == CLAIM.text


async def test_markdown_shows_verdict_kind_depth():
    res = await _result()
    res = res.model_copy(update={"kind": "method"})
    md = to_markdown([res])
    assert "Kind: method" in md
    assert "verdict: supports" in md
    assert "verified: abstract" in md
    assert "source: web" in md
