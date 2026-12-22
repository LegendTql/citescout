from datetime import date

import pytest
from test_index_authors import _add as _add_raw

from citescout.index.authors import build_author_index
from citescout.index.db import connect, title_key
from citescout.index.search import LocalIndex
from citescout.pipeline import paper_memory as pm
from citescout.pipeline.context import ProjectContext


def _add(db, pid, title, authors, year=2014, cited_by=0):
    _add_raw(db, pid, title, authors, year, cited_by)
    db.execute("UPDATE papers SET norm_title=? WHERE id=?", (title_key(title), pid))


@pytest.fixture
def index(tmp_path):
    p = tmp_path / "m.sqlite"
    db = connect(p)
    _add(
        db,
        1,
        "Raft Consensus Made Understandable",
        ["Diego Ongaro", "John Ousterhout"],
        cited_by=500,
    )
    _add(
        db, 2, "RAMCloud Storage", ["John Ousterhout", "Mendel Rosenblum"], cited_by=900
    )
    _add(
        db, 3, "Raft Revisited", ["Diego Ongaro", "John Ousterhout"], 2020, cited_by=50
    )
    _add(db, 4, "Single Author Ousterhout Essay", ["John Ousterhout"], cited_by=5)
    db.commit()
    db.close()
    build_author_index(p)
    idx = LocalIndex(p, None)
    yield idx
    idx.close()


def ctx(**kw):
    base = {
        "title": "Zorp: Fast Consensus",
        "abstract": "We present Zorp.",
        "own_authors": ["ongaro", "ousterhout"],
        "own_names": ["Zorp"],
        "sections": ["Introduction", "Design"],
        "entries": {
            "raft14": {"title": "{Raft Consensus Made Understandable}", "year": "2014"},
            "web": {"title": "A Web Page"},
        },
    }
    base.update(kw)
    return ProjectContext(**base)


async def test_memory_holds_the_paper_its_bib_and_own_papers(index):
    m = await pm.paper_memory(ctx(), index)
    assert m.title == "Zorp: Fast Consensus" and m.authors == ["ongaro", "ousterhout"]
    assert [(b.key, b.node) for b in m.bib] == [("raft14", "p:1"), ("web", None)]
    # own papers: co-authored by at least two of the draft's authors, newest first
    assert [p.node for p in m.own_papers] == ["p:3", "p:1"]
    text = m.render()
    assert text.startswith("# The paper being written")
    assert "- [raft14] Raft Consensus Made Understandable (2014)" in text
    assert "The authors' own earlier papers:" in text and "Single Author" not in text


async def test_render_is_stable_and_cached(index):
    a = await pm.paper_memory(ctx(), index)
    b = await pm.paper_memory(ctx(), index)
    assert a is b and a.render() == b.render()
    other = await pm.paper_memory(ctx(title="Other"), index)
    assert other.render() != a.render()


async def test_cutoff_and_exclusions_apply_to_own_papers(index):
    m = await pm.paper_memory(ctx(), index, before=date(2015, 1, 1), exclude={"p:1"})
    assert m.own_nodes() == []  # p:3 is from 2020, p:1 is excluded
    assert [b.node for b in m.bib] == [None, None]  # the excluded paper is not matched


async def test_no_project_no_memory_and_empty_memory_renders_nothing(index):
    assert await pm.paper_memory(None, index) is None
    assert pm.PaperMemory().render() == ""


def test_mark_own_work_flags_only_the_authors_papers():
    from types import SimpleNamespace

    def cand(pid):
        return SimpleNamespace(
            rec=SimpleNamespace(paper=SimpleNamespace(index_id=pid)), own_work=False
        )

    a, b = cand(3), cand(9)
    res = SimpleNamespace(candidates=[a, b])
    mem = pm.PaperMemory(own_papers=[pm.OwnPaper(node="p:3", title="Raft Revisited")])
    pm.mark_own_work([SimpleNamespace(slots=[res])], mem)
    assert (a.own_work, b.own_work) == (True, False)
    pm.mark_own_work([res], None)  # no memory: nothing changes, no error


def test_using_paper_puts_the_context_first_in_prompts():
    from citescout.llm import current_prefix

    mem = pm.PaperMemory(title="Zorp: Fast Consensus")
    with pm.using_paper(mem):
        assert pm.current_memory() is mem
        assert current_prefix().startswith("# The paper being written")
    assert pm.current_memory() is None and current_prefix() == ""
    with pm.using_paper(None):
        assert current_prefix() == ""


async def test_the_draft_itself_is_never_among_its_own_papers(index):
    # "Raft Revisited" stands for the draft's own arXiv version (same title)
    m = await pm.paper_memory(ctx(title="Raft Revisited"), index)
    assert "p:3" not in m.own_nodes() and "p:1" in m.own_nodes()


def test_title_macros_are_expanded():
    from citescout.pipeline.context import readable_title

    tex = "\\newcommand{\\sysname}{\\textsc{Zorp}\\xspace}\n\\title{\\sysname: Fast Consensus}"
    assert readable_title(tex) == "Zorp: Fast Consensus"


