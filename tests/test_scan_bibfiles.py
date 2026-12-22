from citescout import cli
from citescout.evaluation.latex import bib_resources
from citescout.scan import _entries


def _tex(line):
    return (
        "\\documentclass{article}\n\\begin{document}\nx\n" + line + "\n\\end{document}"
    )


def _bib(key):
    return f"@article{{{key}, title={{T {key}}}, year={{2020}}}}"


def test_bib_resources_forms():
    tex = r"\bibliography{a, b.bib}\addbibresource[x=y]{c.bib}\bibliography{a}"
    assert bib_resources(tex) == ["a.bib", "b.bib", "c.bib"]


def test_bibliography_picks_named_file():
    files = {
        "main.tex": _tex(r"\bibliography{refs}"),
        "refs.bib": _bib("a"),
        "old.bib": _bib("b"),
    }
    notes: list[str] = []
    assert set(_entries(files, "main.tex", notes)) == {"a"}
    assert notes == []


def test_bibliography_in_subfolder():
    files = {
        "main.tex": _tex(r"\bibliography{refs}"),
        "bib/refs.bib": _bib("a"),
        "old.bib": _bib("b"),
    }
    assert set(_entries(files, "main.tex", [])) == {"a"}
    files = {
        "p/main.tex": _tex(r"\bibliography{refs}"),
        "p/refs.bib": _bib("a"),
        "refs2.bib": _bib("b"),
    }
    assert set(_entries(files, "p/main.tex", [])) == {"a"}


def test_bibliography_missing_falls_back():
    files = {
        "main.tex": _tex(r"\bibliography{nope}"),
        "x.bib": _bib("a"),
        "y.bib": _bib("b"),
    }
    notes: list[str] = []
    assert set(_entries(files, "main.tex", notes)) == {"a", "b"}
    assert "bibliography nope.bib not found" in notes
    notes = []
    files["main.tex"] = _tex("")
    _entries(files, "main.tex", notes)
    assert "no \\bibliography found; using all .bib files" in notes


def test_addbibresource():
    files = {
        "main.tex": _tex(r"\addbibresource{refs.bib}"),
        "refs.bib": _bib("a"),
        "old.bib": _bib("b"),
    }
    assert set(_entries(files, "main.tex", [])) == {"a"}


def test_extra_bib_overrides_project_key():
    files = {
        "main.tex": _tex(r"\bibliography{refs}"),
        "refs.bib": _bib("a"),
        "__extra__/z.bib": "@article{a, title={Mine}, year={2021}}",
    }
    assert _entries(files, "main.tex", [])["a"]["title"] == "Mine"
    files["main.tex"] = _tex("")
    assert _entries(files, "main.tex", [])["a"]["title"] == "Mine"


def test_read_project_file_and_depth_limits(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "MAX_PROJECT_FILES", 3)
    monkeypatch.setattr(cli, "MAX_PROJECT_DEPTH", 1)
    for d in ("", "a", "a/b", "a/b/c"):
        for n in ("1", "2"):
            (tmp_path / d).mkdir(parents=True, exist_ok=True)
            (tmp_path / d / f"f{n}.tex").write_text("x")
    warns: list[str] = []
    files = cli._read_project(tmp_path, None, warns.append)
    assert set(files) == {"f1.tex", "f2.tex", "a/f1.tex"}
    assert warns.count("stopped after 3 files") == 1
    monkeypatch.setattr(cli, "MAX_PROJECT_FILES", 100)
    warns.clear()
    skipped: dict[str, str] = {}
    files = cli._read_project(tmp_path, None, warns.append, skipped)
    assert set(files) == {"f1.tex", "f2.tex", "a/f1.tex", "a/f2.tex"}
    assert warns == ["skipping directories deeper than 1 levels"]
