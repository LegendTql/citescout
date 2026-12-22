"""The `slots` engine mode through the v1 result format: adapters, service, HTTP, CLI."""

import asyncio
import json

import pytest
from fakes import FakeEmbedder, FakeLLM, FakeRecords
from starlette.testclient import TestClient
from test_server import AUTH, BASE, TOKEN, upload, wait_job
from typer.testing import CliRunner

from citescout import cli
from citescout.api.adapters import find_result_from_slots
from citescout.api.schema import FindRequest, FindResult, json_schema
from citescout.api.server import create_app
from citescout.config import Settings
from citescout.models import Paper, Recommendation, ScoreBreakdown
from citescout.pipeline.run import Deps
from citescout.pipeline.slot_run import SentenceSlots
from citescout.pipeline.slots import _SlotsResponse
from citescout.slot_models import CiteSlot, PageSuggestion, SlotCandidate, SlotResult

runner = CliRunner()


@pytest.fixture(autouse=True)
def restore_logging():
    """The CLI sets the citescout logger level; don't leak it into other tests."""
    import logging

    lg = logging.getLogger("citescout")
    level = lg.level
    yield
    lg.setLevel(level)


def cslot(anchor, span, attaches_to="name", role="use", form="single", **kw):
    return CiteSlot(
        id="s1",
        anchor_text=anchor,
        span=span,
        attaches_to=attaches_to,
        role=role,
        thing=kw.pop("thing", anchor),
        property=kw.pop("property", ""),
        form=form,
        **kw,
    )


def rec(key="zorp20", title="Zorp: a fast system for logs"):
    return Recommendation(
        paper=Paper(title=title, year=2020, doi="10.1/zorp", abstract="Zorp."),
        cite_key=key,
        bibtex=f"@misc{{{key}}}",
        verdict="supports",
        reason="r",
        evidence="Zorp.",
        depth="abstract",
        score=ScoreBreakdown(
            recency=0, venue_kind=0, ccf_tier=0, citations=0, local_citations=0, total=1
        ),
    )


def test_every_status_maps_and_spans_are_offset():
    s1 = "We use Zorp."
    s2 = "Caches matter."
    page = PageSuggestion(
        title="Redis docs", url="https://redis.io", raw_reference="r", times_cited=3,
        bibtex="@misc{redis}",
    )  # fmt: skip
    sentences = [
        SentenceSlots(
            sentence=s1,
            offset=0,
            slots=[
                SlotResult(
                    slot=cslot("Zorp", (7, 11)),
                    status="found",
                    candidates=[
                        SlotCandidate(
                            rec=rec(), identity="verified", property_confirmed=True
                        )
                    ],
                )
            ],
        ),
        SentenceSlots(
            sentence=s2,
            offset=13,
            slots=[
                SlotResult(
                    slot=cslot("Caches", (0, 6), "class", "example", form="examples"),
                    status="reuse_existing",
                    candidates=[SlotCandidate(rec=rec("mine"), existing_bib_key="mine")],
                ),
                SlotResult(
                    slot=cslot("Redis", (0, 5), "term", "background"),
                    status="needs_non_paper_source",
                    pages=[page],
                ),
                SlotResult(
                    slot=cslot("ours", (0, 4), "authors", "credit"),
                    status="author_must_supply",
                    notes=["refers to the authors' own earlier work"],
                ),
                SlotResult(slot=cslot("x", (0, 1), "claim", "support"), status="none_needed"),
                SlotResult(slot=cslot("y", (0, 1), "fact", "support"), status="needs_full_text"),
                SlotResult(slot=cslot("z", (0, 1), "described_work", "use"), status="none_found"),
            ],
        ),
    ]  # fmt: skip
    out = find_result_from_slots(s1 + " " + s2, sentences, tokens=5, seconds=0.5)
    assert FindResult.model_validate_json(out.model_dump_json()) == out
    assert [s.status for s in out.slots] == [
        "found",
        "reuse_existing",
        "needs_non_paper_source",
        "author_must_supply",
        "none_needed",
        "needs_full_text",
        "none_found",
    ]
    assert [s.id for s in out.slots] == [f"s{i}" for i in range(1, 8)]
    assert [s.kind for s in out.slots] == [
        "entity", "topic", "term", "entity", "claim", "fact", "claim",
    ]  # fmt: skip
    assert out.slots[0].span == (7, 11)
    assert out.slots[1].span == (13, 19)  # offset by the second sentence
    assert out.slots[0].anchor_text == "Zorp"
    c = out.slots[0].candidates[0]
    assert c.identity == "verified" and c.property_confirmed is True
    assert out.slots[1].candidates[0].existing_bib_key == "mine"
    assert out.slots[0].designated is True and out.slots[1].designated is False
    assert (out.slots[1].need_min, out.slots[1].need_max) == (2, 5)
    assert out.slots[2].page_suggestions[0].url == "https://redis.io"
    assert out.slots[3].notes == ["refers to the authors' own earlier work"]
    assert out.slots[0].attaches_to == "name" and out.slots[0].role == "use"
    assert out.cite_command == "\\cite{zorp20} \\cite{mine}"
    assert out.cost.tokens == 5


def test_reuse_existing_without_candidate_keeps_key_in_notes_and_cite_command():
    sent = SentenceSlots(
        sentence="We use Zorp.",
        offset=0,
        slots=[
            SlotResult(
                slot=cslot("Zorp", (7, 11)),
                status="reuse_existing",
                notes=["the draft's entry zorp20 could not be resolved"],
                existing_key="zorp20",
            )
        ],
    )
    out = find_result_from_slots("We use Zorp.", [sent], tokens=0, seconds=0)
    assert out.cite_command == "\\cite{zorp20}"
    assert out.slots[0].notes.count("existing key: zorp20") == 1


