import pytest

from citescout.evaluation.latex import all_sentences, blank_dead_code, flatten_map


@pytest.mark.parametrize(
    ("src", "want"),
    [
        ("A.\n\\if 0\nold text \\cite{x}\nmore\n\\fi\nB.", "A. B."),
        ("A. \\iffalse dead \\ifx a b nested \\fi still dead \\fi B.", "A. B."),
        ("A. \\iffalse dead \\else live \\fi B.", "A. live B."),
        ("A. \\iftrue live \\else dead \\fi B.", "A. live B."),
        # truth unknown: both branches stay
        (
            "\\newif\\ifdraft \\ifdraft maybe \\else other \\fi B.",
            "\\newif\\ifdraft \\ifdraft maybe \\else other \\fi B.",
        ),
        # \ifthenelse has no \fi and is not a TeX conditional
        (
            "A. \\ifthenelse{x}{y}{z} B. \\if 0 gone \\fi C.",
            "A. \\ifthenelse{x}{y}{z} B. C.",
        ),
        (
            "A. \\if 00 kept \\fi \\if ab kept2 \\fi B.",
            "A. \\if 00 kept \\fi \\if ab kept2 \\fi B.",
        ),
        ("A. \\iffalse never closed", "A."),
        # \iff (math) and etoolbox tests are not TeX conditionals: they must not
        # swallow the \fi of a disabled block around them
        ("A. \\iffalse B $x \\iff y$ C \\fi D tail.", "A. D tail."),
        ("A. \\iffalse \\ifdef{\\x}{a}{b} \\ifnumcomp{1}{>}{0}{a}{b} \\fi D.", "A. D."),
        (
            "A $x \\iff y$ B. \\ifstrequal{a}{b}{c}{d} C.",
            "A $x \\iff y$ B. \\ifstrequal{a}{b}{c}{d} C.",
        ),
    ],
)
def test_blank_dead_code(src, want):
    got = blank_dead_code(src)
    assert " ".join(got.split()) == want
    assert len(got) == len(src) and got.count("\n") == src.count(
        "\n"
    )  # lines stay true


def test_disabled_blocks_are_not_sentences_and_lines_stay_true():
    files = {
        "main.tex": "\\documentclass{a}\n\\begin{document}\n\\input{s}\n\\end{document}\n",
        "s.tex": (
            "The live sentence comes first here.\n"
            "\\if 0\n"
            "An old draft sentence cites things~\\cite{dead}.\n"
            "\\fi\n"
            "The second live sentence cites~\\cite{alive} properly.\n"
        ),
    }
    flat, lmap = flatten_map(files, "main.tex")
    sents = all_sentences(flat)
    assert [s.text for s in sents] == [
        "The live sentence comes first here.",
        "The second live sentence cites properly.",
    ]
    assert [k for s in sents for k in s.keys] == ["alive"]
    assert [lmap[s.line - 1] for s in sents] == [("s.tex", 1), ("s.tex", 5)]


def test_a_comment_only_line_inside_a_sentence_is_not_a_paragraph_break():
    from citescout.evaluation.latex import all_sentences, flatten

    tex = (
        "\\begin{document}\n\\section{Design}\nMappings are stored in a\n%lightweight\n"
        "metadata database\n   % indented note\nfor fast lookups. Next one here.\n\n"
        "% a whole commented paragraph\nAnother paragraph.\n\\end{document}"
    )
    sents = all_sentences(flatten({"main.tex": tex}, "main.tex"))
    assert [(s.line, s.text) for s in sents] == [
        (3, "Mappings are stored in a metadata database for fast lookups."),
        (7, "Next one here."),
        (10, "Another paragraph."),
    ]


def test_a_boxed_takeaway_is_marked_and_an_inline_highlight_is_not():
    from citescout.evaluation.latex import all_sentences, box_names, flatten

    tex = (
        "\\documentclass{article}\n"
        "\\newcommand{\\ImplBox}[1]{\\begin{tcolorbox}[title={Implications}]\\textit{#1}\\end{tcolorbox}}\n"
        "\\newcommand{\\hl}[1]{\\colorbox{yellow}{#1}}\n"
        "\\newtcolorbox{insight}{colback=white}\n"
        "\\newenvironment{finding}{\\begin{mdframed}}{\\end{mdframed}}\n"
        "\\begin{document}\n\\section{Study}\n"
        "Lineage metadata is often missing on model hubs.\n"
        "\\ImplBox{Lineage cannot be relied on. Systems must infer it.}\n"
        "We \\hl{measure} this on two hubs.\n"
        "\\begin{insight}\nRedundancy lives at the tensor level.\n\\end{insight}\n"
        "\\begin{finding}\nPair choice matters most.\n\\end{finding}\n"
        "Prior stores ignore this.\n\\end{document}"
    )
    flat = flatten({"main.tex": tex}, "main.tex")
    envs, macros = box_names(flat)
    assert macros == {"ImplBox"} and {"insight", "finding", "tcolorbox"} <= envs
    got = [(s.part, s.text) for s in all_sentences(flat)]
    assert got == [
        ("", "Lineage metadata is often missing on model hubs."),
        ("box", "Lineage cannot be relied on."),
        ("box", "Systems must infer it."),
        ("", "We measure this on two hubs."),
        ("box", "Redundancy lives at the tensor level."),
        ("box", "Pair choice matters most."),
        ("", "Prior stores ignore this."),
    ]


def test_a_comment_only_line_inside_a_cite_or_before_an_argument_is_harmless():
    from citescout.evaluation.latex import all_sentences, flatten

    tex = (
        "\\begin{document}\n\\section{Intro}\n"
        "Caches serve reads~\\cite{alpha,\n%beta,\ngamma} at scale.\n"
        "See the note\\footnote\n% moved here\n{It is short.} for details.\n"
        "\\end{document}"
    )
    sents = all_sentences(flatten({"main.tex": tex}, "main.tex"), leak_check=False)
    by_text = {s.text: s.keys for s in sents}
    assert by_text["Caches serve reads at scale."] == ["alpha", "gamma"]
    assert "It is short." in by_text and "See the note for details." in by_text
