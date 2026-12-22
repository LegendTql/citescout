"""`slots` is the default engine mode everywhere; one place decides it."""

import asyncio
import json

import pytest
from starlette.testclient import TestClient
from test_contract import strip
from test_mcp_server import make_deps
from test_server import AUTH, BASE, TOKEN, wait_job
from test_slots_api import NOT_NEEDED, SENT, slots_deps
from typer.testing import CliRunner

from citescout import cli
from citescout import mcp_server as m
from citescout import scan as scan_mod
from citescout.api import service
from citescout.api.schema import FindRequest, ScanRequest
from citescout.api.server import create_app
from citescout.config import Settings

runner = CliRunner()


@pytest.fixture(autouse=True)
def restore_logging():
    import logging

    lg = logging.getLogger("citescout")
    level = lg.level
    yield
    lg.setLevel(level)


def test_one_place_decides_the_default():
    assert service.DEFAULT_MODE == "slots"
    assert service.resolve_mode(None, True) == "slots"
    assert service.resolve_mode(None, False) == "pipeline"
    assert service.resolve_mode(None, False, fallback="web") == "web"
    for explicit in ("pipeline", "agent", "slots", "web"):
        assert service.resolve_mode(explicit, False) == explicit
        assert service.resolve_mode(explicit, True) == explicit


def test_requests_default_to_none_meaning_default():
    assert FindRequest(sentence="x").mode is None
    assert ScanRequest(project_id="p").mode is None


async def test_omitted_mode_equals_slots_cli_http_mcp(
    tiny_index, monkeypatch, tmp_path
):
    def deps():
        return slots_deps(tiny_index, NOT_NEEDED)

    app = create_app(deps(), Settings(), TOKEN)
    with TestClient(app, base_url=BASE) as c:
        outs = []
        for body in ({"sentence": SENT}, {"sentence": SENT, "mode": "slots"}):
            r = c.post("/v1/find", json=body, headers=AUTH)
            st = wait_job(c, r.json()["job_id"])
            assert st.status == "done", st.error
            outs.append(st.result.model_dump(mode="json"))
    assert strip(outs[0]) == strip(outs[1])
    m.set_context(deps(), Settings())
    mcp_omitted = await m.find_citations_tool(SENT)
    mcp_slots = await m.find_citations_tool(SENT, mode="slots")
    assert strip(mcp_omitted) == strip(mcp_slots) == strip(outs[0])
    cfg = tmp_path / "empty.toml"
    cfg.write_text("")
    monkeypatch.setattr(cli, "build_deps", lambda s: deps())
    res = await asyncio.to_thread(
        runner.invoke, cli.app, ["find", "--json", "--config", str(cfg), SENT]
    )
    assert res.exit_code == 0, res.output
    cli_json = json.loads(res.stdout[res.stdout.index("{") :])
    assert cli_json["slots"][0]["status"] == "none_needed"
    assert strip(cli_json) == strip(outs[0])


async def test_find_without_index_cli_warns_and_uses_web(monkeypatch, tmp_path):
    seen = {}

    async def spy(body, deps, settings, published_before=None, on_result=None, mode=""):
        seen["mode"] = mode
        return []

    monkeypatch.setattr(cli, "find_citations", spy)
    monkeypatch.setattr(cli, "build_deps", lambda s: slots_deps(None, NOT_NEEDED))
    cfg = tmp_path / "empty.toml"
    cfg.write_text("")
    res = await asyncio.to_thread(
        runner.invoke, cli.app, ["find", "--config", str(cfg), SENT]
    )
    assert res.exit_code == 0, res.output
    assert seen["mode"] == "web"
    warn = (
        "no local index: using web search; build one with `citescout index …` "
        "for slots mode"
    )
    assert res.output.count(warn) == 1


async def test_find_explicit_slots_without_index_still_errors(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "build_deps", lambda s: slots_deps(None, NOT_NEEDED))
    cfg = tmp_path / "empty.toml"
    cfg.write_text("")
    res = await asyncio.to_thread(
        runner.invoke, cli.app, ["find", "--mode", "slots", "--config", str(cfg), SENT]
    )
    assert res.exit_code == 2
    assert "slots mode needs the local index" in res.output


def _spy_scan(monkeypatch, seen):
    real = scan_mod.run_scan

    async def spy(*a, **kw):
        seen.append(kw.get("mode"))
        return await real(*a, **kw)

    monkeypatch.setattr(scan_mod, "run_scan", spy)


TEX = "\\documentclass{article}\\begin{document}\nWe store logs in Zorp.\n\\end{document}\n"


@pytest.mark.parametrize("has_index, expected", [(True, "slots"), (False, "pipeline")])
async def test_scan_default_mode_cli_http_mcp(
    has_index, expected, tiny_index, monkeypatch, tmp_path
):
    seen: list = []
    _spy_scan(monkeypatch, seen)
    proj = tmp_path / "p"
    proj.mkdir()
    (proj / "main.tex").write_text(TEX)

    def deps():
        return slots_deps(tiny_index if has_index else None, NOT_NEEDED)

    app = create_app(deps(), Settings(), TOKEN)
    with TestClient(app, base_url=BASE) as c:
        r = c.post("/v1/projects", json={"files": {"main.tex": TEX}}, headers=AUTH)
        r = c.post(
            "/v1/scan", json={"project_id": r.json()["project_id"]}, headers=AUTH
        )
        st = wait_job(c, r.json()["job_id"])
        assert st.status == "done", st.error
    m.set_context(deps(), Settings())
    out = await m.scan_latex_tool(str(proj))
    assert "error" not in out, out
    cfg = tmp_path / "empty.toml"
    cfg.write_text("")
    monkeypatch.setattr(cli, "build_deps", lambda s: deps())
    res = await asyncio.to_thread(
        runner.invoke, cli.app, ["scan", "--config", str(cfg), str(proj)]
    )
    assert res.exit_code == 0, res.output
    assert seen == [expected] * 3


async def test_mcp_scan_explicit_mode_and_invalid(tiny_index, monkeypatch, tmp_path):
    seen: list = []
    _spy_scan(monkeypatch, seen)
    proj = tmp_path / "p"
    proj.mkdir()
    (proj / "main.tex").write_text(TEX)
    m.set_context(make_deps(tiny_index), Settings())
    out = await m.scan_latex_tool(str(proj), mode="pipeline")
    assert "error" not in out, out
    assert seen == ["pipeline"]
    assert "error" in await m.scan_latex_tool(str(proj), mode="bogus")


def test_help_shows_slots_default_and_every_mode():
    for cmd in ("find", "scan"):
        out = runner.invoke(cli.app, [cmd, "--help"]).output
        flat = " ".join(out.split())
        assert "slots" in flat and "default" in flat.lower()
        for mode in ("pipeline", "agent"):
            assert mode in flat
    assert "web" in " ".join(runner.invoke(cli.app, ["find", "--help"]).output.split())