def test_degraded_sources_of_slot_results_are_unioned():
    sent = SentenceSlots(
        sentence="x.",
        offset=0,
        slots=[
            SlotResult(slot=cslot("x", (0, 1)), status="none_found", degraded=["b", "a"]),
            SlotResult(slot=cslot("x", (0, 1)), status="none_found", degraded=["a"]),
        ],
    )  # fmt: skip
    out = find_result_from_slots("x.", [sent], tokens=0, seconds=0)
    assert out.degraded == ["a", "b"]


def test_find_request_accepts_slots_mode():
    assert FindRequest(sentence="x", mode="slots").mode == "slots"
    with pytest.raises(ValueError):
        FindRequest(sentence="x", mode="nope")


def test_schema_status_required_and_new_fields_present():
    d = json_schema()["$defs"]
    slot = d["Slot"]
    assert "status" in slot["required"]
    for f in (
        "designated", "attaches_to", "role", "thing", "property", "form",
        "notes", "page_suggestions",
    ):  # fmt: skip
        assert f in slot["properties"]
    assert {"notes", "page_suggestions"} <= set(slot["required"])
    assert {"identity", "property_confirmed"} <= set(d["Candidate"]["properties"])
    assert "PageSuggestion" in d
    assert d["FindRequest"]["required"] == ["sentence"]
    modes = [
        v
        for b in d["FindRequest"]["properties"]["mode"]["anyOf"]
        for v in b.get("enum", [])
    ]  # mode is optional: null means "the default"
    assert (
        "slots" in modes and d["FindRequest"]["properties"]["mode"]["default"] is None
    )
    assert {"reuse_existing", "author_must_supply", "none_needed"} <= set(
        slot["properties"]["status"]["enum"]
    )


# --- through HTTP, CLI -----------------------------------------------------------

SENT = "We store logs in Zorp."
BIB = "@inproceedings{zorp20, title = {Zorp: a fast system for logs}, year = {2020}}\n"
TEX = "\\documentclass{article}\n\\begin{document}\nHello.\n\\bibliography{refs}\n\\end{document}\n"


def slots_deps(index, slot_json, sentence=SENT):
    def handler(system, user, schema):
        assert schema is _SlotsResponse
        return _SlotsResponse(
            slots=slot_json if isinstance(slot_json, list) else [slot_json]
        )

    rec = FakeRecords([])
    llm = FakeLLM(handler)
    return Deps(
        sources=[],
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=llm,
        judge_llm=llm,
        embedder=FakeEmbedder(),
        index=index,
    )


NAME = {
    "anchor_text": "Zorp",
    "attaches_to": "name",
    "role": "use",
    "thing": "Zorp",
    "property": "",
    "form": "single",
    "needs_citation": True,
}
NOT_NEEDED = {**NAME, "anchor_text": "logs", "needs_citation": False}


def test_http_slots_job_with_project_reuses_the_users_key(tiny_index):
    app = create_app(slots_deps(tiny_index, NAME), Settings(), TOKEN)
    with TestClient(app, base_url=BASE) as c:
        pid = upload(c, {"main.tex": TEX, "refs.bib": BIB}, "main.tex").project_id
        r = c.post(
            "/v1/find",
            json={"sentence": SENT, "mode": "slots", "project_id": pid},
            headers=AUTH,
        )
        assert r.status_code == 202
        st = wait_job(c, r.json()["job_id"])
    assert st.status == "done", st.error
    res = st.result
    assert isinstance(res, FindResult)
    (slot,) = res.slots
    assert slot.status == "reuse_existing" and slot.span == (17, 21)
    key = slot.candidates[0].existing_bib_key if slot.candidates else None
    assert key == "zorp20" or "existing key: zorp20" in slot.notes
    assert res.cite_command == "\\cite{zorp20}"


async def test_cli_slots_json_validates_and_markdown(tiny_index, monkeypatch, tmp_path):
    cfg = tmp_path / "empty.toml"
    cfg.write_text("")
    bib = tmp_path / "refs.bib"
    bib.write_text(BIB)
    monkeypatch.setattr(cli, "build_deps", lambda s: slots_deps(tiny_index, NAME))
    res = await asyncio.to_thread(
        runner.invoke,
        cli.app,
        ["find", "--mode", "slots", "--json", "--project", str(bib), "--config", str(cfg), SENT],
    )  # fmt: skip
    assert res.exit_code == 0, res.output
    out = FindResult.model_validate(json.loads(res.stdout[res.stdout.index("{") :]))
    assert out.slots[0].status == "reuse_existing"
    assert out.cite_command == "\\cite{zorp20}"
    monkeypatch.setattr(cli, "build_deps", lambda s: slots_deps(tiny_index, NOT_NEEDED))
    res = await asyncio.to_thread(
        runner.invoke,
        cli.app,
        ["find", "--mode", "slots", "--config", str(cfg), SENT],
    )
    assert res.exit_code == 0, res.output
    assert "No citation needed" in res.stdout and "none_needed" in res.stdout


def test_markdown_sentences_per_status():
    from citescout.render import slot_to_markdown

    page = PageSuggestion(
        title="Redis docs", url="https://redis.io", raw_reference="r", times_cited=3,
        bibtex="@misc{redis}",
    )  # fmt: skip
    md = slot_to_markdown(
        SlotResult(
            slot=cslot("Zorp", (0, 4)),
            status="reuse_existing",
            candidates=[SlotCandidate(rec=rec("mine"), existing_bib_key="mine")],
        )
    )
    assert "Already in your bibliography: \\cite{mine}" in md
    md = slot_to_markdown(
        SlotResult(
            slot=cslot("ours", (0, 4), "authors", "credit", property="the old system"),
            status="author_must_supply",
        )
    )
    assert "Only you can supply this: the old system" in md
    md = slot_to_markdown(
        SlotResult(slot=cslot("R", (0, 1), "term", "background"), status="needs_non_paper_source", pages=[page])
    )  # fmt: skip
    assert "Usually cited as a page: Redis docs https://redis.io" in md
    md = slot_to_markdown(
        SlotResult(
            slot=cslot("q", (0, 1), "fact", "support", property="p99 is low"),
            status="needs_full_text",
        )
    )
    assert "Could not confirm from abstracts: p99 is low" in md


