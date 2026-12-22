"""Find scoped to the paper a file belongs to (`FindRequest.file`)."""

from test_scan import make_deps
from test_server import AUTH, SENTENCE, make_client, upload, wait_job

from citescout.api.schema import FindRequest
from citescout.pipeline.context import build_project_context

PAPER = (
    "\\documentclass{article}\n\\title{%s}\n\\begin{document}\n"
    "\\input{sections/intro}\n\\bibliography{refs}\n\\end{document}\n"
)
GCL = "@inproceedings{gcl, title = {garbage collection latency}, year = {2020}}\n"
OTHER = "@inproceedings{zz, title = {something else}, year = {2020}}\n"


def two_papers():
    """The key `gcl` is only in A/refs.bib."""
    return {
        "A/main.tex": PAPER % "Alpha caches",
        "A/sections/intro.tex": "Hello alpha. See \\cite{gcl}.\n",
        "A/refs.bib": GCL,
        "B/main.tex": PAPER % "Beta collectors",
        "B/sections/intro.tex": "Hello beta.\n",
        "B/refs.bib": OTHER,
    }


def test_find_request_file_is_optional():
    assert FindRequest(sentence="x").file is None
    assert FindRequest(sentence="x", file="A/sections/intro.tex").file


def test_context_of_the_paper_of_the_file_only():
    files = two_papers()
    b = build_project_context(files, "A/main.tex", file="B/sections/intro.tex")
    assert set(b.entries) == {"zz"} and b.notes == []
    a = build_project_context(files, "B/main.tex", file="A/sections/intro.tex")
    assert set(a.entries) == {"gcl"} and a.cited_after == {}
    whole = build_project_context(files, "A/main.tex")
    assert set(whole.entries) == {"gcl"}


def test_context_unknown_or_ambiguous_file_falls_back_with_a_note():
    files = two_papers()
    ctx = build_project_context(files, "A/main.tex", file="nope.tex")
    assert set(ctx.entries) == {"gcl"}
    assert ctx.notes == ["could not tell which paper nope.tex belongs to"]
    ctx = build_project_context(files, "A/main.tex", file="intro.tex")
    assert ctx.notes == ["could not tell which paper intro.tex belongs to"]


def keys_of(st):
    return [
        (c.title, c.existing_bib_key)
        for s in st.result.slots
        for c in s.candidates
        if c.title == "Garbage collection latency"
        or c.title.lower() == "garbage collection latency"
    ]


def find(client, pid, **extra):
    r = client.post(
        "/v1/find",
        json={"sentence": SENTENCE, "project_id": pid, **extra},
        headers=AUTH,
    )
    assert r.status_code == 202, r.text
    st = wait_job(client, r.json()["job_id"])
    assert st.status == "done", st.error
    return st


def test_http_find_is_scoped_to_the_papers_bibliography(tiny_index):
    mode = "pipeline"
    client = make_client(make_deps(tiny_index))
    with client:
        pid = upload(client, two_papers(), "A/main.tex").project_id
        b = find(client, pid, mode=mode, file="B/sections/intro.tex")
        cands = [c for s in b.result.slots for c in s.candidates]
        assert all(c.existing_bib_key is None for c in cands)
        assert all(s.status != "reuse_existing" for s in b.result.slots)
        a = find(client, pid, mode=mode, file="A/sections/intro.tex")
        ca = [c for s in a.result.slots for c in s.candidates]
        assert any(c.existing_bib_key == "gcl" for c in ca)
        none = find(client, pid, mode=mode)
        cn = [c for s in none.result.slots for c in s.candidates]
        assert any(c.existing_bib_key == "gcl" for c in cn)


def test_http_slots_find_reuses_only_the_papers_own_key(tiny_index):
    from test_slots_api import NAME, SENT, slots_deps

    zorp = "@inproceedings{zorp20, title = {Zorp: a fast system for logs}, year = {2020}}\n"
    files = {**two_papers(), "A/refs.bib": zorp}
    with make_client(slots_deps(tiny_index, NAME)) as client:
        pid = upload(client, files, "A/main.tex").project_id

        def go(**extra):
            r = client.post(
                "/v1/find",
                json={"sentence": SENT, "mode": "slots", "project_id": pid, **extra},
                headers=AUTH,
            )
            st = wait_job(client, r.json()["job_id"])
            assert st.status == "done", st.error
            return st.result

        in_a = go(file="A/sections/intro.tex")
        assert [s.status for s in in_a.slots] == ["reuse_existing"]
        assert in_a.cite_command == "\\cite{zorp20}"
        in_b = go(file="B/sections/intro.tex")
        assert all(s.status != "reuse_existing" for s in in_b.slots)
        assert "zorp20" not in in_b.cite_command
        assert all(c.existing_bib_key is None for s in in_b.slots for c in s.candidates)
        assert go().slots[0].status == "reuse_existing"
        unknown = go(file="C/x.tex")
        assert unknown.slots[0].status == "reuse_existing"
        assert "could not tell which paper C/x.tex belongs to" in unknown.slots[0].notes


def test_http_find_unknown_file_notes_and_uses_the_whole_project(tiny_index):
    client = make_client(make_deps(tiny_index))
    with client:
        pid = upload(client, two_papers(), "A/main.tex").project_id
        st = find(client, pid, mode="pipeline", file="C/x.tex")
        note = "could not tell which paper C/x.tex belongs to"
        assert all(note in s.notes for s in st.result.slots)
        cands = [c for s in st.result.slots for c in s.candidates]
        assert any(c.existing_bib_key == "gcl" for c in cands)


def test_service_gives_finds_and_scans_of_a_project_its_memory(tiny_index, monkeypatch):
    from citescout.api import server
    from citescout.pipeline.memory import SlotMemory

    seen = []

    async def fake_find(req, deps, settings, **kw):
        seen.append(kw.get("memory"))
        from citescout.api.schema import Cost, FindResult

        return FindResult(
            sentence=req.sentence, slots=[], cite_command="\\cite",
            cost=Cost(tokens=0, seconds=0.0),
        )  # fmt: skip

    monkeypatch.setattr(server, "run_find", fake_find)
    client = make_client(make_deps(tiny_index))
    with client:
        pid = upload(client, two_papers(), "A/main.tex").project_id
        for _ in range(2):
            find(client, pid, mode="slots")
    assert isinstance(seen[0], SlotMemory) and seen[0] is seen[1]
