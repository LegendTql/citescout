# ruff: noqa: F811, F401
"""The paper's own system needs no citation: text macros, own names, the prompt rule,
and the subject rule of `resolve_in_context`."""

from fakes import FakeLLM
from test_scan_slots import deps_for, item_of, project, slots_llm
from test_slot_run import fake_open, idx, slot_json
from test_slots import item as slot_item
from test_slots import llm_with

from citescout.api.adapters import scan_result
from citescout.config import Settings
from citescout.evaluation.latex import all_sentences, citation_sentences, text_macros
from citescout.pipeline.context import (
    ProjectContext,
    build_project_context,
    resolve_in_context,
)
from citescout.pipeline.slots import SLOTS_SYSTEM, analyze_slots
from citescout.scan import plan_scan, run_scan
from citescout.slot_models import CiteSlot

# --- text_macros ---------------------------------------------------------------


def test_text_macros_forms():
    tex = r"""
\newcommand{\sysname}{\textsc{SpecOS}\xspace}
\renewcommand{\fs}{\emph{Ext4}}
\providecommand\kv{RocksDB\xspace}
\DeclareRobustCommand{\llm}{\textbf{LLM}}
\def\eg{e.g.,\xspace}
\newcommand*{\star}{Star}
"""
    assert text_macros(tex) == {
        "sysname": "SpecOS",
        "fs": "Ext4",
        "kv": "RocksDB",
        "llm": "LLM",
        "eg": "e.g.,",
        "star": "Star",
    }


def test_text_macros_skips_what_is_not_plain_text():
    tex = r"""
\newcommand{\long}{This body is much longer than forty characters in total}
\newcommand{\arg}[1]{\textsc{#1}}
\newcommand{\other}{\sysname and more}
\newcommand{\cites}{\cite}
\newcommand{\mathy}{$x$}
\newcommand{\empty}{}
"""
    assert text_macros(tex) == {}


# --- expansion in sentences ----------------------------------------------------

DOC = r"""\documentclass{article}
\newcommand{\sysname}{\textsc{SpecOS}\xspace}
\begin{document}
\section{Intro}
\sysname employs LLMs to prune the Kconfig space.
Second line here. \sysname\ also helps.
\end{document}
"""


def test_all_sentences_expand_text_macros_and_keep_lines():
    s = all_sentences(DOC)
    assert [x.text for x in s] == [
        "SpecOS employs LLMs to prune the Kconfig space.",
        "Second line here.",
        "SpecOS also helps.",
    ]
    assert [x.line for x in s] == [5, 6, 6]


def test_no_text_macros_leaves_all_sentences_unchanged():
    tex = (
        "\\documentclass{article}\n\\begin{document}\n\\section{A}\n"
        "Caches \\emph{matter} for e.g. web services \\cite{a}.\n\n"
        "Plain second sentence follows here. And \\foo another one.\n"
        "\\end{document}\n"
    )
    assert [(s.text, s.keys, s.line) for s in all_sentences(tex)] == [
        ("Caches matter for e.g. web services.", ["a"], 4),
        ("Plain second sentence follows here.", [], 6),
        ("And another one.", [], 6),
    ]


def test_evaluation_sentences_are_not_expanded():
    tex = DOC.replace("Second line", "A cited line \\cite{k} here")
    cs = citation_sentences(tex)
    assert cs and all("SpecOS" not in c.text for c in cs)
    # without any text macro the evaluation's sentences are what they always were
    plain = "\\begin{document}\nWe use \\textbf{DPDK} \\cite{d}.\n\\end{document}"
    assert [c.text for c in citation_sentences(plain)] == ["We use DPDK."]


# --- own names -----------------------------------------------------------------

PAPER = r"""\documentclass{article}
\newcommand{\sysname}{\textsc{SpecOS}\xspace}
\newcommand{\rocks}{RocksDB\xspace}
\title{\sysname: Pruning the Kconfig Space with LLMs}
\author{Ann Lee}
\begin{document}
\maketitle
\sysname employs LLMs to prune the Kconfig space of the kernel.
\bibliography{refs}
\end{document}
"""


def names(tex):
    tex = "\\documentclass{article}\n" + tex
    return build_project_context({"main.tex": tex}).own_names


def test_own_names_from_title_head_macro():
    ctx = build_project_context({"main.tex": PAPER, "refs.bib": ""})
    assert set(ctx.own_names) == {"SpecOS", "\\sysname"}  # not the \rocks macro


