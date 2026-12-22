import json

import pytest
from test_run import make_deps, mk
from typer.testing import CliRunner

from citescout import cli
from citescout.config import Settings

runner = CliRunner()
TEXT = "Graph neural networks classify nodes well."


@pytest.fixture(autouse=True)
def restore_logging():
    """The CLI sets the citescout logger level; don't leak it into other tests."""
    import logging

    lg = logging.getLogger("citescout")
    level = lg.level
    yield lg
    lg.setLevel(level)


@pytest.fixture
def fake_deps(monkeypatch):
    seen = {}

    def fake_build(settings):
        seen["settings"] = settings
        return make_deps([mk(1), mk(2), mk(3)], [TEXT])

    monkeypatch.setattr(cli, "build_deps", fake_build)
    return seen


def test_cli_find_markdown(fake_deps):
    r = runner.invoke(cli.app, ["find", TEXT])
    assert r.exit_code == 0, r.output
    assert "\\cite{" in r.output


def test_cli_overrides_and_json(fake_deps):
    r = runner.invoke(
        cli.app, ["find", TEXT, "--k", "1", "--hops", "0", "--json", "--mode", "web"]
    )
    assert r.exit_code == 0, r.output
    assert fake_deps["settings"].ranking.k == 1
    assert fake_deps["settings"].k == 1  # applies to every mode
    assert fake_deps["settings"].budget.hops == 0
    assert json.loads(r.stdout)["schema_version"] == "1"


def test_cli_stdin(fake_deps):
    r = runner.invoke(cli.app, ["find", "-"], input=TEXT)
    assert r.exit_code == 0, r.output
    assert "\\cite{" in r.output


def test_cli_bib_written(fake_deps, tmp_path):
    out = tmp_path / "refs.bib"
    r = runner.invoke(cli.app, ["find", TEXT, "--bib", str(out)])
    assert r.exit_code == 0, r.output
    assert out.exists() and "@" in out.read_text()


def test_cli_bad_before(fake_deps):
    r = runner.invoke(cli.app, ["find", TEXT, "--before", "yesterday"])
    assert r.exit_code == 2


def test_cli_runtime_error_exit_1(monkeypatch, fake_deps):
    async def boom(*a, **k):
        raise ValueError("kaput")

    monkeypatch.setattr(cli, "find_citations", boom)
    r = runner.invoke(cli.app, ["find", TEXT])
    assert r.exit_code == 1
    assert "kaput" in r.output and "Traceback" not in r.output


def test_cli_missing_key_exit_2(monkeypatch, tmp_path):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    r = runner.invoke(cli.app, ["find", TEXT])
    assert r.exit_code == 2
    assert "DEEPSEEK_API_KEY" in r.output


def test_cli_config_missing_file(fake_deps, tmp_path):
    r = runner.invoke(cli.app, ["find", TEXT, "--config", str(tmp_path / "nope.toml")])
    assert r.exit_code == 2
    assert "config" in r.output and "Traceback" not in r.output


def test_cli_config_invalid_toml(fake_deps, tmp_path):
    bad = tmp_path / "bad.toml"
    bad.write_text("this is = = not toml")
    r = runner.invoke(cli.app, ["find", TEXT, "--config", str(bad)])
    assert r.exit_code == 2
    assert "config" in r.output and "Traceback" not in r.output


def test_cli_config_bad_values(fake_deps, tmp_path):
    bad = tmp_path / "bad.toml"
    bad.write_text("[budget]\nhops = 'x'\n")
    r = runner.invoke(cli.app, ["find", TEXT, "--config", str(bad)])
    assert r.exit_code == 2


def test_cli_bib_dir_checked_before_run(fake_deps, tmp_path):
    r = runner.invoke(cli.app, ["find", TEXT, "--bib", str(tmp_path / "no" / "x.bib")])
    assert r.exit_code == 2
    assert "settings" not in fake_deps  # pipeline never started


