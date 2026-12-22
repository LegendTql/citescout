import json

import pytest
from test_scan import BIB, CLAIM_TEXT, TEX, make_deps
from typer.testing import CliRunner

from citescout import cli

runner = CliRunner()
TWO = (CLAIM_TEXT, "We also cite a missing entry in this long sentence")


@pytest.fixture
def project(tmp_path):
    (tmp_path / "main.tex").write_text(TEX.replace(r" \cite{ghost}", ""))
    (tmp_path / "refs.bib").write_text(BIB)
    return tmp_path


@pytest.fixture
def patch_deps(monkeypatch, tiny_index):
    def install(claims=(CLAIM_TEXT,)):
        monkeypatch.setattr(
            cli, "build_deps", lambda settings: make_deps(tiny_index, claims)
        )

    return install


def test_scan_respects_max_claims(project, patch_deps):
    patch_deps(TWO)
    r = runner.invoke(
        cli.app, ["scan", "--mode", "pipeline", str(project), "--max-claims", "1"]
    )
    assert r.exit_code == 0, r.output
    assert "max claims to search: 1" in r.output
    assert "2 claims planned, 1 searched, 1 skipped" in r.output
    assert "estimate" in r.output and "up to" not in r.output


def test_scan_plan_message_gives_tokens_and_dollars(project, patch_deps):
    patch_deps()
    r = runner.invoke(cli.app, ["scan", "--mode", "pipeline", str(project)])
    assert r.exit_code == 0, r.output
    assert "model calls (lower bound)" in r.output
    assert "tokens" in r.output and "$" in r.output
    assert "actual use may differ" in r.output
    assert "max claims to search: 20 (--max-claims 20)" in r.output


def test_scan_cli_defaults():
    import inspect

    ps = inspect.signature(cli.scan).parameters
    assert ps["max_claims"].default == 20 and ps["max_audit"].default == 50


def test_scan_report_markdown_has_flags_and_bibtex(project, patch_deps):
    patch_deps()
    tex = TEX.replace("\\cite{pr}", "\\cite{pr, ghost}")
    (project / "main.tex").write_text(tex)
    r = runner.invoke(
        cli.app, ["scan", "--mode", "pipeline", str(project / "main.tex")]
    )
    assert r.exit_code == 0, r.output
    assert "unresolved_key" in r.output and "`ghost`" in r.output
    assert "flattened document" not in r.output and "main.tex:" in r.output
    assert "## " in r.output
    assert "## BibTeX for suggested references" in r.output and "@" in r.output


def test_scan_json_shape(project, patch_deps):
    patch_deps()
    out = project / "report.json"
    r = runner.invoke(
        cli.app, ["scan", "--mode", "pipeline", str(project), "--out", str(out)]
    )
    assert r.exit_code == 0, r.output
    data = json.loads(out.read_text())
    assert data["schema_version"] == "1"
    assert set(data) >= {"issues", "summary", "notes", "cost", "request_id"}
    assert data["summary"]["missing_citation"] == 1
    (it,) = [i for i in data["issues"] if i["kind"] == "missing_citation"]
    assert {"file", "line", "section", "sentence", "slots"} <= set(it)
    assert it["slots"][0]["candidates"][0]["bibtex"]


def test_scan_json_flag_prints_v1(project, patch_deps):
    patch_deps()
    r = runner.invoke(cli.app, ["scan", "--mode", "pipeline", str(project), "--json"])
    assert r.exit_code == 0, r.output
    start = r.output.index("{\n")
    data = json.loads(r.output[start:])
    assert data["schema_version"] == "1" and "issues" in data


def test_scan_out_markdown_file(project, patch_deps):
    patch_deps()
    out = project / "report.md"
    r = runner.invoke(
        cli.app, ["scan", "--mode", "pipeline", str(project), "--out", str(out)]
    )
    assert r.exit_code == 0, r.output
    assert out.read_text().startswith("# CiteScout scan report")


def test_scan_missing_path_exit_2(patch_deps, tmp_path):
    patch_deps()
    r = runner.invoke(cli.app, ["scan", str(tmp_path / "nope")])
    assert r.exit_code == 2


def test_scan_no_tex_exit_2(patch_deps, tmp_path):
    patch_deps()
    r = runner.invoke(cli.app, ["scan", str(tmp_path)])
    assert r.exit_code == 2


def test_scan_paid_cap_message_is_honest(project, patch_deps):
    patch_deps()
    cfg = project / "c.toml"
    cfg.write_text(
        'max_paid_claims = 2\n[judge_llm]\nprovider = "openai"\n'
        'base_url = "https://api.deepseek.com/v1"\nmodel = "m"\n'
    )
    r = runner.invoke(
        cli.app, ["scan", "--mode", "pipeline", str(project), "--config", str(cfg)]
    )
    assert r.exit_code == 2, r.output
    assert "estimated at about" in r.output and "nothing has been spent" in r.output
    assert "up to" not in r.output