def test_own_names_not_every_title_macro():
    tex = (
        "\\newcommand{\\gpt}{GPT-4}\n\\newcommand{\\ml}{machine learning}\n"
        "\\title{\\ml for Kernels: Using \\gpt}\n\\begin{document}x\\end{document}"
    )
    assert names(tex) == []


def test_own_names_plain_title_head_is_never_a_name():
    for head in ("Kraken", "Linux", "Android", "Rust", "Kernel", "Cloud", "Systems"):
        assert head not in names(PAPER.replace("\\sysname:", head + ":")), head
    # the \sysname macro is still a conventional own-system name
    assert "SpecOS" in names(PAPER.replace("\\sysname:", "Kraken:"))


def test_own_names_conventional_macro_names():
    tex = (
        "\\newcommand{\\toolname}{Zap}\n\\renewcommand{\\System}{\\textsc{Kite}}\n"
        "\\newcommand{\\method}{caching}\n\\newcommand{\\framework}{Linux}\n"
        "\\newcommand{\\ours}{Our Big Cool Thing}\n\\newcommand{\\sys}{kernel}\n"
        "\\newcommand{\\rocks}{RocksDB}\n\\begin{document}x\\end{document}"
    )
    # name-like only: 1-3 tokens, an uppercase letter or digit, not a common word
    assert set(names(tex)) == {"Zap", "\\toolname", "Kite", "\\System"}


def test_own_names_title_head_macro_must_be_name_like_and_alone():
    base = "\\newcommand{\\a}{%s}\n\\title{%s: Tailoring things}\n\\begin{document}x\\end{document}"
    assert names(base % ("Alpha", "\\a")) == ["Alpha", "\\a"]
    assert names(base % ("data", "\\a")) == []
    assert names(base % ("Data", "\\a")) == []
    assert names(base % ("Alpha", "The \\a")) == []
    assert names(base % ("Alpha", "\\a and more")) == []


def test_own_names_empty_without_project():
    assert ProjectContext().own_names == []
    assert build_project_context({"a.txt": ""}).own_names == []


# --- the prompt ----------------------------------------------------------------


async def test_prompt_rule_and_names_line():
    assert "own system" in SLOTS_SYSTEM and "\\sysname" in SLOTS_SYSTEM
    llm = llm_with()
    await analyze_slots("\\sysname employs LLMs.", llm)  # no project: no names line
    assert "own names" not in llm.calls[0][1].lower()
    assert "\\sysname employs LLMs." in llm.calls[0][1]
    llm = llm_with()
    await analyze_slots("SpecOS employs LLMs.", llm, own_names=["SpecOS", "\\sysname"])
    assert "SpecOS, \\sysname" in llm.calls[0][1]


# --- resolve_in_context: the subject rule ---------------------------------------


def claim(anchor, sent, **kw):
    a = sent.find(anchor)
    return CiteSlot(
        id="s1",
        anchor_text=anchor,
        span=(a, a + len(anchor)),
        attaches_to=kw.pop("attaches_to", "claim"),
        role="support",
        thing=kw.pop("thing", ""),
        form="support",
        **kw,
    )


OWN = ProjectContext(own_names=["SpecOS", "\\sysname"])


def settled(sent, **kw):
    hit = resolve_in_context(claim(sent, sent, **kw), sent, OWN)
    return (
        hit is not None
        and hit.status == "none_needed"
        and hit.note == "your own system"
    )


def test_own_contribution_with_own_subject_needs_no_citation():
    for sent in (
        "SpecOS employs LLMs to prune the Kconfig space.",
        "\\sysname employs LLMs to prune the Kconfig space.",
        "However, SpecOS prunes the configuration space.",
        "We prune the configuration space with LLMs.",
        "Our prototype reduces boot time.",
        "We present a design that avoids copies.",
    ):
        assert settled(sent), sent
    assert settled("\\sysname reaches 57% higher UnixBench scores.", attaches_to="fact")


def test_fact_slots_need_an_own_name_subject_not_we():
    assert not settled("We reduce boot time by 6%.", attaches_to="fact")
    assert settled("SpecOS reduces boot time by 6%.", attaches_to="fact")


def test_claims_that_lean_on_other_work_are_not_settled():
    for sent in (
        "We observe that most cloud VMs are idle at night.",
        "We follow the design of a recent study on schedulers.",
        "SpecOS builds on Zorp.",
        "SpecOS and Zorp both prune the Kconfig space.",
        "We use the Linux kernel scheduler.",
        "SpecOS outperforms Zorp.",
        "SpecOS outperforms RocksDB on every workload we tried.",
        "SpecOS reduces boot time compared with Zorp.",
        "SpecOS reduces boot time using Zorp.",
        "We reduce boot time by 6% using Zorp.",
        "SpecOS reduces boot time as in prior work.",
        "SpecOS reduces boot time, as reported by Chen et al.",
        "We prune the Kconfig space.",
    ):
        for kind in ("claim", "described_work", "fact"):
            assert not settled(sent, attaches_to=kind), (sent, kind)