def test_cli_k_must_be_positive(fake_deps):
    assert runner.invoke(cli.app, ["find", TEXT, "--k", "0"]).exit_code == 2


def test_cli_fatal_llm_error_exit_1_one_line(monkeypatch, fake_deps):
    import httpx
    import openai

    async def boom(*a, **k):
        req = httpx.Request("POST", "http://x")
        raise openai.AuthenticationError(
            "Error code: 401 - invalid key\nmore detail",
            response=httpx.Response(401, request=req),
            body=None,
        )

    monkeypatch.setattr(cli, "find_citations", boom)
    r = runner.invoke(cli.app, ["find", TEXT, "--mode", "web"])
    assert r.exit_code == 1
    assert r.output.strip().count("\n") == 0
    assert "AuthenticationError" in r.output and "401" in r.output


def test_cli_too_many_claims_exit_2(monkeypatch):
    claims = [f"Claim number {i} about graphs." for i in range(21)]
    monkeypatch.setattr(cli, "build_deps", lambda s: make_deps([mk(1)], claims))
    r = runner.invoke(cli.app, ["find", " ".join(claims)])
    assert r.exit_code == 2
    assert "too many claims (21 > 20)" in r.output and "citescout scan" in r.output
    assert "planned" not in r.output


def test_cli_suppresses_library_warnings_by_default(
    monkeypatch, fake_deps, restore_logging, caplog
):
    import logging

    async def noisy(*a, **k):
        logging.getLogger("citescout.pipeline.gate").warning("noisy warning")
        return []

    monkeypatch.setattr(cli, "find_citations", noisy)
    r = runner.invoke(cli.app, ["find", TEXT])
    assert r.exit_code == 0
    assert "noisy warning" not in caplog.text
    assert restore_logging.getEffectiveLevel() == logging.ERROR
    runner.invoke(cli.app, ["find", TEXT, "--debug"])
    assert restore_logging.getEffectiveLevel() == logging.DEBUG
    assert "noisy warning" in caplog.text


def test_cli_build_deps_oserror_exit_2(monkeypatch):
    def boom(settings):
        raise PermissionError("cannot create /root/.cache/citescout")

    monkeypatch.setattr(cli, "build_deps", boom)
    r = runner.invoke(cli.app, ["find", TEXT])
    assert r.exit_code == 2
    assert "cannot create" in r.output and "Traceback" not in r.output


@pytest.mark.parametrize("body", ["% only a comment", "\\cite{x}"])
def test_cli_no_claims_exit_0(monkeypatch, body):
    monkeypatch.setattr(cli, "build_deps", lambda s: make_deps([mk(1)], []))
    r = runner.invoke(cli.app, ["find", body])
    assert r.exit_code == 0, r.output
    assert "No claims found in input." in r.output


def test_cli_config_typo_key_exit_2(fake_deps, tmp_path):
    bad = tmp_path / "typo.toml"
    bad.write_text("[budget]\nmax_querys = 3\n")
    r = runner.invoke(cli.app, ["find", TEXT, "--config", str(bad)])
    assert r.exit_code == 2
    assert "config" in r.output and "Traceback" not in r.output


def test_cli_no_llm_cache_flag(fake_deps):
    r = runner.invoke(cli.app, ["find", TEXT, "--no-llm-cache"])
    assert r.exit_code == 0, r.output
    assert fake_deps["settings"].llm_cache is False
    r = runner.invoke(cli.app, ["find", TEXT])
    assert fake_deps["settings"].llm_cache is True


def test_cli_partial_llm_section_exit_2(tmp_path):
    cfg = tmp_path / "c.toml"
    cfg.write_text('[fast_llm]\nmodel = "x"\n')
    r = runner.invoke(cli.app, ["find", TEXT, "--config", str(cfg)])
    assert r.exit_code == 2 and "invalid config" in r.output


