from test_scan import BIB, make_deps

from citescout.config import Settings
from citescout.evaluation.latex import all_sentences
from citescout.scan import plan_scan

NOTE = "The abstract was not checked for missing citations (abstracts normally carry none)."
ABS = "Caching systems keep hot pages in fast memory for many workloads."
INTRO = "Garbage collection latency matters a lot for interactive services."


def doc(abstract: str, body: str = INTRO) -> str:
    return (
        "\\documentclass{article}\n\\begin{document}\n"
        f"{abstract}\n\\section{{Intro}}\n{body}\n\\bibliography{{refs}}\n\\end{{document}}\n"
    )


def project(tex: str, **more) -> dict[str, str]:
    return {"main.tex": tex, "refs.bib": BIB, **more}


def cand_texts(plan) -> list[str]:
    return [plan.sentences[i].text for ch in plan.chunks for i in ch]


async def plan(files, tiny_index, **kw):
    return await plan_scan(
        files, make_deps(tiny_index), Settings(), main="main.tex", **kw
    )


def test_reader_marks_abstract_sentences():
    s = all_sentences(doc("\\begin{abstract}\n" + ABS + "\n\\end{abstract}"))
    assert [(x.text, x.abstract) for x in s] == [(ABS, True), (INTRO, False)]
    s = all_sentences(doc("\\abstract{" + ABS + "}"))
    assert [(x.text, x.abstract) for x in s] == [(ABS, True), (INTRO, False)]


async def test_environment_abstract_is_not_a_candidate(tiny_index):
    p = await plan(
        project(doc("\\begin{abstract}\n" + ABS + "\n\\end{abstract}")), tiny_index
    )
    assert cand_texts(p) == [INTRO]
    assert NOTE in p.notes


async def test_abstract_command_form(tiny_index):
    p = await plan(project(doc("\\abstract{" + ABS + "}")), tiny_index)
    assert cand_texts(p) == [INTRO]
    assert NOTE in p.notes


async def test_cite_in_abstract_is_still_audited(tiny_index):
    a = (
        "\\begin{abstract}\n"
        + ABS
        + " Prior work \\cite{pr} showed this.\n\\end{abstract}"
    )
    p = await plan(project(doc(a)), tiny_index)
    assert [k for _, k in p.occurrences] == ["pr"]
    assert cand_texts(p) == [INTRO]


async def test_no_abstract_no_note(tiny_index):
    p = await plan(project(doc("")), tiny_index)
    assert cand_texts(p) == [INTRO]
    assert NOTE not in p.notes


async def test_included_file_inside_abstract(tiny_index):
    tex = doc("\\begin{abstract}\n\\input{abs}\n\\end{abstract}")
    p = await plan(project(tex, **{"abs.tex": ABS + "\n"}), tiny_index)
    assert cand_texts(p) == [INTRO]
    assert NOTE in p.notes


async def test_only_file_with_nothing_but_the_abstract(tiny_index):
    tex = doc("\\begin{abstract}\n\\input{abs}\n\\end{abstract}")
    p = await plan(project(tex, **{"abs.tex": ABS + "\n"}), tiny_index, only="abs.tex")
    assert p.chunks == [] and cand_texts(p) == []
    assert NOTE in p.notes


def test_a_heading_ends_an_unterminated_abstract():
    # `\end{abstract}` missing: the introduction must still be read as body text
    s = all_sentences(doc("\\begin{abstract}\n" + ABS))
    assert [(x.text, x.abstract) for x in s] == [(ABS, True), (INTRO, False)]
