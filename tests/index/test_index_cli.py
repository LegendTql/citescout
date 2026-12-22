import json
from types import SimpleNamespace

from typer.testing import CliRunner

from citescout.cli import app
from citescout.index import cli as icli
from citescout.index.db import connect

runner = CliRunner()


def _config(tmp_path):
    cfg = tmp_path / "c.toml"
    cfg.write_text(
        f'[index]\npath = "{tmp_path / "p.sqlite"}"\n'
        f'vectors = "{tmp_path / "vec"}"\nsnapshots = "{tmp_path / "snaps"}"\n'
    )
    return cfg


def test_cli_update_runs_steps_in_order(tmp_path, monkeypatch):
    calls: list[str] = []
    monkeypatch.setenv("OPENALEX_API_KEY", "k")

    def rec(name, ret):
        def f(*a, **kw):
            calls.append(name)
            return ret

        return f

    async def fake_embed(*a, **kw):
        calls.append("embed")
        return 0

    monkeypatch.setattr(
        icli,
        "build_from_dblp",
        rec("build", SimpleNamespace(papers=0, venues=0, removed=0, reconciled=0)),
    )
    monkeypatch.setattr(icli, "openalex_fetcher", lambda key: None)
    monkeypatch.setattr(
        icli, "enrich_openalex", rec("enrich-openalex", SimpleNamespace(done=0))
    )
    monkeypatch.setattr(
        icli, "resolve_refs", rec("resolve", SimpleNamespace(unresolved=0))
    )
    monkeypatch.setattr(icli, "openalex_page_fetcher", lambda key: None)
    monkeypatch.setattr(
        icli,
        "link_openalex_by_source",
        rec(
            "link-openalex",
            SimpleNamespace(
                venues=0,
                works=0,
                linked=0,
                refs=0,
                stopped_for_budget=False,
                unmatched_venues=[],
            ),
        ),
    )
    monkeypatch.setattr(icli, "link_external_to_index", rec("link-external", 0))
    monkeypatch.setattr(icli, "make_fetch_works", lambda key: None)
    monkeypatch.setattr(
        icli,
        "collect_external",
        rec(
            "external",
            SimpleNamespace(added=0, linked=0, missing=0, stopped_for_budget=False),
        ),
    )
    monkeypatch.setattr(icli, "compute_scores", rec("graph", 0))
    monkeypatch.setattr(icli, "build_fts", rec("fts", 0))
    monkeypatch.setattr(icli, "make_embedder", lambda s: object())
    monkeypatch.setattr(icli, "embed_papers", fake_embed)
    connect(tmp_path / "p.sqlite").close()
    r = runner.invoke(
        app, ["index", "update", str(tmp_path), "--config", str(_config(tmp_path))]
    )
    assert r.exit_code == 0, r.output
    assert calls == [
        "build",
        "enrich-openalex",
        "link-openalex",
        "link-external",
        "resolve",
        "external",
        "graph",
        "fts",
        "embed",
    ]


def test_cli_missing_key_names_variable(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    r = runner.invoke(
        app, ["index", "enrich-openalex", "--config", str(_config(tmp_path))]
    )
    assert r.exit_code == 2
    assert "OPENALEX_API_KEY" in r.output


def test_cli_stats(tmp_path):
    db = connect(tmp_path / "p.sqlite")
    for i, (area, ab) in enumerate([("os", "abs"), ("os", None), ("db", "abs")], 1):
        db.execute(
            "INSERT INTO papers(id, dblp_key, title, norm_title, abstract, ccf_tier, area,"
            " main_track, non_paper) VALUES (?,?,?,?,?,'A',?,1,0)",
            (i, f"k{i}", "t", "t", ab, area),
        )
    db.execute(
        "INSERT INTO refs(citing, cited_text, src) VALUES (1, ?, 'grobid')",
        (json.dumps({"title": "x"}),),
    )
    db.commit()
    db.close()
    r = runner.invoke(app, ["index", "stats", "--config", str(_config(tmp_path))])
    assert r.exit_code == 0, r.output
    assert "area" in r.output and "abstract" in r.output
    os_line = next(ln for ln in r.output.splitlines() if ln.startswith("os"))
    assert "2" in os_line and "50.0%" in os_line
    assert "total" in r.output


def test_cli_link_openalex(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "k")
    connect(tmp_path / "p.sqlite").close()
    seen = {}

    def fake_link(db, fetch_page, venues=None, source_ids=None):
        seen["venues"], seen["source_ids"] = venues, source_ids
        return SimpleNamespace(
            venues=1,
            works=5,
            linked=3,
            refs=9,
            stopped_for_budget=False,
            unmatched_venues=[],
        )

    monkeypatch.setattr(icli, "openalex_page_fetcher", lambda key: "fetcher")
    monkeypatch.setattr(icli, "link_openalex_by_source", fake_link)
    monkeypatch.setattr(icli, "link_external_to_index", lambda db: 2)
    r = runner.invoke(
        app,
        [
            "index",
            "link-openalex",
            "--venues",
            "FAST",
            "--venues",
            "OSDI",
            "--source",
            "OSDI=S5",
            "--source",
            "OSDI=S6",
            "--config",
            str(_config(tmp_path)),
        ],
    )
    assert r.exit_code == 0, r.output
    assert seen == {"venues": ["FAST", "OSDI"], "source_ids": {"OSDI": ["S5", "S6"]}}
    assert "linked=3" in r.output and "external_linked=2" in r.output
    bad = runner.invoke(
        app,
        [
            "index",
            "link-openalex",
            "--source",
            "nope",
            "--config",
            str(_config(tmp_path)),
        ],
    )
    assert bad.exit_code == 2 and "VENUE=SOURCE_ID" in bad.output


def test_index_paths_expand_user(tmp_path, monkeypatch):
    from pathlib import Path

    from citescout.config import IndexConfig, load_settings

    monkeypatch.setenv("HOME", str(tmp_path))
    cfg = IndexConfig(path="~/idx/p.sqlite", vectors="~/v", snapshots="~/s")
    assert cfg.path == Path(tmp_path) / "idx" / "p.sqlite"
    assert cfg.vectors == Path(tmp_path) / "v" and cfg.snapshots == Path(tmp_path) / "s"
    toml = tmp_path / "c.toml"
    toml.write_text('[index]\npath = "~/x.sqlite"\n')
    assert load_settings(toml).index.path == Path(tmp_path) / "x.sqlite"


def test_write_commands_refuse_to_create_database(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "k")
    cfg = str(_config(tmp_path))
    for cmd in (["resolve"], ["fts"], ["graph"], ["external"], ["link-openalex"]):
        r = runner.invoke(app, ["index", *cmd, "--config", cfg])
        assert r.exit_code == 2, (cmd, r.output)
        assert str((tmp_path / "p.sqlite").resolve()) in r.output
        assert "index build" in r.output
    assert not (tmp_path / "p.sqlite").exists()


def test_build_creates_database(tmp_path, monkeypatch):
    monkeypatch.setattr(
        icli,
        "build_from_dblp",
        lambda *a, **kw: SimpleNamespace(papers=0, venues=0, removed=0, reconciled=0),
    )
    cfg = tmp_path / "c.toml"
    cfg.write_text(f'[index]\npath = "{tmp_path / "new" / "p.sqlite"}"\n')
    r = runner.invoke(app, ["index", "build", str(tmp_path), "--config", str(cfg)])
    assert r.exit_code == 0, r.output
    assert (tmp_path / "new" / "p.sqlite").is_file()