def test_bib_option_writes_found_candidates_only():
    from citescout.render import slots_to_bib

    sent = SentenceSlots(
        sentence="x.",
        offset=0,
        slots=[
            SlotResult(
                slot=cslot("Zorp", (0, 1)),
                status="found",
                candidates=[SlotCandidate(rec=rec())],
            ),
            SlotResult(
                slot=cslot("Mine", (0, 1)),
                status="reuse_existing",
                candidates=[SlotCandidate(rec=rec("mine"), existing_bib_key="mine")],
            ),
        ],
    )
    assert slots_to_bib([sent]) == "@misc{zorp20}\n"


async def _run_cli(args, monkeypatch, deps, tmp_path):
    cfg = tmp_path / "empty.toml"
    cfg.write_text("")
    monkeypatch.setattr(cli, "build_deps", lambda s: deps)
    return await asyncio.to_thread(
        runner.invoke, cli.app, ["find", *args, "--config", str(cfg), SENT]
    )


async def test_cli_slots_bib_writes_and_project_reads(
    tiny_index, monkeypatch, tmp_path
):
    out = tmp_path / "out.bib"
    proj = tmp_path / "refs.bib"
    proj.write_text(BIB)
    res = await _run_cli(
        ["--mode", "slots", "--project", str(proj), "--bib", str(out)],
        monkeypatch,
        slots_deps(tiny_index, NAME),
        tmp_path,
    )
    assert res.exit_code == 0, res.output
    assert "Already in your bibliography" in res.stdout
    assert out.read_text() == ""  # reuse_existing is never written
    assert proj.read_text() == BIB  # --project is read-only


async def test_cli_project_rejected_outside_slots_and_ignored_options_warn(
    tiny_index, monkeypatch, tmp_path
):
    proj = tmp_path / "refs.bib"
    proj.write_text(BIB)
    res = await _run_cli(
        ["--mode", "pipeline", "--project", str(proj)],
        monkeypatch,
        slots_deps(tiny_index, NAME),
        tmp_path,
    )
    assert (
        res.exit_code == 2 and "--project is only used with --mode slots" in res.output
    )
    res = await _run_cli(
        ["--mode", "slots", "--hops", "2", "--trace", str(tmp_path / "t.md")],
        monkeypatch,
        slots_deps(tiny_index, NOT_NEEDED),
        tmp_path,
    )
    assert res.exit_code == 0, res.output
    assert "--hops is ignored" in res.output and "--trace is ignored" in res.output


# --- no local index --------------------------------------------------------------


async def test_cli_slots_without_index_exits_2(monkeypatch, tmp_path):
    res = await _run_cli(
        ["--mode", "slots"], monkeypatch, slots_deps(None, NAME), tmp_path
    )
    assert res.exit_code == 2
    assert "slots mode needs the local index" in res.output


def test_http_slots_without_index_is_503_at_submit():
    app = create_app(slots_deps(None, NAME), Settings(), TOKEN)
    with TestClient(app, base_url=BASE) as c:
        r = c.post("/v1/find", json={"sentence": SENT, "mode": "slots"}, headers=AUTH)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "no_index"


async def test_mcp_slots_without_index_returns_error():
    from citescout import mcp_server as m

    m.set_context(slots_deps(None, NAME), Settings())
    out = await m.find_citations_tool(SENT, mode="slots")
    assert "slots mode needs the local index" in out["error"]


def test_http_slots_over_cap_fails_the_job(tiny_index):
    from citescout.config import LLMConfig

    paid = LLMConfig(base_url="https://api.example.com/v1", model="m")
    st = Settings(fast_llm=paid, judge_llm=paid, max_paid_claims=1)
    assert st.is_paid()
    app = create_app(
        slots_deps(
            tiny_index, [NAME, {**NAME, "anchor_text": "logs", "thing": "logs"}]
        ),
        st,
        TOKEN,
    )
    with TestClient(app, base_url=BASE) as c:
        r = c.post("/v1/find", json={"sentence": SENT, "mode": "slots"}, headers=AUTH)
        job = wait_job(c, r.json()["job_id"])
    assert job.status == "failed" and job.error.code == "over_cap"


def test_http_finds_of_one_paper_share_a_session_and_feedback_decides(tiny_index):
    import os
    from pathlib import Path

    from citescout.session import SessionStore, session_key

    app = create_app(slots_deps(tiny_index, NAME), Settings(), TOKEN)
    paper = "overleaf:0123456789abcdef01234567"
    tex = TEX.replace("Hello.", "\\title{Logs at scale}\nHello.")
    with TestClient(app, base_url=BASE) as c:
        pid = upload(c, {"main.tex": tex, "refs.bib": ""}, "main.tex").project_id
        results = []
        for _ in range(2):
            r = c.post(
                "/v1/find",
                json={
                    "sentence": SENT,
                    "mode": "slots",
                    "project_id": pid,
                    "paper": paper,
                },
                headers=AUTH,
            )
            st = wait_job(c, r.json()["job_id"])
            assert st.status == "done", st.error
            results.append(st.result)
        slot = results[1].slots[0]
        r = c.post(
            "/v1/feedback",
            json={
                "request_id": results[1].request_id,
                "slot_id": slot.id,
                "candidate_key": "zorp20",
                "action": "reject",
                "client": "overleaf",
            },
            headers=AUTH,
        )
        assert r.status_code == 204
    root = Path(os.environ["XDG_DATA_HOME"]) / "citescout" / "sessions"
    s = SessionStore(root).open(session_key(paper))
    assert len(s.events) == 2 and [e.anchor for e in s.events] == ["Zorp", "Zorp"]
    assert [d.action for d in s.decisions] == ["reject"]


