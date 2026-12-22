"""The same fake backend and input through the CLI, the HTTP API and MCP must give
the same v1 JSON (ignoring request_id and wall-clock seconds)."""

import asyncio
import json

import pytest
from starlette.testclient import TestClient
from test_mcp_server import make_deps
from test_scan import BIB, TEX
from test_server import AUTH, BASE, TOKEN, wait_job
from typer.testing import CliRunner

from citescout import cli
from citescout import mcp_server as m
from citescout.api.server import create_app
from citescout.config import Settings

runner = CliRunner()


@pytest.fixture(autouse=True)
def restore_logging():
    """The CLI sets the citescout logger level; don't leak it into other tests."""
    import logging

    lg = logging.getLogger("citescout")
    level = lg.level
    yield
    lg.setLevel(level)


TEXT = "Page replacement caching policies matter."


def strip(d: dict) -> dict:
    d = dict(d)
    d.pop("request_id")
    d["cost"] = {**d["cost"], "seconds": 0}
    return d


# NB: the CLI closes the deps (and the index) it builds, so it runs last.
async def _cli_json(args, monkeypatch, tiny_index, tmp_path):
    cfg = tmp_path / "empty.toml"  # defaults, not the user's own config
    cfg.write_text("")
    args = [*args, "--config", str(cfg)]
    monkeypatch.setattr(cli, "build_deps", lambda s: make_deps(tiny_index))
    res = await asyncio.to_thread(runner.invoke, cli.app, args)
    assert res.exit_code == 0, res.output
    out = res.stdout
    return json.loads(out[out.index("{") :])


def _client(tiny_index):
    app = create_app(make_deps(tiny_index), Settings(), TOKEN)
    return TestClient(app, base_url=BASE)


async def test_find_same_everywhere(tiny_index, monkeypatch, tmp_path):
    with _client(tiny_index) as c:
        r = c.post(
            "/v1/find",
            json={"sentence": TEXT, "k": 3, "mode": "pipeline"},
            headers=AUTH,
        )
        assert r.status_code == 202
        st = wait_job(c, r.json()["job_id"])
        assert st.status == "done", st.error
        http_json = st.result.model_dump(mode="json")
    m.set_context(make_deps(tiny_index), Settings())
    mcp_json = await m.find_citations_tool(TEXT, k=3, mode="pipeline")
    assert "error" not in mcp_json, mcp_json
    cli_json = await _cli_json(
        ["find", "--json", "--mode", "pipeline", "--k", "3", TEXT],
        monkeypatch,
        tiny_index,
        tmp_path,
    )
    assert cli_json["slots"]
    assert strip(cli_json) == strip(http_json) == strip(mcp_json)


async def test_find_slots_same_everywhere(tiny_index, monkeypatch, tmp_path):
    from test_slots_api import NOT_NEEDED, SENT, slots_deps

    def deps():
        return slots_deps(tiny_index, NOT_NEEDED)

    app = create_app(deps(), Settings(), TOKEN)
    with TestClient(app, base_url=BASE) as c:
        r = c.post("/v1/find", json={"sentence": SENT, "mode": "slots"}, headers=AUTH)
        st = wait_job(c, r.json()["job_id"])
        assert st.status == "done", st.error
        http_json = st.result.model_dump(mode="json")
    m.set_context(deps(), Settings())
    mcp_json = await m.find_citations_tool(SENT, mode="slots")
    assert "error" not in mcp_json, mcp_json
    cfg = tmp_path / "empty.toml"
    cfg.write_text("")
    monkeypatch.setattr(cli, "build_deps", lambda s: deps())
    res = await asyncio.to_thread(
        runner.invoke,
        cli.app,
        ["find", "--json", "--mode", "slots", "--config", str(cfg), SENT],
    )
    assert res.exit_code == 0, res.output
    cli_json = json.loads(res.stdout[res.stdout.index("{") :])
    assert cli_json["slots"][0]["status"] == "none_needed"
    assert strip(cli_json) == strip(http_json) == strip(mcp_json)


async def test_scan_same_everywhere(tiny_index, monkeypatch, tmp_path):
    (tmp_path / "main.tex").write_text(TEX)
    (tmp_path / "refs.bib").write_text(BIB)
    with _client(tiny_index) as c:
        r = c.post(
            "/v1/projects",
            json={"files": {"main.tex": TEX, "refs.bib": BIB}},
            headers=AUTH,
        )
        pid = r.json()["project_id"]
        r = c.post(
            "/v1/scan",
            json={"project_id": pid, "max_claims": 5, "mode": "pipeline"},
            headers=AUTH,
        )
        st = wait_job(c, r.json()["job_id"])
        assert st.status == "done", st.error
        http_json = st.result.model_dump(mode="json")
    m.set_context(make_deps(tiny_index), Settings())
    mcp_json = await m.scan_latex_tool(str(tmp_path), max_claims=5, mode="pipeline")
    assert "error" not in mcp_json, mcp_json
    cli_json = await _cli_json(
        ["scan", "--json", "--mode", "pipeline", "--max-claims", "5", str(tmp_path)],
        monkeypatch,
        tiny_index,
        tmp_path,
    )
    assert cli_json["issues"] or cli_json["summary"]
    assert strip(cli_json) == strip(http_json) == strip(mcp_json)
