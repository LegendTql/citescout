import json

from typer.testing import CliRunner

from citescout import cli
from citescout.api import auth, feedback
from citescout.api.auth import load_or_create_token, token_ok
from citescout.api.schema import Feedback


def fb(**kw):
    base = {
        "request_id": "r1",
        "slot_id": "s1",
        "candidate_key": "k",
        "action": "accept",
        "client": "mcp",
    }
    return Feedback(**{**base, **kw})


def test_feedback_appends_jsonl_0600(tmp_path):
    p = tmp_path / "d" / "feedback.jsonl"
    feedback.record(fb(), p)
    feedback.record(fb(action="reject", reason="off topic"), p)
    lines = p.read_text().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[1])["reason"] == "off topic"
    assert json.loads(lines[0])["ts"]
    assert p.stat().st_mode & 0o777 == 0o600


def test_feedback_path_respects_xdg(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert feedback.feedback_path() == tmp_path / "citescout" / "feedback.jsonl"
    monkeypatch.delenv("XDG_DATA_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert (
        feedback.feedback_path()
        == tmp_path / ".local" / "share" / "citescout" / "feedback.jsonl"
    )


def test_token_created_once_0600(tmp_path):
    p = tmp_path / "c" / "serve_token"
    a = load_or_create_token(p)
    b = load_or_create_token(p)
    assert a == b and len(a) >= 40
    assert p.stat().st_mode & 0o777 == 0o600


def test_token_path_in_config_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert auth.token_path() == tmp_path / ".config" / "citescout" / "serve_token"


def test_token_ok():
    t = "abc"
    assert token_ok("Bearer " + t, t)
    assert not token_ok("Bearer x", t)
    assert not token_ok(None, t)
    assert not token_ok(t, t)


def test_cli_feedback_records(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    r = CliRunner().invoke(
        cli.app,
        [
            "feedback",
            "--request-id",
            "X",
            "--slot",
            "s1",
            "--candidate",
            "K",
            "--action",
            "insert",
            "--reason",
            "good",
        ],
    )
    assert r.exit_code == 0, r.output
    rec = json.loads((tmp_path / "citescout" / "feedback.jsonl").read_text())
    assert rec["client"] == "cli" and rec["candidate_key"] == "K"
    assert rec["action"] == "insert" and rec["request_id"] == "X"


def test_token_existing_file_reused(tmp_path):
    p = tmp_path / "serve_token"
    p.write_text("existing-token-value\n")
    assert load_or_create_token(p) == "existing-token-value"
    assert p.read_text() == "existing-token-value\n"


def test_token_empty_file_not_returned_empty(tmp_path, monkeypatch):
    monkeypatch.setattr(auth.time, "sleep", lambda s: None)
    p = tmp_path / "serve_token"
    p.write_text("")
    t = load_or_create_token(p)
    assert len(t) >= 40 and p.read_text() == t
    assert p.stat().st_mode & 0o777 == 0o600


def test_token_ok_empty():
    assert token_ok("Bearer ", "") is False
    assert token_ok("Bearer x", "") is False
    assert token_ok("Bearer ", "x") is False


def test_new_dirs_0700_existing_untouched(tmp_path):
    load_or_create_token(tmp_path / "new" / "serve_token")
    assert (tmp_path / "new").stat().st_mode & 0o777 == 0o700
    feedback.record(fb(), tmp_path / "fdir" / "f.jsonl")
    assert (tmp_path / "fdir").stat().st_mode & 0o777 == 0o700
    ex = tmp_path / "ex"
    ex.mkdir()
    ex.chmod(0o755)
    load_or_create_token(ex / "t")
    assert ex.stat().st_mode & 0o777 == 0o755