async def test_cli_slots_scan_of_a_directory_keeps_a_session(
    tiny_index, monkeypatch, tmp_path
):
    import os
    from pathlib import Path

    proj = tmp_path / "paper"
    proj.mkdir()
    (proj / "main.tex").write_text(
        "\\documentclass{article}\n\\title{Logs at scale}\n\\begin{document}\n"
        + SENT
        + "\n\\bibliography{refs}\n\\end{document}\n"
    )
    (proj / "refs.bib").write_text(BIB)
    cfg = tmp_path / "empty.toml"
    cfg.write_text("")
    monkeypatch.setattr(cli, "build_deps", lambda s: slots_deps(tiny_index, NAME))
    res = await asyncio.to_thread(
        runner.invoke,
        cli.app,
        ["scan", "--mode", "slots", "--config", str(cfg), str(proj)],
    )
    assert res.exit_code == 0, res.output
    root = Path(os.environ["XDG_DATA_HOME"]) / "citescout" / "sessions"
    assert len(list(root.glob("*.json"))) == 1


def test_http_scan_with_auto_cite_returns_the_engines_choice(tiny_index):
    app = create_app(slots_deps(tiny_index, NAME), Settings(), TOKEN)
    tex = TEX.replace("Hello.", SENT)
    with TestClient(app, base_url=BASE) as c:
        pid = upload(c, {"main.tex": tex, "refs.bib": BIB}, "main.tex").project_id
        out = {}
        for level in (False, True):
            r = c.post(
                "/v1/scan",
                json={
                    "project_id": pid,
                    "mode": "slots",
                    "max_claims": 3,
                    "max_audit": 0,
                    "auto_cite": level,
                },
                headers=AUTH,
            )
            st = wait_job(c, r.json()["job_id"])
            assert st.status == "done", st.error
            out[level] = [s for i in st.result.issues for s in i.slots]
    assert out[False] and all(s.auto_keys == [] for s in out[False])
    chosen = [s for s in out[True] if s.auto_keys]
    assert [(s.status, s.auto_keys, s.auto_reason) for s in chosen] == [
        ("reuse_existing", ["zorp20"], "certain")
    ]


def _cite_project(tmp_path):
    proj = tmp_path / "paper"
    (proj / "sec").mkdir(parents=True)
    (proj / "main.tex").write_text(
        "\\documentclass{article}\n\\title{Logs at scale}\n\\begin{document}\n"
        "\\begin{abstract}We store logs in Zorp for a long time.\\end{abstract}\n"
        "\\input{sec/intro}\n\\bibliography{refs}\n\\end{document}\n"
    )
    (proj / "sec" / "intro.tex").write_text(SENT + "\n")
    (proj / "refs.bib").write_text(BIB)
    return proj


async def _cite(args, monkeypatch, tiny_index, tmp_path):
    cfg = tmp_path / "empty.toml"
    cfg.write_text("")
    deps = slots_deps(tiny_index, NAME)

    async def keep_open():  # several commands share the test's index
        return None

    monkeypatch.setattr(deps, "aclose", keep_open)
    monkeypatch.setattr(cli, "build_deps", lambda s: deps)
    return await asyncio.to_thread(
        runner.invoke, cli.app, ["cite", *args, "--config", str(cfg)]
    )


async def test_cli_cite_writes_the_citation_reports_and_undoes(
    tiny_index, monkeypatch, tmp_path
):
    proj = _cite_project(tmp_path)
    intro = proj / "sec" / "intro.tex"
    dry = await _cite(
        [str(intro), "--yes", "--dry-run"], monkeypatch, tiny_index, tmp_path
    )
    assert dry.exit_code == 0, dry.output
    assert "+We store logs in Zorp~\\cite{zorp20}." in dry.output
    assert intro.read_text() == SENT + "\n"  # a dry run writes nothing to the paper
    res = await _cite([str(intro), "--yes"], monkeypatch, tiny_index, tmp_path)
    assert res.exit_code == 0, res.output
    assert intro.read_text() == "We store logs in Zorp~\\cite{zorp20}.\n"
    assert (proj / "refs.bib").read_text() == BIB  # the key was already there
    assert (
        "\\cite" not in (proj / "main.tex").read_text()
    )  # the abstract is never cited
    report = (proj / ".citescout" / "report.md").read_text()
    assert (
        "Citations inserted: **1** (1 certain)" in report
        and "key already in your .bib" in report
    )
    assert "Citations inserted: 1 (1 certain)" in res.output and "Report:" in res.output
    again = await _cite([str(intro), "--yes"], monkeypatch, tiny_index, tmp_path)
    assert "nothing to do" in again.output and intro.read_text().count("\\cite") == 1
    undo = await _cite(["--undo", str(proj)], monkeypatch, tiny_index, tmp_path)
    assert undo.exit_code == 0 and intro.read_text() == SENT + "\n"


async def test_cli_cite_asks_before_spending_and_rejects_bad_paths(
    tiny_index, monkeypatch, tmp_path
):
    proj = _cite_project(tmp_path)
    no = await _cite(
        [str(proj)], monkeypatch, tiny_index, tmp_path
    )  # no --yes, no input: declined
    assert no.exit_code == 1 and "cancelled; nothing was spent" in no.output
    assert (proj / "sec" / "intro.tex").read_text() == SENT + "\n"
    bad = await _cite(
        [str(proj / "refs.bib"), "--yes"], monkeypatch, tiny_index, tmp_path
    )
    assert bad.exit_code == 2 and "must be .tex files" in bad.output
    none = await _cite(["--undo", str(proj)], monkeypatch, tiny_index, tmp_path)
    assert none.exit_code == 2 and "no CiteScout backup" in none.output