def test_find_help_without_index_extra():
    """`citescout --help` / `find --help` work when lxml, numpy and faiss are missing."""
    import subprocess
    import sys

    code = (
        "import sys\n"
        "for m in ('lxml', 'numpy', 'faiss'):\n"
        "    sys.modules[m] = None\n"
        "from typer.testing import CliRunner\n"
        "from citescout.cli import app\n"
        "r = CliRunner()\n"
        "assert r.invoke(app, ['--help']).exit_code == 0\n"
        "assert r.invoke(app, ['find', '--help']).exit_code == 0\n"
        "x = r.invoke(app, ['index', 'stats'])\n"
        "assert x.exit_code == 2 and 'citescout[index]' in x.output, x.output\n"
    )
    res = subprocess.run(
        [sys.executable, "-c", code], check=False, capture_output=True, text=True
    )
    assert res.returncode == 0, res.stderr


def test_missing_index_falls_back_to_web_with_notice(fake_deps, monkeypatch):
    called = {}

    async def spy(text, deps, settings, before=None, on_result=None, mode="agent"):
        called["mode"] = mode
        return []

    monkeypatch.setattr(cli, "find_citations", spy)
    r = runner.invoke(cli.app, ["find", "--mode", "agent", TEXT])
    assert r.exit_code == 0, r.output
    assert called["mode"] == "web"
    path = fake_deps["settings"].index.path
    assert f"local index not found at {path}; using web mode" in r.output


def test_explicit_web_mode_prints_no_notice(fake_deps):
    r = runner.invoke(cli.app, ["find", TEXT, "--mode", "web"])
    assert r.exit_code == 0, r.output
    assert "local index not found" not in r.output


def test_mode_must_be_known(fake_deps):
    r = runner.invoke(cli.app, ["find", TEXT, "--mode", "magic"])
    assert r.exit_code == 2


def test_cli_trace_option_writes_files(fake_deps, tmp_path):
    out = tmp_path / "t.md"
    r = runner.invoke(cli.app, ["find", TEXT, "--mode", "web", "--trace", str(out)])
    assert r.exit_code == 0, r.output
    assert out.read_text().startswith("# CiteScout trace")
    assert out.with_suffix(".json").exists()


def test_paid_claims_cap_exit_2(monkeypatch):
    claims = [f"Claim number {i} about graphs." for i in range(3)]
    monkeypatch.setattr(cli, "build_deps", lambda s: make_deps([mk(1)], claims))
    monkeypatch.setattr(
        cli,
        "load_settings",
        lambda p: Settings(max_paid_claims=2),
    )
    r = runner.invoke(cli.app, ["find", " ".join(claims), "--mode", "web"])
    assert r.exit_code == 2
    assert "max_paid_claims=2" in r.output


def test_index_extra_missing_notice_differs_from_missing_file(fake_deps, monkeypatch):
    """Without the `index` extra the notice says what to install, not "not found" (M5)."""
    called = {}

    async def spy(text, deps, settings, before=None, on_result=None, mode="agent"):
        called["mode"] = mode
        return []

    monkeypatch.setattr(cli, "find_citations", spy)
    monkeypatch.setattr(cli, "HAS_INDEX_EXTRA", False)
    r = runner.invoke(cli.app, ["find", "--mode", "agent", TEXT])
    assert r.exit_code == 0, r.output
    assert called["mode"] == "web"
    assert (
        "index extra not installed (pip install 'citescout[index]'); using web mode"
        in r.output
    )
    assert "not found" not in r.output


def test_cli_escalate_flag(fake_deps):
    runner.invoke(cli.app, ["find", TEXT, "--mode", "web"])
    assert fake_deps["settings"].slots.escalate is True  # default: on
    runner.invoke(cli.app, ["find", TEXT, "--mode", "web", "--no-escalate"])
    assert fake_deps["settings"].slots.escalate is False
    runner.invoke(cli.app, ["find", TEXT, "--mode", "web", "--escalate"])
    assert fake_deps["settings"].slots.escalate is True
