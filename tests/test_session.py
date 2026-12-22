import json
import os
import stat

import pytest

from citescout.session import (
    SESSION_VERSION,
    ClaimAnswer,
    Decision,
    Event,
    PaperSession,
    SessionStore,
    describe,
    session_key,
)


def test_key_from_paper_id_or_title_and_authors():
    a = session_key("overleaf:abc123")
    assert a == session_key(" overleaf:abc123 ") and len(a) == 32
    t = session_key(title="Zorp: Fast  Consensus", authors=["Ongaro", "ousterhout"])
    assert t == session_key(
        title="zorp: fast consensus", authors=["ousterhout", "ongaro"]
    )
    assert t != session_key(title="Other", authors=["ongaro"])


def test_round_trip_atomic_and_private(tmp_path):
    store = SessionStore(tmp_path)
    s = store.open(session_key("p1"), title="Zorp")
    assert s.events == [] and s.title == "Zorp"
    s.record(
        Event(
            section="Intro",
            anchor="Raft",
            status="found",
            picks=["raft14: Raft (2014)"],
        )
    )
    s.decide(Decision(action="reject", anchor="Raft", key="paxos", node="p:9"))
    p = store.save(s)
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert not list(tmp_path.glob(".tmp-*"))
    back = store.open(s.key)
    assert back.events[0].anchor == "Raft" and back.stats == {"spots": 1, "rejected": 1}
    assert back.rejected_nodes(" raft ") == {"p:9"}
    assert "Raft: found" in describe(back)
    assert store.clear(s.key) and not store.clear(s.key)


def test_unreadable_file_starts_a_new_session(tmp_path):
    store = SessionStore(tmp_path)
    k = session_key("p2")
    tmp_path.mkdir(exist_ok=True)
    store.path(k).write_text("{not json")
    assert store.open(k).events == []


def test_bad_keys_are_refused(tmp_path):
    with pytest.raises(ValueError):
        SessionStore(tmp_path).path("../../etc/passwd")


def test_events_are_capped_and_the_summary_pointer_follows(monkeypatch):
    import citescout.session as sm

    monkeypatch.setattr(sm, "MAX_EVENTS", 3)
    s = PaperSession(key="ab" * 8)
    for i in range(3):
        s.record(Event(anchor=f"a{i}"))
    s.summary_upto = 2
    s.record(Event(anchor="a3"))
    assert [e.anchor for e in s.events] == ["a1", "a2", "a3"] and s.summary_upto == 1
    assert json.loads(s.model_dump_json())["stats"]["spots"] == 4