async def test_cli_cite_interrupted_keeps_its_work_and_apply_writes_it(
    tiny_index, monkeypatch, tmp_path
):
    proj = _cite_project(tmp_path)
    intro = proj / "sec" / "intro.tex"
    second = "We also keep all of the traces in Zorp."
    intro.write_text(SENT + "\n\n" + second + "\n")
    state = {"calls": 0, "interrupt": True}

    def handler(system, user, schema):
        assert schema is _SlotsResponse
        state["calls"] += 1
        if state["interrupt"] and state["calls"] == 2:
            raise state.get(
                "stop", KeyboardInterrupt
            )  # Ctrl-C during the second sentence
        return _SlotsResponse(slots=[NAME])

    rec = FakeRecords([])
    llm = FakeLLM(handler)
    deps = Deps(
        sources=[],
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=llm,
        judge_llm=llm,
        embedder=FakeEmbedder(),
        index=tiny_index,
    )

    async def keep_open():
        return None

    monkeypatch.setattr(deps, "aclose", keep_open)
    monkeypatch.setattr(cli, "build_deps", lambda s: deps)
    cfg = tmp_path / "empty.toml"
    cfg.write_text("")

    async def cite(*args):
        return await asyncio.to_thread(
            runner.invoke, cli.app, ["cite", str(intro), *args, "--config", str(cfg)]
        )

    cut = await cite("--yes")
    assert cut.exit_code == 130, cut.output
    assert "Interrupted. Nothing was written to your paper." in cut.output
    assert "Kept: 1 sentence analyses" in cut.output and "--apply" in cut.output
    assert "\\cite" not in intro.read_text()

    # a required service that does not come back stops the run the same way
    from citescout.llm import ServiceGone

    state["calls"] = 1
    state["stop"] = ServiceGone("the embedding server did not answer for 300 s")
    gone = await cite("--yes")
    assert gone.exit_code == 130, gone.output
    assert "Stopped: the embedding server did not answer for 300 s." in gone.output
    assert (
        "Kept: 1 sentence analyses" in gone.output and "\\cite" not in intro.read_text()
    )

    # --apply: what is finished is written, nothing more is run
    state["interrupt"] = False
    before = state["calls"]
    done = await cite("--apply")
    assert done.exit_code == 0, done.output
    assert "Kept from earlier runs of this paper: 1 sentence analyses" in done.output
    assert state["calls"] == before  # no model call
    text = intro.read_text()
    assert text.count("\\cite{zorp20}") == 1 and text.splitlines()[0].endswith(
        "Zorp~\\cite{zorp20}."
    )
    assert second in text  # the unfinished sentence is untouched

    # the same command again finishes the rest
    rest = await cite("--yes")
    assert rest.exit_code == 0, rest.output
    assert intro.read_text().count("\\cite{zorp20}") == 2
    # everything is cited now: nothing is left to do, with or without --fresh
    nothing = await cite("--apply")
    assert nothing.exit_code == 0 and "nothing to do" in nothing.output
    before = state["calls"]
    fresh = await cite("--yes", "--fresh")
    assert fresh.exit_code == 0 and "nothing to do" in fresh.output
    assert state["calls"] == before


async def test_cli_cite_dry_run_leaves_no_inserted_decision_and_a_real_run_records_them(
    tiny_index, monkeypatch, tmp_path
):
    import os
    from pathlib import Path

    from citescout.session import SessionStore, session_key

    proj = _cite_project(tmp_path)
    intro = proj / "sec" / "intro.tex"
    sessions = Path(os.environ["XDG_DATA_HOME"]) / "citescout" / "sessions"

    def session():
        return SessionStore(sessions).open(session_key(str(proj.resolve())))

    dry = await _cite(
        [str(intro), "--yes", "--dry-run"], monkeypatch, tiny_index, tmp_path
    )
    assert dry.exit_code == 0, dry.output
    assert session().inserted_nodes() == [] and not session().decisions
    # the dry run's finished work is kept: the real run after it analyses nothing again
    real = await _cite([str(intro), "--yes"], monkeypatch, tiny_index, tmp_path)
    assert real.exit_code == 0, real.output
    assert "Kept from earlier runs of this paper: 1 sentence analyses" in real.output
    assert "\\cite{zorp20}" in intro.read_text()


async def test_cli_cite_settles_the_bib_before_spending(
    tiny_index, monkeypatch, tmp_path
):
    proj = _cite_project(tmp_path)
    (proj / "other.bib").write_text(BIB)
    (proj / "main.tex").write_text(
        (proj / "main.tex")
        .read_text()
        .replace("\\bibliography{refs}", "\\bibliography{refs,other}")
    )
    res = await _cite(
        [str(proj / "sec" / "intro.tex"), "--yes"], monkeypatch, tiny_index, tmp_path
    )
    assert (
        res.exit_code == 2
        and "several .bib files" in res.output
        and "--bib" in res.output
    )
    assert "Kept" not in res.output  # it stopped before running anything
    ok = await _cite(
        [str(proj / "sec" / "intro.tex"), "--yes", "--bib", str(proj / "refs.bib")],
        monkeypatch,
        tiny_index,
        tmp_path,
    )
    assert ok.exit_code == 0, ok.output


async def test_cli_cite_stops_itself_above_its_spending_limit(
    tiny_index, monkeypatch, tmp_path
):
    import asyncio as _asyncio

    from citescout import llm as llm_mod

    proj = _cite_project(tmp_path)
    intro = proj / "sec" / "intro.tex"
    monkeypatch.setattr(cli, "PROGRESS_EVERY", 0.02)

    def handler(system, user, schema):
        llm_mod.record_tokens(5_000_000)  # far more than the estimate
        return _SlotsResponse(slots=[NAME])

    class SlowLLM(FakeLLM):
        async def complete_json(self, system, user, schema):
            out = await super().complete_json(system, user, schema)
            await _asyncio.sleep(0.5)
            return out

    rec = FakeRecords([])
    llm = SlowLLM(handler)
    deps = Deps(
        sources=[],
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=llm,
        judge_llm=llm,
        embedder=FakeEmbedder(),
        index=tiny_index,
    )

    async def keep_open():
        return None

    monkeypatch.setattr(deps, "aclose", keep_open)
    monkeypatch.setattr(cli, "build_deps", lambda s: deps)
    cfg = tmp_path / "paid.toml"
    cfg.write_text(
        '[fast_llm]\nbase_url = "https://api.deepseek.com"\nmodel = "deepseek-flash"\napi_key_env = "X"\n'
    )
    res = await _asyncio.to_thread(
        runner.invoke,
        cli.app,
        ["cite", str(intro), "--yes", "--max-usd", "0.01", "--config", str(cfg)],
    )
    assert res.exit_code == 130, res.output
    assert "more than its limit of $0.01 (--max-usd)" in res.output
    assert (
        "Nothing was written to your paper." in res.output
        and "\\cite" not in intro.read_text()
    )