def test_first_sentence_is_short_and_clean():
    from citescout.pipeline.paper_memory import GIST_CHARS, first_sentence

    assert first_sentence(
        "vAttention manages the KV cache  in virtual memory. It avoids paging."
    ) == ("vAttention manages the KV cache in virtual memory.")
    assert first_sentence("e.g. 3.5x faster than vLLM") == "e.g. 3.5x faster than vLLM"
    assert first_sentence(None) == "" and first_sentence("  ") == ""
    long = first_sentence("word " * 200)
    assert len(long) <= GIST_CHARS and long.endswith("…")


def test_only_the_newest_own_papers_carry_a_summary_in_the_prompt():
    from citescout.pipeline.paper_memory import MAX_GIST, OwnPaper, PaperMemory

    own = [
        OwnPaper(
            node=f"p:{i}",
            title=f"Paper {i}",
            year=2025 - i,
            gist=f"Does thing {i}." if i < MAX_GIST else "",
        )
        for i in range(12)
    ]
    text = PaperMemory(title="LLM-42", own_papers=own).render()
    assert "- Paper 0 (2025): Does thing 0." in text
    assert (
        "Paper 5" not in text and "Paper 11" not in text
    )  # only the 5 newest are listed


# -- the frozen prefix and its delta ------------------------------------------------


def _mem(keys, abstract="We build Zorp."):
    return pm.PaperMemory(
        title="Zorp: Fast Consensus",
        abstract=abstract,
        bib=[pm.BibItem(key=k, title=f"Paper {k}", year="2020") for k in sorted(keys)],
    )


def test_prefix_stays_the_same_text_when_only_the_bibliography_changes():
    from citescout.session import PaperSession

    ses = PaperSession(key="ab" * 16)
    first, delta = pm.frozen(_mem(["b", "d"]), ses)
    assert first == _mem(["b", "d"]).render() and delta == ""
    assert pm.frozen(_mem(["b", "d"]), ses) == (first, "")

    # an inserted reference that sorts before the others: today's rendering changes
    # from its line on, the frozen prefix does not change at all
    grown = _mem(["a", "b", "d"])
    assert not grown.render().startswith(first)
    text, delta = pm.frozen(grown, ses)
    assert text == first
    assert delta.splitlines() == [
        pm.DELTA_HEAD,
        "Added or changed (1):",
        "- [a] Paper a (2020)",
    ]

    # a removed entry and a changed title are told too
    changed = _mem(["a", "d"])
    changed.bib[1].title = "Paper d, second edition"
    text, delta = pm.frozen(changed, ses)
    assert text == first
    assert "- [d] Paper d, second edition (2020)" in delta
    assert delta.splitlines()[-1] == "No longer in it: b"

    # back to the first state: no delta again (the base was never rewritten)
    assert pm.frozen(_mem(["b", "d"]), ses) == (first, "")


def test_prefix_is_rewritten_when_the_paper_itself_changes_or_the_delta_grows():
    from citescout.session import PaperSession

    ses = PaperSession(key="ab" * 16)
    first, _ = pm.frozen(_mem(["b"]), ses)
    edited = _mem(["b"], abstract="We build Zorp, a new system.")
    text, delta = pm.frozen(edited, ses)
    assert text == edited.render() != first and delta == ""

    many = _mem(["b", *[f"k{i:03d}" for i in range(pm.MAX_DELTA + 1)]], edited.abstract)
    text, delta = pm.frozen(many, ses)
    assert text == many.render() and delta == ""
    # ... and that is the new base
    one_more = _mem([*[b.key for b in many.bib], "zz"], edited.abstract)
    text, delta = pm.frozen(one_more, ses)
    assert text == many.render() and "- [zz] Paper zz (2020)" in delta


def test_without_a_session_nothing_is_frozen_and_empty_memory_has_no_prefix():
    from citescout.session import PaperSession

    assert pm.frozen(_mem(["b"]), None) == (_mem(["b"]).render(), "")
    assert pm.frozen(None, PaperSession(key="ab" * 16)) == ("", "")
    assert pm.frozen(pm.PaperMemory(), PaperSession(key="ab" * 16)) == ("", "")


def test_using_paper_with_a_session_freezes_the_text_but_not_the_memory():
    from types import SimpleNamespace

    from citescout.llm import current_prefix, with_delta, with_prefix
    from citescout.session import PaperSession

    run = SimpleNamespace(session=PaperSession(key="ab" * 16))
    with pm.using_paper(_mem(["b"]), run):
        before = with_delta(with_prefix("STAGE INSTRUCTIONS"))
    grown = _mem(["a", "b"])
    with pm.using_paper(grown, run):
        after = with_delta(with_prefix("STAGE INSTRUCTIONS"))
        assert pm.current_memory() is grown  # own-work and .bib lookups see today's
        assert current_prefix() == _mem(["b"]).render()
    # the whole earlier system prompt is the start of the later one: a provider's
    # prefix cache serves all of it, and only the delta at the end is new
    assert after.startswith(before) and after != before
    assert after[len(before) :].strip().startswith(pm.DELTA_HEAD)
    assert with_delta("x") == "x"  # nothing leaks out of the block
    # switched off (`slots.freeze_prefix = false`): the context is written anew
    with pm.using_paper(grown, run, freeze=False):
        assert current_prefix() == grown.render() and with_delta("x") == "x"