def test_scan_file_path_is_the_main_file(project, patch_deps):
    patch_deps()
    big = TEX.replace(r" \cite{ghost}", "") + "\n% pad\n" * 50
    (project / "other.tex").write_text(big)
    r = runner.invoke(
        cli.app, ["scan", "--mode", "pipeline", str(project / "main.tex")]
    )
    assert r.exit_code == 0, r.output
    assert "several main files" not in r.output


def test_scan_several_mains_warned_and_recorded(project, patch_deps):
    patch_deps()
    (project / "other.tex").write_text(
        TEX.replace(r" \cite{ghost}", "") + "\n% pad\n" * 50
    )
    out = project / "r.json"
    r = runner.invoke(
        cli.app,
        ["scan", "--mode", "pipeline", str(project), "--out", str(out), "--no-audit"],
    )
    assert r.exit_code == 0, r.output
    assert "several main files found; scanning other.tex (also: main.tex)" in r.output
    assert "other.tex" in json.loads(out.read_text())["notes"][0]


def test_read_project_skips(tmp_path):
    (tmp_path / "a.tex").write_text("x")
    (tmp_path / ".hid").mkdir()
    (tmp_path / ".hid" / "b.tex").write_text("x")
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv" / "pyvenv.cfg").write_text("")
    (tmp_path / "venv" / "c.tex").write_text("x")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "d.tex").write_text("x")
    root = tmp_path / "root"
    root.mkdir()
    (root / "a.tex").write_text("x")
    (root / "link.tex").symlink_to(outside / "d.tex")
    (root / ".hid").mkdir()
    (root / ".hid" / "b.tex").write_text("x")
    (root / "big.tex").write_text("x" * (cli.MAX_FILE_BYTES + 1))
    (root / "venv").mkdir()
    (root / "venv" / "pyvenv.cfg").write_text("")
    (root / "venv" / "c.tex").write_text("x")
    bib = tmp_path / "a.bib"
    bib.write_text("@misc{k,}")
    warns = []
    files = cli._read_project(root, bib, warns.append)
    assert set(files) == {"a.tex", "__extra__/a.bib"}
    assert len(warns) == 2


def test_scan_without_index_skips_detection(project, monkeypatch):
    deps = make_deps(None, TWO)
    monkeypatch.setattr(cli, "build_deps", lambda settings: deps)
    out = project / "r.json"
    r = runner.invoke(cli.app, ["scan", str(project), "--out", str(out)])
    assert r.exit_code == 0, r.output
    assert "0 claim-detection calls" in r.output
    assert deps.fast_llm.calls == []
    data = json.loads(out.read_text())
    assert data["summary"]["missing_citation"] == 0
    assert any("no local index" in n for n in data["notes"])
    r = runner.invoke(cli.app, ["scan", str(project)])
    assert "Suggestions skipped: no local index (citation checks" in r.output


def test_read_project_dangling_symlink_warns(project, patch_deps):
    patch_deps()
    (project / "broken.tex").symlink_to(project / "nowhere.tex")
    r = runner.invoke(
        cli.app, ["scan", "--mode", "pipeline", str(project), "--no-audit"]
    )
    assert r.exit_code == 0, r.output
    assert "skipping" in r.output and "broken.tex" in r.output


def test_scan_given_file_is_scanned_not_the_larger_one(project, patch_deps):
    patch_deps()
    small = project / "small.tex"
    small.write_text(
        "\\documentclass{article}\n\\begin{document}\n\\section{Small}\n"
        "Zebra stripes camouflage animals against predators in grassland.\n"
        "\\end{document}\n"
    )
    (project / "main.tex").write_text(
        (project / "main.tex").read_text() + "\n% pad\n" * 100
    )
    out = project / "r.json"
    r = runner.invoke(
        cli.app,
        ["scan", "--mode", "pipeline", str(small), "--out", str(out), "--no-audit"],
    )
    assert r.exit_code == 0, r.output
    sents = [i["sentence"] for i in json.loads(out.read_text())["issues"]]
    assert any("Zebra" in s for s in sents)
    assert not any("Garbage" in s for s in sents)


def test_scan_main_symlink_outside_is_usage_error(tmp_path, patch_deps):
    patch_deps()
    (tmp_path / "real").mkdir()
    (tmp_path / "real" / "m.tex").write_text(TEX)
    (tmp_path / "proj").mkdir()
    link = tmp_path / "proj" / "m.tex"
    link.symlink_to(tmp_path / "real" / "m.tex")
    r = runner.invoke(cli.app, ["scan", "--mode", "pipeline", str(link)])
    assert r.exit_code == 2 and "symlink points outside" in r.output
    assert "Traceback" not in r.output


def test_scan_oversized_main_file_named(tmp_path, patch_deps, monkeypatch):
    patch_deps()
    monkeypatch.setattr(cli, "MAX_FILE_BYTES", 10)
    (tmp_path / "m.tex").write_text(TEX)
    r = runner.invoke(cli.app, ["scan", str(tmp_path / "m.tex")])
    assert r.exit_code == 2
    assert "main file m.tex skipped: larger than 5 MB" in r.output