async def test_cli_cite_second_run_does_not_pay_again_for_what_stayed_open(
    tiny_index, monkeypatch, tmp_path
):
    import os
    from pathlib import Path

    from citescout.session import SessionStore, session_key

    proj = _cite_project(tmp_path)
    intro = proj / "sec" / "intro.tex"
    open_sentence = "We also keep all of the traces in Quux."
    intro.write_text(SENT + "\n\n" + open_sentence + "\n")
    quux = {**NAME, "anchor_text": "Quux", "thing": "Quux"}
    calls: list[str] = []

    def handler(system, user, schema):
        assert schema is _SlotsResponse
        calls.append(user)
        return _SlotsResponse(slots=[quux if "Quux" in user.split("\n")[-1] else NAME])

    rec = FakeRecords([])
    llm = FakeLLM(handler)
    deps = Deps(
        sources=[],
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=llm,
        judge_llm=llm,
        embedder=FakeEmbedder(),
        index=tiny_index,
    )

    async def keep_open():
        return None

    monkeypatch.setattr(deps, "aclose", keep_open)
    monkeypatch.setattr(cli, "build_deps", lambda s: deps)
    cfg = tmp_path / "empty.toml"
    cfg.write_text("")

    async def cite(*args):
        return await asyncio.to_thread(
            runner.invoke, cli.app, ["cite", str(intro), *args, "--config", str(cfg)]
        )

    first = await cite("--yes")
    assert first.exit_code == 0, first.output
    text = intro.read_text()
    assert "Zorp~\\cite{zorp20}." in text and open_sentence in text
    n_first = len(calls)
    assert n_first >= 2

    # the same command again: the open spot is answered from what the first run kept
    again = await cite("--yes")
    assert again.exit_code == 0, again.output
    assert "Kept from earlier runs of this paper" in again.output
    assert len(calls) == n_first  # no model call
    assert intro.read_text() == text

    # an entry CiteScout itself wrote into the .bib changes nothing ...
    # (in one process the session is shared, so the test changes the live one)
    from citescout.api.sessions import live_session

    sessions = Path(os.environ["XDG_DATA_HOME"]) / "citescout" / "sessions"
    store = SessionStore(sessions)
    ses = live_session(session_key(str(proj.resolve())), store)
    ses.written_keys.append("ours21")
    store.save(ses)
    bib = proj / "refs.bib"
    bib.write_text(bib.read_text() + "@misc{ours21, title = {A page we wrote}}\n")
    ours = await cite("--yes")
    assert ours.exit_code == 0 and len(calls) == n_first

    # ... an entry the author adds does: the open spot is looked at again
    bib.write_text(bib.read_text() + "@misc{theirs22, title = {Added by hand}}\n")
    theirs = await cite("--yes")
    assert theirs.exit_code == 0 and len(calls) > n_first

    # --fresh: everything open is searched again
    n = len(calls)
    fresh = await cite("--yes", "--fresh")
    assert fresh.exit_code == 0 and len(calls) > n


def test_http_an_inserted_reference_does_not_change_the_start_of_the_prompts(
    tiny_index,
):
    """The editor uploads the project again after every insert. The paper context at
    the start of each prompt must stay the very same text (the provider's prefix
    cache keys on it); the new entry follows at the end of the system prompt."""
    from citescout.llm import with_delta, with_prefix
    from citescout.pipeline.paper_memory import DELTA_HEAD

    deps = slots_deps(tiny_index, NAME)
    plain = deps.fast_llm.handler
    sent: list[str] = []

    def handler(system, user, schema):
        # the fake gets the bare instructions; the real client sends this
        sent.append(with_delta(with_prefix(system)))
        return plain(system, user, schema)

    deps.fast_llm.handler = handler
    app = create_app(deps, Settings(), TOKEN)
    paper = "overleaf:aaaaaaaaaaaaaaaaaaaaaaaa"
    tex = TEX.replace("Hello.", "\\title{Logs at scale}\nHello.")
    more = "@misc{aardvark21, title = {Aardvark: an earlier store}, year = {2021}}\n"
    systems = []
    with TestClient(app, base_url=BASE) as c:
        for bib, sentence in ((BIB, SENT), (more + BIB, "We store traces in Zorp.")):
            pid = upload(c, {"main.tex": tex, "refs.bib": bib}, "main.tex").project_id
            r = c.post(
                "/v1/find",
                json={
                    "sentence": sentence,
                    "mode": "slots",
                    "project_id": pid,
                    "paper": paper,
                },
                headers=AUTH,
            )
            st = wait_job(c, r.json()["job_id"])
            assert st.status == "done", st.error
            systems.append(sent[-1])
    first, second = systems
    assert first.startswith("# The paper being written") and DELTA_HEAD not in first
    assert "[zorp20]" in first and "aardvark21" not in first
    # the new key sorts before the old one, yet nothing before the end changed
    assert second.startswith(first)
    tail = second[len(first) :].strip().splitlines()
    assert tail[0] == DELTA_HEAD
    assert tail[-1] == "- [aardvark21] Aardvark: an earlier store (2021)"


