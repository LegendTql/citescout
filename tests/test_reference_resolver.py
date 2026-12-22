import sqlite3

from fakes import FakeRecords
from test_mcp_server import make_deps

from citescout import mcp_server as m
from citescout.config import Settings
from citescout.evaluation.titles import SCHEMA
from citescout.index.db import connect, ensure_schema, title_key
from citescout.index.match import TitleTable
from citescout.models import Paper
from citescout.resolve import resolve_reference
from citescout.sources.base import SourceError

ARXIV = "An Arxiv Only Paper About Widgets"
LONG = "Triton Inference Server: An Optimized Cloud Serving System"


def table(*rows):
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    for title, year, surname in rows:
        db.execute(
            "INSERT INTO titles VALUES (?,?,?,?,'arxiv')",
            (title_key(title), title, year, surname),
        )
    return TitleTable(db)


class _Search(FakeRecords):
    def __init__(self, found):
        super().__init__([])
        self.found = found

    async def search_title(self, title, limit=3):
        return list(self.found)


async def test_resolve_order_index_doi_first(tiny_index):
    other = Paper(title="Belady OPT", year=1966, doi="10.1/b")
    deps = make_deps(tiny_index, [other])
    r = await resolve_reference("Belady OPT", "10.1/b", 1966, [], deps)
    assert r.status == "found" and r.via == "index_doi" and r.exact_title
    assert r.paper.title == "Belady OPT"


async def test_resolve_titles_table_finds_arxiv_only_paper(tiny_index):
    deps = make_deps(tiny_index)
    deps.titles = table((ARXIV, 2023, "smith"))
    r = await resolve_reference(ARXIV, "", 2023, ["Smith, J."], deps)
    assert r.status == "found" and r.via == "titles" and r.exact_title
    assert r.paper.title == ARXIV and r.paper.source == "titles"
    assert r.paper.authors == ["smith"]


async def test_resolve_fuzzy_title_is_unverified_with_closest(tiny_index):
    deps = make_deps(tiny_index)
    deps.titles = table((LONG, 2021, "smith"))
    r = await resolve_reference(
        "Triton Inference Server", "", 2021, ["Jones, B."], deps
    )
    assert r.status == "unverified" and r.paper is None and not r.exact_title
    assert r.closest is not None and r.closest.title == LONG
    assert f"closest record: {LONG} (2021)" in r.notes


async def test_resolve_fuzzy_title_corroborated_is_found(tiny_index):
    deps = make_deps(tiny_index)
    deps.titles = table((LONG, 2022, "smith"))  # one year apart, same surname
    r = await resolve_reference(
        "Triton Inference Server", "", 2021, ["Smith, J."], deps
    )
    assert r.status == "found" and r.via == "titles" and not r.exact_title
    assert r.paper.title == LONG


async def test_resolve_crossref_failure_is_unverified(tiny_index):
    deps = make_deps(tiny_index, crossref=_Search([]))

    async def boom(title, limit=3):
        raise SourceError("crossref", 500)

    deps.crossref.search_title = boom
    r = await resolve_reference("A Totally Unknown Paper Title", "", None, [], deps)
    assert r.status == "unverified" and r.paper is None
    assert "lookup failed: crossref" in r.notes


async def test_resolve_not_found(tiny_index):
    deps = make_deps(tiny_index)
    r = await resolve_reference("A Totally Unknown Paper Title", "", None, [], deps)
    assert r.status == "not_found" and r.paper is None


async def test_resolve_doi_points_elsewhere(tiny_index):
    deps = make_deps(tiny_index)
    r = await resolve_reference("Some Other Title Entirely", "10.1/b", None, [], deps)
    assert r.status == "doi_mismatch" and r.paper.title == "Belady OPT"
    ext = Paper(title="Crossref Only Paper On Things", year=2019, doi="10.9/z")
    deps = make_deps(tiny_index, [ext])
    r = await resolve_reference("Some Other Title Entirely", "10.9/z", None, [], deps)
    assert r.status == "doi_mismatch" and r.via == "crossref_doi"


async def test_scan_fuzzy_match_not_metadata_mismatch(tiny_index):
    from test_scan import BIB, files
    from test_scan import make_deps as scan_deps

    from citescout.scan import scan_paper

    bib = BIB.replace("page replacement caching", "Triton Inference Server")

    async def run(found):
        deps = scan_deps(tiny_index)
        deps.crossref = _Search(found)
        rep = await scan_paper(files(bib=bib), deps, Settings(), max_claims=0)
        return next(i for i in rep.items if i.line == 4).cites[0]

    # a different author and longer title: not the same paper, never a "mismatch"
    cite = await run([Paper(title=LONG, year=2021, authors=["Zed Other"])])
    assert cite.status == "unverified" and cite.matched is None
    assert any(n.startswith("closest record: ") for n in cite.notes)
    # corroborated: the same paper with a subtitle
    cite = await run([Paper(title=LONG, year=2021, authors=["Ann Author"])])
    assert cite.status == "exists" and "title differs (subtitle)" in cite.notes
    assert not cite.mismatches


async def test_mcp_verify_uses_titles_table(tiny_index):
    deps = make_deps(tiny_index)
    deps.titles = table((ARXIV, 2023, "smith"))
    m.set_context(deps, Settings())
    out = await m.verify_reference_tool(
        bibtex=f"@article{{x, title={{{ARXIV}}}, year={{2023}}, author={{Smith, J.}}}}"
    )
    assert out["status"] == "exists" and out["matched"]["title"] == ARXIV
    assert out["bibtex"].startswith("@")


def test_ensure_schema_creates_external_works_doi_index(tmp_path):
    db = connect(tmp_path / "s.sqlite")
    ensure_schema(db)
    names = {r[1] for r in db.execute("PRAGMA index_list(external_works)")}
    assert "external_works_doi" in names
    plan = " ".join(
        str(r[3])
        for r in db.execute(
            "EXPLAIN QUERY PLAN SELECT 1 FROM external_works WHERE doi = ?", ("x",)
        )
    )
    assert "external_works_doi" in plan


async def test_found_result_has_no_stale_notes(tiny_index):
    exact = Paper(title="Triton Inference Server", year=2021, authors=["Jones, B."])
    deps = make_deps(tiny_index, crossref=_Search([exact]))
    deps.titles = table((LONG, 2021, "smith"))  # fuzzy, uncorroborated: only "closest"
    r = await resolve_reference(
        "Triton Inference Server", "", 2021, ["Jones, B."], deps
    )
    assert r.status == "found" and r.via == "crossref_title"
    assert not [
        n
        for n in r.notes
        if n.startswith(("closest record", "short title", "lookup failed"))
    ]


async def test_lookup_failed_note_not_duplicated(tiny_index):
    deps = make_deps(tiny_index, crossref=_Search([]))

    async def boom(*a, **k):
        raise SourceError("crossref", 500)

    deps.crossref.by_doi = boom
    deps.crossref.search_title = boom
    r = await resolve_reference(
        "A Totally Unknown Paper Title", "10.9/x", None, [], deps
    )
    assert r.status == "unverified"
    assert r.notes.count("lookup failed: crossref") == 1
    assert len(r.notes) == len(set(r.notes))
