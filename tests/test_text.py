from citescout.text import clean_latex, normalize_ws


def test_clean_latex():
    src = r"Log-structured FS~\cite{rosenblum92} improve \emph{write} throughput % note"
    assert clean_latex(src) == "Log-structured FS improve write throughput"
    assert clean_latex(r"A \citep{a,b} B") == "A B"
    assert clean_latex(r"A \citet[p.~3]{a} B") == "A B"
    assert (
        clean_latex(r"A \citep*[see][p.~3]{a} B \autocite{x} \parencite{y}.") == "A B."
    )
    assert clean_latex(r"Cost is $O(n)$ here") == "Cost is O(n) here"
    assert clean_latex(r"It gains 5\% speed") == "It gains 5% speed"
    assert clean_latex(
        r"See Sec.~\ref{s1}\label{x} and \eqref{e} \textbf{bold} \textit{it}"
    ) == ("See Sec. and bold it")
    assert clean_latex("line one % c\nline two") == "line one line two"


def test_normalize_ws():
    assert normalize_ws("  Foo \n  BAR\tbaz ") == "foo bar baz"


def test_clean_latex_nested_and_cite_variants():
    assert clean_latex(r"\emph{a {b} c} x") == "a b c x"
    assert clean_latex(r"\textbf{a \emph{b}} z") == "a b z"
    out = clean_latex(
        r"A \citeauthor{k1} B \cites{k2}{k3} C \Cite{k4} D \citeyear{k5}."
    )
    assert out == "A B C D."


def test_clean_latex_escaped_dollar():
    assert clean_latex(r"costs \$5 and \$6") == "costs $5 and $6"


DOC = r"""\documentclass[10pt]{article}
\usepackage{amsmath}
\usepackage[utf8]{inputenc}
\title{Ignored Title}
% \begin{document} in a comment does not count
\begin{document}
\maketitle
\begin{abstract}
Abstract text here.
\end{abstract}
\section{Introduction}
Log-structured file systems~\cite{lfs} buffer writes.
\subsection*{Details}
\begin{itemize}
\item First point.
\end{itemize}
\end{document}
Trailing junk after the document.
"""


def test_clean_latex_whole_document_keeps_only_body():
    out = clean_latex(DOC)
    assert out == (
        "Abstract text here. Introduction Log-structured file systems buffer "
        "writes. Details First point."
    )


def test_clean_latex_drops_preamble_lines_without_document_env():
    src = "\\documentclass{article}\n\\usepackage{x}\nPlain claim text."
    assert clean_latex(src) == "Plain claim text."