def test_session_commands(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from citescout.cli import app

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    main = tmp_path / "main.tex"
    main.write_text("x")
    store = SessionStore()
    s = store.open(session_key(str(main.resolve())), title="Zorp")
    s.record(Event(anchor="Raft", status="found"))
    store.save(s)
    r = CliRunner()
    assert "Zorp" in r.invoke(app, ["session", "list"]).output
    assert "Raft: found" in r.invoke(app, ["session", "show", str(main)]).output
    assert "cleared" in r.invoke(app, ["session", "clear", s.key]).output
    assert r.invoke(app, ["session", "show", s.key]).exit_code == 1


# -- two processes on one paper, old files, unreadable files -------------------------


def _decision(key, action="insert"):
    return Decision(action=action, anchor="Zorp", key=key, node=f"p:{key}", title=key)


@pytest.mark.parametrize("first", ["a", "b"])
def test_two_handles_on_one_paper_both_keep_their_decisions(tmp_path, first):
    """The editor's server and a `cite` run each hold the session. Whoever saves
    last must not wipe what the other one saved."""
    k = "ab" * 16
    a_store, b_store = SessionStore(tmp_path), SessionStore(tmp_path)
    seed = a_store.open(k)
    seed.decide(_decision("seed"))
    a_store.save(seed)

    a, b = a_store.open(k), b_store.open(k)
    a.decide(_decision("from-a"))
    b.decide(_decision("from-b", "reject"))
    order = (
        [(a_store, a), (b_store, b)] if first == "a" else [(b_store, b), (a_store, a)]
    )
    for store, ses in order:
        store.save(ses)
    back = SessionStore(tmp_path).open(k)
    assert sorted(d.key for d in back.decisions) == ["from-a", "from-b", "seed"]
    assert back.stats == {"inserted": 2, "rejected": 1}  # counters add up, once each
    # the one who saved last now holds the other's decision too
    last = order[1][1]
    assert sorted(d.key for d in last.decisions) == ["from-a", "from-b", "seed"]
    # saving again changes nothing (nothing is counted or listed twice)
    for store, ses in order:
        store.save(ses)
    again = SessionStore(tmp_path).open(k)
    assert len(again.decisions) == 3 and again.stats == back.stats


def test_merge_keeps_events_claims_written_keys_and_the_right_summary(tmp_path):
    k = "cd" * 16
    s1, s2 = SessionStore(tmp_path), SessionStore(tmp_path)
    seed = s1.open(k)
    for n in range(3):
        seed.record(Event(anchor=f"old{n}", status="found"))
    s1.save(seed)

    a, b = s1.open(k), s2.open(k)
    # a: records two spots and writes a summary covering the three old ones and one new
    a.record(Event(anchor="a1", status="found"))
    a.record(Event(anchor="a2", status="none_found"))
    a.summary, a.summary_upto = "Old spots and a1.", 4
    a.written_keys.append("zorp20")
    a.claims["c1"] = ClaimAnswer(key="c1", anchor="x", picks=["a"])
    a.prefix_base = {"text": "PAPER", "rest": "r", "bib": {}}
    # b: records a spot and answers another claim
    b.record(Event(anchor="b1", status="found"))
    b.written_keys.append("page21")
    b.claims["c2"] = ClaimAnswer(key="c2", anchor="y", picks=["b"])
    s2.save(b)
    s1.save(a)

    back = SessionStore(tmp_path).open(k)
    anchors = [e.anchor for e in back.events]
    # the summary still covers a prefix: the side that wrote it goes first
    assert anchors == ["old0", "old1", "old2", "a1", "a2", "b1"]
    assert (back.summary, back.summary_upto) == ("Old spots and a1.", 4)
    assert set(back.claims) == {"c1", "c2"}
    assert sorted(back.written_keys) == ["page21", "zorp20"]
    assert back.prefix_base == {"text": "PAPER", "rest": "r", "bib": {}}
    assert back.stats["spots"] == 6

    # the other order: b saves after a; b wrote no summary, so a's is kept as it is
    c = s2.open(k)
    c.record(Event(anchor="c1", status="found"))
    s2.save(c)
    back = SessionStore(tmp_path).open(k)
    assert [e.anchor for e in back.events][-1] == "c1" and back.summary_upto == 4


def test_refresh_takes_in_what_another_process_saved_without_writing(tmp_path):
    k = "ef" * 16
    server, cli = SessionStore(tmp_path), SessionStore(tmp_path)
    live = server.open(k)
    live.decide(_decision("clicked-in-the-editor"))  # not saved yet
    assert server.refresh(live) is False  # nothing stored: nothing to take in

    other = cli.open(k)
    other.written_keys.append("zorp20")
    other.decide(_decision("written-by-cite"))
    cli.save(other)
    before = (tmp_path / f"{k}.json").read_text()
    assert server.refresh(live) is True
    assert (tmp_path / f"{k}.json").read_text() == before  # nothing was written
    assert live.written_keys == ["zorp20"]
    assert [d.key for d in live.decisions] == [
        "written-by-cite",
        "clicked-in-the-editor",
    ]
    assert server.refresh(live) is False  # nothing new since
    server.save(live)
    assert len(SessionStore(tmp_path).open(k).decisions) == 2


def test_a_file_this_version_cannot_read_is_set_aside_never_replaced(tmp_path, caplog):
    import logging

    k = "12" * 16
    store = SessionStore(tmp_path)
    path = tmp_path / f"{k}.json"
    newer = json.dumps({"version": SESSION_VERSION + 1, "key": k, "decisions": ["?"]})
    for content in (newer, "{ not json", json.dumps({"version": 1, "key": "other"})):
        for old in tmp_path.glob("*.unreadable-*"):
            old.unlink()
        path.write_text(content)
        s = store.open(k)
        assert (
            s.decisions == [] and path.read_text() == content
        )  # opening touches nothing
        s.decide(_decision("new"))
        with caplog.at_level(logging.WARNING, logger="citescout.session"):
            store.save(s)
        kept = list(tmp_path.glob(f"{k}.json.unreadable-*"))
        assert len(kept) == 1 and kept[0].read_text() == content
        assert "could not be read" in caplog.text and kept[0].name in caplog.text
        assert [d.key for d in SessionStore(tmp_path).open(k).decisions] == ["new"]
        assert store.list()[0].key == k  # the set-aside file is not listed as a session
        caplog.clear()


def test_a_file_of_an_older_version_is_upgraded_on_reading(tmp_path, monkeypatch):
    import citescout.session as ses

    k = "34" * 16
    store = SessionStore(tmp_path)
    old = PaperSession(key=k, title="Old paper")
    old.decide(_decision("kept"))
    raw = json.loads(old.model_dump_json())
    raw["version"] = 1
    raw["decided"] = raw.pop("decisions")  # how version 1 "used to" name the field
    (tmp_path / f"{k}.json").write_text(json.dumps(raw))

    def to_v2(r):
        r["decisions"] = r.pop("decided")
        return r

    monkeypatch.setattr(ses, "SESSION_VERSION", 3)
    monkeypatch.setattr(ses, "UPGRADES", {1: to_v2, 2: lambda r: r})
    got = store.open(k)
    assert [d.key for d in got.decisions] == ["kept"] and got.title == "Old paper"
    got.version = 3
    store.save(got)
    assert json.loads((tmp_path / f"{k}.json").read_text())["version"] == 3
    assert not list(tmp_path.glob("*.unreadable-*"))
    # a version with no way up is not guessed at
    monkeypatch.setattr(ses, "UPGRADES", {2: lambda r: r})
    assert ses.upgrade({"version": 1, "key": k}) is None
    assert ses.upgrade(["not", "a", "session"]) is None


def test_vs_code_and_cite_name_the_same_folder_and_share_one_session():
    cite = session_key("/home/u/paper")
    assert session_key("vscode:/home/u/paper") == cite
    assert session_key("vscode:/home/u/paper/") == cite
    assert session_key("overleaf:0123456789abcdef01234567") != cite
    assert session_key("/home/u/other") != cite


def test_an_event_one_side_trimmed_away_does_not_come_back(tmp_path):
    k = "56" * 16
    s1, s2 = SessionStore(tmp_path), SessionStore(tmp_path)
    seed = s1.open(k)
    for n in range(4):
        seed.record(Event(anchor=f"e{n}", status="found"))
    s1.save(seed)
    a, b = s1.open(k), s2.open(k)
    # a drops the two oldest events (as the cap on events does) and saves
    a.events = a.events[2:]
    a.record(Event(anchor="a-new", status="found"))
    s1.save(a)
    # b still holds all four old ones; its save must not bring the dropped two back
    b.record(Event(anchor="b-new", status="found"))
    s2.save(b)
    back = SessionStore(tmp_path).open(k)
    assert [e.anchor for e in back.events] == ["e2", "e3", "a-new", "b-new"]


def test_the_file_lock_works_without_fcntl(tmp_path, monkeypatch, caplog):
    """Where the platform has no `fcntl` (Windows) the package must still import and
    run: `msvcrt` is used when it is there, and without either nothing is locked."""
    import logging

    import citescout.filelock as fl

    monkeypatch.setattr(fl, "fcntl", None)
    monkeypatch.setattr(fl, "msvcrt", None)
    monkeypatch.setattr(fl, "_warned", False)
    store = SessionStore(tmp_path)
    s = store.open("78" * 16)
    s.decide(_decision("kept"))
    with caplog.at_level(logging.WARNING, logger="citescout.filelock"):
        store.save(s)
        store.save(s)
    assert caplog.text.count("no file locking on this platform") == 1
    assert [d.key for d in SessionStore(tmp_path).open("78" * 16).decisions] == ["kept"]

    calls = []

    class FakeMsvcrt:
        LK_LOCK, LK_UNLCK = 1, 0

        @staticmethod
        def locking(fd, mode, n):
            calls.append(mode)

    monkeypatch.setattr(fl, "msvcrt", FakeMsvcrt)
    store.save(s)
    assert calls == [1, 0]  # locked, then unlocked