async def test_cli_cite_on_one_file_keeps_what_a_run_on_another_file_left(
    tiny_index, monkeypatch, tmp_path
):
    """`cite` takes the files to work on. A run on one section must not forget what an
    earlier run kept for another section."""
    proj = _cite_project(tmp_path)
    intro = proj / "sec" / "intro.tex"
    back = proj / "sec" / "back.tex"
    intro.write_text("We keep all of the traces in Quux.\n")
    back.write_text("We also compare our design with Frob.\n")
    main = proj / "main.tex"
    main.write_text(
        main.read_text().replace(
            "\\input{sec/intro}", "\\input{sec/intro}\n\\input{sec/back}"
        )
    )
    calls: list[str] = []

    def handler(system, user, schema):
        assert schema is _SlotsResponse
        calls.append(user)
        last = user.split("\n")[-1]
        thing = "Quux" if "Quux" in last else "Frob"
        return _SlotsResponse(slots=[{**NAME, "anchor_text": thing, "thing": thing}])

    rec = FakeRecords([])
    llm = FakeLLM(handler)
    deps = Deps(
        sources=[],
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=llm,
        judge_llm=llm,
        embedder=FakeEmbedder(),
        index=tiny_index,
    )

    async def keep_open():
        return None

    monkeypatch.setattr(deps, "aclose", keep_open)
    monkeypatch.setattr(cli, "build_deps", lambda s: deps)
    cfg = tmp_path / "empty.toml"
    cfg.write_text("")

    async def cite(path):
        return await asyncio.to_thread(
            runner.invoke, cli.app, ["cite", str(path), "--yes", "--config", str(cfg)]
        )

    a = await cite(intro)
    assert a.exit_code == 0, a.output
    n_a = len(calls)
    b = await cite(back)
    assert b.exit_code == 0, b.output
    n_b = len(calls)
    assert n_a >= 1 and n_b > n_a
    # the first file again: everything about it is still kept
    again = await cite(intro)
    assert again.exit_code == 0, again.output
    assert len(calls) == n_b


def test_http_feedback_after_a_server_restart_still_reaches_the_session(tiny_index):
    """An Insert / Reject clicked on a result that was shown before the server was
    restarted must still be recorded in the paper's session."""
    import os
    from pathlib import Path

    from citescout.api import sessions as live
    from citescout.session import SessionStore, session_key

    paper = "overleaf:bbbbbbbbbbbbbbbbbbbbbbbb"
    tex = TEX.replace("Hello.", "\\title{Logs at scale}\nHello.")

    def find(c):
        pid = upload(c, {"main.tex": tex, "refs.bib": ""}, "main.tex").project_id
        r = c.post(
            "/v1/find",
            json={"sentence": SENT, "mode": "slots", "project_id": pid, "paper": paper},
            headers=AUTH,
        )
        st = wait_job(c, r.json()["job_id"])
        assert st.status == "done", st.error
        return st.result

    with TestClient(
        create_app(slots_deps(tiny_index, NAME), Settings(), TOKEN), base_url=BASE
    ) as c:
        shown = find(c)
    # the restart: everything the server held in memory is gone
    live._RESULTS.clear()
    live._LIVE.clear()
    with TestClient(
        create_app(slots_deps(tiny_index, NAME), Settings(), TOKEN), base_url=BASE
    ) as c:
        r = c.post(
            "/v1/feedback",
            json={
                "request_id": shown.request_id,
                "slot_id": shown.slots[0].id,
                "candidate_key": "zorp20",
                "action": "reject",
                "client": "overleaf",
            },
            headers=AUTH,
        )
        assert r.status_code == 204
    root = Path(os.environ["XDG_DATA_HOME"]) / "citescout" / "sessions"
    s = SessionStore(root).open(session_key(paper))
    assert [(d.action, d.key, d.anchor) for d in s.decisions] == [
        ("reject", "zorp20", "Zorp")
    ]
    # the file is named by a hash of the id, and a made-up id is simply unknown
    assert all(len(p.stem) == 32 for p in (root / "requests").glob("*.json"))
    assert live._kept_request(root, "../../etc/passwd") is None


def test_http_a_request_sees_what_a_cite_run_saved_meanwhile(tiny_index):
    """The server keeps a paper's session in memory. What another process saved
    (a `citescout cite` run on the same paper) is taken in at the next request and
    is not overwritten by the server's next save."""
    import os
    from pathlib import Path

    from citescout.session import Decision, SessionStore, session_key

    paper = "overleaf:cccccccccccccccccccccccc"
    tex = TEX.replace("Hello.", "\\title{Logs at scale}\nHello.")
    root = Path(os.environ["XDG_DATA_HOME"]) / "citescout" / "sessions"
    with TestClient(
        create_app(slots_deps(tiny_index, NAME), Settings(), TOKEN), base_url=BASE
    ) as c:
        for n in range(2):
            pid = upload(c, {"main.tex": tex, "refs.bib": ""}, "main.tex").project_id
            r = c.post(
                "/v1/find",
                json={
                    "sentence": SENT,
                    "mode": "slots",
                    "project_id": pid,
                    "paper": paper,
                },
                headers=AUTH,
            )
            assert wait_job(c, r.json()["job_id"]).status == "done"
            if n == 0:  # "another process" writes into the same paper's session
                other = SessionStore(root)
                ses = other.open(session_key(paper))
                ses.written_keys.append("written-by-cite")
                ses.decide(Decision(action="insert", key="written-by-cite", node="p:9"))
                other.save(ses)
    back = SessionStore(root).open(session_key(paper))
    assert back.written_keys == ["written-by-cite"]
    assert [d.key for d in back.decisions] == ["written-by-cite"]
    assert len(back.events) == 2  # and both of the server's spots are there too


# -- the shared run layer: every front-end keeps work and has a spend stop ------------


def _scan(c, pid, paper, **more):
    r = c.post(
        "/v1/scan",
        json={
            "project_id": pid,
            "mode": "slots",
            "max_claims": 5,
            "max_audit": 0,
            "paper": paper,
            **more,
        },
        headers=AUTH,
    )
    return wait_job(c, r.json()["job_id"])