def test_own_name_not_the_subject_is_not_settled():
    for sent in (
        "Unlike SpecOS, prior systems waste memory on the Kconfig space.",
        "Prior systems prune the Kconfig space, unlike SpecOS in general.",
        "Linux Kconfig pruning is slow compared to SpecOS in practice.",
        "Prior work prunes the Kconfig space.",
        "The SpecOS prototype prunes the configuration space.",
    ):
        assert resolve_in_context(claim(sent, sent), sent, OWN) is None, sent


def test_name_slot_of_another_system_keeps_its_slot_with_own_subject():
    sent = "We reduce boot time by 6% using Zorp."
    s = claim("Zorp", sent, attaches_to="name", thing="Zorp")
    assert resolve_in_context(s, sent, OWN) is None


def test_slot_naming_an_own_name_is_settled():
    sent = "Unlike SpecOS, RocksDB uses an LSM tree."
    hit = resolve_in_context(
        claim("SpecOS", sent, attaches_to="name", thing="SpecOS"), sent, OWN
    )
    assert hit.status == "none_needed" and hit.note == "your own system"
    # the other name keeps its slot
    assert (
        resolve_in_context(
            claim("RocksDB", sent, attaches_to="name", thing="RocksDB"), sent, OWN
        )
        is None
    )
    # a claim slot in that sentence is not settled either
    assert (
        resolve_in_context(claim("RocksDB uses an LSM tree", sent), sent, OWN) is None
    )


def test_no_project_names_means_no_own_rule():
    sent = "SpecOS employs LLMs to prune the Kconfig space."
    assert resolve_in_context(claim(sent, sent), sent, ProjectContext()) is None
    assert resolve_in_context(claim(sent, sent), sent, None) is None


def test_previous_work_keeps_precedence():
    sent = "In our previous work, SpecOS pruned the Kconfig space."
    s = claim(
        "our previous work",
        sent,
        attaches_to="described_work",
        thing="our previous work",
    )
    assert resolve_in_context(s, sent, OWN).status == "author_must_supply"
    sent = "We previously showed that kernels are big."
    assert (
        resolve_in_context(claim(sent, sent), sent, OWN).status == "author_must_supply"
    )


# --- Review Focus 5 through a scan ----------------------------------------------

OWN_S = "\\sysname employs LLMs to prune the Kconfig space of the kernel."
VS_S = "\\sysname outperforms RocksDB on every benchmark we ran."
EXPANDED_OWN = "SpecOS employs LLMs to prune the Kconfig space of the kernel."
EXPANDED_VS = "SpecOS outperforms RocksDB on every benchmark we ran."


def paper(*sentences):
    files = project(*sentences)
    files["main.tex"] = files["main.tex"].replace(
        "\\begin{document}",
        "\\newcommand{\\sysname}{\\textsc{SpecOS}\\xspace}\n"
        "\\title{\\sysname: Pruning the Kconfig Space}\n\\begin{document}",
    )
    return files


async def test_scan_own_system_sentence_gets_no_issue(idx, fake_open):
    # the model (wrongly) asks for a citation for the whole sentence; the rule settles it
    claim_slot = slot_json(
        EXPANDED_OWN, "claim", "support", thing="", prop="LLMs prune Kconfig"
    )
    name_slot = slot_json("RocksDB", "name", "baseline", thing="RocksDB")
    deps = deps_for(
        idx,
        slots_llm(
            {EXPANDED_OWN: [claim_slot], EXPANDED_VS: [name_slot]},
        ),
    )
    files = paper(OWN_S, VS_S)
    plan = await plan_scan(files, deps, Settings())
    assert [s.text for s in plan.sentences][-2:] == [EXPANDED_OWN, EXPANDED_VS]
    rep = await run_scan(plan, deps, Settings(), mode="slots")
    assert not any(EXPANDED_OWN in i.sentence and i.needs_citation for i in rep.items)
    assert item_of(rep, "RocksDB").needs_citation  # RocksDB keeps its slot
    res = scan_result(rep, plan, seconds=0)
    assert not any("employs LLMs" in str(i) for i in res.issues)
