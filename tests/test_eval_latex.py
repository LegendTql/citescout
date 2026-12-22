from citescout.evaluation.latex import (
    citation_sentences,
    find_main_tex,
    flatten,
    parse_bbl,
    parse_bib,
)


def test_flatten_inlines_inputs_and_strips_comments(latex_files):
    tex = flatten(latex_files, find_main_tex(latex_files))
    assert "Related Work" in tex and "% secret" not in tex and r"50\%" in tex
    assert "secret" not in tex


def test_find_main_tex_picks_largest_candidate(latex_files):
    assert find_main_tex(latex_files) == "main.tex"
    files = {
        "a.tex": "\\documentclass{x}\\begin{document}",
        "b.tex": "\\documentclass{x}\\begin{document}hello",
    }
    assert find_main_tex(files) == "b.tex"
    assert find_main_tex({"a.tex": "no"}) is None


def test_flatten_depth_limit_and_missing_input():
    files = {"m.tex": r"\input{m} \input{gone} x"}
    assert "x" in flatten(files, "m.tex")  # self-recursion terminates


def test_cite_variants():
    tex = (r"\newcommand{\citeme}{\cite}\begin{document}\section{Related Work}"
           r"LRU-K improves LRU~\cite[p.~3]{lruk,twoq}. ARC adapts \citep*{arc}."
           "\nCLOCK-Pro \\citet{clockpro}\n and LIRS \\citeme{lirs} are related.\\end{document}")  # fmt: skip
    s = citation_sentences(tex)
    assert [x.keys for x in s] == [["lruk", "twoq"], ["arc"], ["clockpro", "lirs"]]
    assert all("\\" not in x.text for x in s) and s[0].section == "related work"
    assert s[0].text == "LRU-K improves LRU."
    assert s[2].text == "CLOCK-Pro and LIRS are related."


def test_fixture_sentences(latex_files):
    tex = flatten(latex_files, "main.tex")
    s = citation_sentences(tex)
    assert [x.keys for x in s] == [
        ["lruk", "twoq"],
        ["arc", "sieve"],
        ["belady"],
        ["clockpro", "lirs", "lruk", "missingkey"],
    ]
    assert s[0].text == "LRU-K improves on LRU by tracking the last references."
    assert [x.section for x in s] == ["related work"] * 3 + ["newer policies"]
    assert not any("Both recency" in x.text for x in s)  # no cite, not returned


def test_plain_text_rules():
    tex = (r"\begin{document}\section{A}We see \emph{big} gains $x^2$ of 3.5x, e.g. here"
           r" \cite{k}. Next \footnote{a. b} \textbf{one}? Yes \cite{j}!\end{document}")  # fmt: skip
    s = citation_sentences(tex)
    assert s[0].text == "We see big gains of 3.5x, e.g. here."
    assert s[1].text == "Yes!" and s[1].keys == ["j"]


def test_parse_bib_and_bbl(latex_files):
    bib = parse_bib(latex_files["refs.bib"])
    bbl = parse_bbl(latex_files["main.bbl"])
    assert bib["arc"]["title"] == "ARC: A Self-Tuning, Low Overhead Replacement Cache"
    assert bib["arc"]["doi"] == "10.5555/1090694.1090708"
    assert bib["arc"]["year"] == "2003"
    assert bib["sieve"]["title"].startswith("SIEVE is Simpler than LRU")
    assert bib["sieve"]["eprint"] == "2310.00002"
    assert bib["lruk"]["title"].startswith("The LRU-K Page")
    assert set(bib) == {"lruk", "arc", "sieve", "belady", "twoq"}
    assert bbl["lirs"]["title"].startswith("LIRS")
    assert "SIGMETRICS" not in bbl["lirs"]["title"]


def test_parse_bbl_without_newblock():
    bbl = r"\bibitem{k} Smith. Great Paper Title. Journal, 2001."
    assert parse_bbl(bbl)["k"]["title"] == "Great Paper Title"


def test_footnote_cites_are_separate_sentences():
    tex = r"\begin{document}We note\footnote{See \cite{a}. And more.} that \cite{b} holds here.\end{document}"
    s = citation_sentences(tex)
    assert sorted(x.keys for x in s) == [["a"], ["b"]]
    by = {x.keys[0]: x.text for x in s}
    assert by["a"] == "See." and by["b"] == "We note that holds here."


def test_caption_and_environments_flush():
    tex = (r"\begin{document}\begin{figure}\includegraphics{x}"
           r"\caption{Our design, as in \cite{a}. More.}\label{f}\end{figure} After \cite{b}.\end{document}")  # fmt: skip
    s = citation_sentences(tex)
    assert [x.keys for x in s] == [["a"], ["b"]]
    assert [x.text for x in s] == ["Our design, as in.", "After."]


def test_abbreviation_rule():
    def texts(t):
        s = citation_sentences(r"\begin{document}" + t + r"\end{document}")
        return [x.text for x in s]

    assert texts(r"Tune disk I/O. Systems such as X \cite{a} do it.") == [
        "Systems such as X do it."
    ]
    assert texts(r"Reads and R/W. Next \cite{a} here.") == ["Next here."]
    s = citation_sentences(
        r"\begin{document}In the U.S. we use J. Smith \cite{a} too.\end{document}"
    )
    assert len(s) == 1 and s[0].text == "In the U.S. we use J. Smith too."


def test_author_year_and_capitalised_cites_are_cites():
    tex = (
        r"\begin{document}"
        r"\citeauthor{smith20} showed that caching helps \citep{smith20}. "
        r"\Citet*[see][p.~2]{jones21} extends it in \citeyear{jones21}. "
        r"As \Citeauthor{lee19} note, \citeyearpar{lee19} paging \Autocite{lee19}. "
        r"\Parencite{a1} and \Textcite{a2} and \Citealp{a3} and \Citealt{a4}. "
        r"\citealt{b1}, \parencite{b2} and \textcite{b3} agree. "
        r"\nocite{hidden}Unrelated text here. "
        r"\Cite{c1} defines it.\end{document}"
    )
    s = citation_sentences(tex)
    assert [x.keys for x in s] == [
        ["smith20"],
        ["jones21"],
        ["lee19"],
        ["a1", "a2", "a3", "a4"],
        ["b1", "b2", "b3"],
        ["c1"],
    ]
    for x in s:
        assert "\\" not in x.text
        assert not any(k in x.text for k in x.keys)
    assert s[0].text == "showed that caching helps."
    assert "hidden" not in " ".join(x.text for x in s)


def test_sentence_still_naming_its_key_dropped():
    tex = (
        r"\begin{document}"
        r"The smith20 approach \cite{smith20} works. "
        r"Other work \cite{ok1} exists.\end{document}"
    )
    s = citation_sentences(tex)
    assert [x.keys for x in s] == [["ok1"]]