def _counting_deps(tiny_index, thing="Quux"):
    """Deps whose slot analysis names `thing` (found nowhere: the spot stays open) and
    counts the model calls."""
    calls: list[str] = []
    slot = {**NAME, "anchor_text": thing, "thing": thing}

    def handler(system, user, schema):
        assert schema is _SlotsResponse
        calls.append(user)
        return _SlotsResponse(slots=[slot])

    rec = FakeRecords([])
    llm = FakeLLM(handler)
    deps = Deps(
        sources=[],
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=llm,
        judge_llm=llm,
        embedder=FakeEmbedder(),
        index=tiny_index,
    )
    return deps, calls


def test_http_a_repeated_scan_reuses_kept_work_and_fresh_searches_again(tiny_index):
    deps, calls = _counting_deps(tiny_index)
    paper = "overleaf:dddddddddddddddddddddddd"
    tex = TEX.replace(
        "Hello.", "\\title{Logs at scale}\nWe keep all the traces in Quux."
    )
    with TestClient(create_app(deps, Settings(), TOKEN), base_url=BASE) as c:
        pid = upload(c, {"main.tex": tex, "refs.bib": BIB}, "main.tex").project_id
        first = _scan(c, pid, paper)
        assert first.status == "done", first.error
        n = len(calls)
        assert n >= 1
        # "Scan this file" again, nothing changed: no model call at all
        again = _scan(c, pid, paper)
        assert again.status == "done" and len(calls) == n
        assert [i.sentence for i in again.result.issues] == [
            i.sentence for i in first.result.issues
        ]
        # the one-click setting does not split the kept work ...
        marked = _scan(c, pid, paper, auto_cite=True)
        assert marked.status == "done" and len(calls) == n
        # ... and `fresh` searches everything again
        fresh = _scan(c, pid, paper, fresh=True)
        assert fresh.status == "done" and len(calls) > n


def test_http_scan_is_stopped_when_it_has_used_more_than_its_limit(
    tiny_index, monkeypatch
):
    import asyncio as _asyncio

    from citescout import llm as llm_mod
    from citescout.api import service

    monkeypatch.setattr(service, "SPEND_CHECK_EVERY", 0.02)
    slot = {**NAME, "anchor_text": "Quux", "thing": "Quux"}

    def handler(system, user, schema):
        llm_mod.record_tokens(5_000_000)  # far more than any estimate
        return _SlotsResponse(slots=[slot])

    class SlowLLM(FakeLLM):
        async def complete_json(self, system, user, schema):
            out = await super().complete_json(system, user, schema)
            await _asyncio.sleep(0.5)
            return out

    rec = FakeRecords([])
    llm = SlowLLM(handler)
    deps = Deps(
        sources=[],
        openalex=rec,
        arxiv=rec,
        crossref=rec,
        dblp=rec,
        fast_llm=llm,
        judge_llm=llm,
        embedder=FakeEmbedder(),
        index=tiny_index,
    )
    paid = Settings()
    paid.fast_llm.base_url = "https://api.deepseek.com"
    paid.fast_llm.model = "deepseek-flash"
    paper = "overleaf:eeeeeeeeeeeeeeeeeeeeeeee"
    tex = TEX.replace(
        "Hello.",
        "\\title{Logs at scale}\nWe keep all the traces in Quux. "
        "We also compare it with Frob.",
    )
    with TestClient(create_app(deps, paid, TOKEN), base_url=BASE) as c:
        pid = upload(c, {"main.tex": tex, "refs.bib": BIB}, "main.tex").project_id
        st = _scan(c, pid, paper, max_usd=0.01)
    assert st.status == "failed" and st.error.code == "over_budget", st
    assert "more than its limit of $0.01" in st.error.message
    assert "scan again to continue" in st.error.message


async def test_cite_and_an_editor_scan_share_their_kept_work(
    tiny_index, monkeypatch, tmp_path
):
    """The same paper, first `citescout cite` (one-click on), then a scan from the
    editor (one-click off): the spot `cite` left open is not searched again."""
    proj = _cite_project(tmp_path)
    intro = proj / "sec" / "intro.tex"
    intro.write_text("We keep all the traces in Quux.\n")
    deps, calls = _counting_deps(tiny_index)

    async def keep_open():
        return None

    monkeypatch.setattr(deps, "aclose", keep_open)
    monkeypatch.setattr(cli, "build_deps", lambda s: deps)
    cfg = tmp_path / "empty.toml"
    cfg.write_text("")
    res = await asyncio.to_thread(
        runner.invoke, cli.app, ["cite", str(intro), "--yes", "--config", str(cfg)]
    )
    assert res.exit_code == 0, res.output
    n = len(calls)
    assert n >= 1
    files = {
        "main.tex": (proj / "main.tex").read_text(),
        "sec/intro.tex": intro.read_text(),
        "refs.bib": (proj / "refs.bib").read_text(),
    }

    def editor_scan():
        with TestClient(create_app(deps, Settings(), TOKEN), base_url=BASE) as c:
            pid = upload(c, files, "main.tex").project_id
            # the editor names the paper by the same id `cite` derives (its folder)
            # and scans the same file ("Scan this file")
            return _scan(c, pid, str(proj.resolve()), only="sec/intro.tex")

    st = await asyncio.to_thread(editor_scan)
    assert st.status == "done", st.error
    assert len(calls) == n


def test_run_behaviour_lives_in_the_shared_layer():
    """`cite` and the API get the journal, the run scope and the spend stop from
    `citescout.runs`; neither has its own copy. Evaluation uses none of it: a measured
    run computes everything itself."""
    import inspect

    from citescout import cli as cli_mod
    from citescout import runs
    from citescout.api import service
    from citescout.evaluation import whole_paper

    for mod in (cli_mod, service):
        src = inspect.getsource(mod)
        assert "Journal(" not in src and "index_stamp(" not in src, mod.__name__
        assert "runs.open_journal" in src and "runs.guarded_scan" in src, mod.__name__
    assert "Journal(" in inspect.getsource(runs)
    ev = inspect.getsource(whole_paper)
    assert "journal" not in ev.lower() and "citescout.runs" not in ev
    assert "guarded_scan" not in ev
