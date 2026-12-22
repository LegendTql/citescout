"""Pure helpers that pull citation sentences and bibliographies out of LaTeX source.

Regex/scanner based (no LaTeX engine); no network and no filesystem access.
"""

from __future__ import annotations

import posixpath
import re
from typing import NamedTuple

CITE_COMMANDS = frozenset(
    {
        "cite", "citep", "citet", "citealp", "citealt", "citeauthor", "citeyear",
        "citeyearpar", "autocite", "parencite", "textcite", "Cite", "Citep", "Citet",
        "Citealp", "Citealt", "Citeauthor", "Autocite", "Parencite", "Textcite",
    }
)  # fmt: skip
_MAX_CITE_OPTIONALS = 2
_SECTION_COMMANDS = ("section", "subsection", "subsubsection")
# environments whose content is not prose (their captions are scanned on their own)
_NONPROSE_ENVS = {
    "tikzpicture": "drawing", "pgfpicture": "drawing", "axis": "drawing",
    "tabular": "table", "tabularx": "table", "tabulary": "table",
    "longtable": "table", "array": "table",
    "algorithm": "algorithm", "algorithmic": "algorithm", "algorithm2e": "algorithm",
    "lstlisting": "code", "verbatim": "code", "minted": "code",
}  # fmt: skip
# a boxed remark (a takeaway, an insight, an implication): the authors' own
# conclusion set apart from the text; never a place to cite
_BOX_ENVS = (
    "tcolorbox", "mdframed", "framed", "shaded", "snugshade", "boxedminipage",
)  # fmt: skip
_BOX_ENV_DEF = re.compile(
    r"\\(?:(?:re)?newtcolorbox|newmdenv|newtcbtheorem)\s*(?:\[[^\]]*\]\s*)*"
    r"\{\s*([A-Za-z@]+)\s*\}"
)
_ENV_DEF = re.compile(r"\\(?:re)?newenvironment\*?\s*\{([A-Za-z@]+)\*?\}")
_ARG_MACRO_DEF = re.compile(
    r"\\(?:(?:re)?newcommand|providecommand|DeclareRobustCommand)\*?\s*"
    r"(?:\{\\([A-Za-z]+)\}|\\([A-Za-z]+))\s*\[[1-9]\]\s*(?:\[[^\]]*\]\s*)?(?=\{)"
)
_KEEP_ARG = frozenset(
    {"emph", "textit", "textbf", "textsc", "texttt", "textrm", "underline"}
)
_DROP_ARG = frozenset(
    {
        "label", "ref", "eqref", "cref", "Cref", "autoref", "pageref",
        "footnotemark", "url", "includegraphics", "vspace", "hspace", "input",
        "include", "bibliographystyle", "bibliography", "usepackage", "begin", "end",
        "nocite",
    }
)  # fmt: skip
_ABBREV_WORD = re.compile(
    r"\b(?:e\.g|i\.e|et al|etc|vs|fig|figs|sec|eq|cf|resp|approx)$", re.IGNORECASE
)
_ABBREV_INITIAL = re.compile(r"(?:^|[\s.])[A-Z]$")
_MAX_DEPTH = 10


class CiteSentence(NamedTuple):
    text: str
    keys: list[str]
    section: str
    line: int = 0  # 1-based line in the flattened text (all_sentences only)
    abstract: bool = False  # inside \begin{abstract} or \abstract{} (all_sentences)
    top: str = ""  # the enclosing top-level \section title, lowercased ("" before one)
    # not running prose: "box" (a boxed takeaway), "caption", "table" (cells), "drawing" (tikz code),
    # "algorithm" (pseudo-code), "code" (listings); "" for ordinary text
    part: str = ""
    # where each citation command stands: (words of `text` before it, its keys), in
    # order; a word is a run of letters and digits (`WORD`)
    brackets: tuple[tuple[int, tuple[str, ...]], ...] = ()


WORD = re.compile(r"[A-Za-z0-9]+")


# --- project flattening ---------------------------------------------------


COMMENT_LINE = "\f"  # what is left of a line that held only a comment


def _strip_comments(text: str) -> str:
    """`text` without `%` comments, line count unchanged. A line that holds only a
    comment becomes a form feed, not an empty line: TeX joins the lines around a
    comment, so a commented-out line in the middle of a sentence is not a paragraph
    break. A form feed is white space to everything that reads the text (a key list
    `\\cite{a,<comment line>b}`, the gap between a command and its argument), but a
    line holding it is not blank."""
    out = []
    for line in text.split("\n"):
        i = 0
        while i < len(line):
            if line[i] == "\\":
                i += 2
                continue
            if line[i] == "%":
                line = line[:i] if line[:i].strip() else line[:i] + COMMENT_LINE
                break
            i += 1
        out.append(line)
    return "\n".join(out)


_COND = re.compile(r"(\\newif\s*)?\\(if[A-Za-z]*|else|fi)(?![A-Za-z])")
# \\if... commands that are NOT TeX conditionals (they take arguments and have no \\fi):
# \\iff (math), ifthen's \\ifthenelse and the etoolbox / xifthen family. Counting one as
# an opener would let it swallow the \\fi of a disabled block around it.
_NOT_PRIMITIVE = frozenset(
    [
        "iff",
        "ifthenelse",
        "iftoggle",
        "ifbool",
        "ifboolexpr",
        "ifboolexpe",
        "ifdef",
        "ifundef",
        "ifcsdef",
        "ifcsundef",
        "ifdefmacro",
        "ifcsmacro",
        "ifdefparam",
        "ifcsparam",
        "ifdefprefix",
        "ifcsprefix",
        "ifdefprotected",
        "ifcsprotected",
        "ifdefltxprotect",
        "ifcsltxprotect",
        "ifdefempty",
        "ifcsempty",
        "ifdefvoid",
        "ifcsvoid",
        "ifdefequal",
        "ifcsequal",
        "ifdefstring",
        "ifcsstring",
        "ifdefstrequal",
        "ifcsstrequal",
        "ifnumcomp",
        "ifnumequal",
        "ifnumgreater",
        "ifnumless",
        "ifnumodd",
        "ifdimcomp",
        "ifdimequal",
        "ifdimgreater",
        "ifdimless",
        "ifstrequal",
        "ifstrempty",
        "ifblank",
        "ifinlist",
        "ifinlistcs",
        "ifrmnum",
        "ifpatchable",
        "ifscriptable",
        "ifempty",
        "ifnotempty",
        "ifequal",
        "ifisempty",
        "ifpackageloaded",
        "ifclassloaded",
    ]
)


def blank_dead_code(text: str) -> str:
    """`text` (comments already stripped) with the branches TeX never typesets
    replaced by spaces: `\\iffalse ... \\fi`, `\\if 0 ... \\fi` (the usual ways to
    disable a block), and the `\\else` branch of `\\iftrue`. Line breaks and offsets
    stay, so line numbers remain true. Conditionals whose truth is unknown
    (`\\ifdraft`, `\\ifx`, ...) are kept, both branches."""
    out = list(text)
    # each open conditional: [dead in its first branch, dead in its else branch, in else]
    stack: list[list[bool]] = []
    dead_from: int | None = None

    def dead() -> bool:
        return any(f[1] if f[2] else f[0] for f in stack)

    def blank(a: int, b: int) -> None:
        for i in range(a, b):
            if out[i] != "\n":
                out[i] = " "

    for m in _COND.finditer(text):
        if m.group(1):  # \newif\ifdraft defines a conditional, it does not open one
            continue
        name = m.group(2)
        was_dead = dead()
        own = False  # a token of a conditional we resolve: removed with it
        if name == "fi":
            if stack:
                f = stack.pop()
                own = f[0] or f[1]
        elif name == "else":
            if stack:
                stack[-1][2] = True
                own = stack[-1][0] or stack[-1][1]
        elif name not in _NOT_PRIMITIVE:
            end = m.end()
            if name == "iffalse":
                stack.append([True, False, False])
                own = True
            elif name == "iftrue":
                stack.append([False, True, False])
                own = True
            elif name == "if" and (z := re.match(r"\s*0(?![0-9])", text[end:])):
                stack.append([True, False, False])
                own = True
                end += z.end()
            else:
                stack.append([False, False, False])
            if own and not was_dead:
                blank(m.start(), end)
            if dead() and dead_from is None:
                dead_from = end
            continue
        now_dead = dead()
        if was_dead and not now_dead and dead_from is not None:
            blank(dead_from, m.end() if own else m.start())
            dead_from = None
        elif not was_dead and now_dead:
            if own:
                blank(m.start(), m.end())
            dead_from = m.end()
        elif own and not was_dead:
            blank(m.start(), m.end())
    if dead_from is not None:  # an unclosed dead block runs to the end
        blank(dead_from, len(out))
    return "".join(out)


def find_main_tex(files: dict[str, str]) -> str | None:
    """The file with both \\documentclass and \\begin{document}; the largest if several."""
    cands = [
        p
        for p, t in files.items()
        if "\\documentclass" in t and "\\begin{document}" in t
    ]
    return max(cands, key=lambda p: len(files[p])) if cands else None


def bib_resources(tex: str) -> list[str]:
    """.bib names the paper uses, in order, deduplicated: `\\bibliography{a, b}`
    (".bib" appended if missing) and `\\addbibresource[...]{x.bib}`."""
    names: list[str] = []
    for m in re.finditer(
        r"\\(?:bibliography|addbibresource)\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}", tex
    ):
        for n in m.group(1).split(","):
            n = n.strip()
            if not n:
                continue
            if not n.endswith(".bib"):
                n += ".bib"
            if n not in names:
                names.append(n)
    return names


def _resolve(
    files: dict[str, str], name: str, main_dir: str = "", cur_dir: str = ""
) -> str | None:
    """The project file an `\\input`/`\\include` target names: relative to the main
    file's directory, then the including file's directory, then the project root;
    each with and without `.tex`. Paths are normalised and never leave the project."""
    name = name.strip()
    if not name:
        return None
    for base in (main_dir, cur_dir, ""):
        path = posixpath.normpath(posixpath.join(base, name))
        if path.startswith(("/", "../")) or path == "..":
            continue
        for cand in (path, path + ".tex"):
            if cand in files:
                return cand
    return None


def flatten(files: dict[str, str], main: str) -> str:
    """Inline \\input/\\include (max depth 10) and strip % comments (not \\%)."""
    return flatten_map(files, main)[0]


def flatten_map(files: dict[str, str], main: str) -> tuple[str, list[tuple[str, int]]]:
    """`flatten`, plus for each line of the result (index 0 = line 1) the
    (source file, 1-based source line) it starts in. An inlined file's last line
    joins the rest of the parent line, and that joined line maps to where it starts."""
    pat = re.compile(r"\\(?:input|include)\s*\{([^}]*)\}")
    main_dir = posixpath.dirname(main)

    def expand(path: str, depth: int) -> tuple[str, list[tuple[str, int]]]:
        text = blank_dead_code(_strip_comments(files.get(path, "")))
        if depth >= _MAX_DEPTH:
            return text, [(path, n) for n in range(1, text.count("\n") + 2)]
        out: list[str] = []
        lmap: list[tuple[str, int]] = []
        pos = 0
        src_line = 1  # source line at `pos`
        tail = [""]  # text of the current last output line

        def add(piece: str, pmap: list[tuple[str, int]] | None) -> None:
            nonlocal src_line
            literal = pmap is None
            if pmap is None:  # literal parent text
                pmap = [(path, src_line + k) for k in range(piece.count("\n") + 1)]
            # the piece's first line joins the current line. A line holding any
            # parent text maps to the parent; one made only of inlined text maps
            # to the inlined file.
            first = piece.partition("\n")[0]
            own_text = first.strip() if literal else not tail[0].strip()
            if lmap and own_text:
                lmap[-1] = pmap[0]
            lmap.extend(pmap if not lmap else pmap[1:])
            out.append(piece)
            tail[0] = (
                (tail[0] + piece) if "\n" not in piece else piece.rpartition("\n")[2]
            )

        for m in pat.finditer(text):
            lit = text[pos : m.start()]
            add(lit, None)
            src_line += lit.count("\n")
            target = _resolve(files, m.group(1), main_dir, posixpath.dirname(path))
            if target:
                t, tm = expand(target, depth + 1)
                add(t, tm)
            src_line += m.group(0).count("\n")
            pos = m.end()
        add(text[pos:], None)
        return "".join(out), lmap

    return expand(main, 0)


# --- citation sentences ---------------------------------------------------

_MATH = re.compile(
    r"(?<!\\)\$\$.*?(?<!\\)\$\$"
    r"|(?<!\\)\$.*?(?<!\\)\$"
    r"|\\\(.*?\\\)"
    r"|\\\[.*?\\\]"
    r"|\\begin\{(equation|align|eqnarray|displaymath|gather|multline)(\*?)\}.*?\\end\{\1\2\}",
    re.DOTALL,
)
_MACRO_DEF = re.compile(
    r"\\(?:re)?newcommand\*?\s*\{\\([A-Za-z]+)\}\s*(?:\[\d+\]\s*)?\{\s*\\([A-Za-z]+)\*?\s*\}"
)


_TEXT_DEF = re.compile(
    r"\\(?:(?:re)?newcommand|providecommand|DeclareRobustCommand)\*?\s*"
    r"(?:\{\\([A-Za-z]+)\}|\\([A-Za-z]+))\s*(?:\[0\]\s*)?(?=\{)"
    r"|\\def\s*\\([A-Za-z]+)\s*(?=\{)"
)
_FORMAT_CMDS = frozenset(_KEEP_ARG | {"textsf", "mbox", "text", "mathrm", "textnormal"})
_MAX_TEXT_MACRO = 40


def _plain_body(body: str) -> str | None:
    """`body` as plain text (formatting commands and `\\xspace` removed), or None when
    anything else (another macro, math, a parameter) is left."""
    body = re.sub(r"\\xspace\b|\\@", "", body)
    while True:
        new = re.sub(
            r"\\(" + "|".join(_FORMAT_CMDS) + r")\*?\s*\{([^{}]*)\}", r"\2", body
        )
        if new == body:
            break
        body = new
    body = body.replace("{}", "").replace("\\ ", " ").replace("~", " ")
    if re.search(r"[\\{}$#]", body):
        return None
    body = " ".join(body.split())
    return body if body and len(body) <= _MAX_TEXT_MACRO else None


def text_macros(tex: str) -> dict[str, str]:
    """Zero-argument macros whose body is plain text: `\\newcommand{\\sysname}
    {\\textsc{SpecOS}\\xspace}` -> {"sysname": "SpecOS"}. Formatting commands and
    `\\xspace` are dropped from the body; a body longer than 40 characters or holding
    another macro, math or a parameter is skipped. The last definition wins."""
    out: dict[str, str] = {}
    for m in _TEXT_DEF.finditer(tex):
        g = _balanced(tex, m.end())
        if g is None:
            continue
        name = m.group(1) or m.group(2) or m.group(3)
        body = _plain_body(g[0])
        if body is None:
            out.pop(name, None)
        else:
            out[name] = body
    return out


def box_names(tex: str) -> tuple[frozenset[str], frozenset[str]]:
    """(environments, macros) that set their content in a box: the box packages'
    own environments, the ones a paper defines from them (`\\newtcolorbox{insight}`,
    a `\\newenvironment` that opens a box) and macros that wrap their argument in
    one (`\\newcommand{\\takeaway}[1]{\\begin{tcolorbox}#1\\end{tcolorbox}}`)."""
    envs = set(_BOX_ENVS)
    envs.update(m.group(1) for m in _BOX_ENV_DEF.finditer(tex))

    def boxes(body: str) -> bool:
        # a box ENVIRONMENT: a block set apart. `\\colorbox` or `\\fbox` around a few
        # words in mid-sentence (a highlight) is not one
        return any(f"\\begin{{{e}}}" in body for e in envs)

    for m in _ENV_DEF.finditer(tex):
        g = _balanced(tex, _skip_ws(tex, _skip_optionals(tex, m.end())))
        if g and boxes(g[0]):
            envs.add(m.group(1))
    macros = set()
    for m in _ARG_MACRO_DEF.finditer(tex):
        g = _balanced(tex, m.end())
        if g and "#" in g[0] and boxes(g[0]):
            macros.add(m.group(1) or m.group(2))
    return frozenset(envs), frozenset(macros)


def _balanced(
    s: str, i: int, open_: str = "{", close: str = "}"
) -> tuple[str, int] | None:
    """Group starting at s[i] == open_; returns (content, index after the group)."""
    if i >= len(s) or s[i] != open_:
        return None
    depth = 0
    j = i
    while j < len(s):
        c = s[j]
        if c == "\\":
            j += 2
            continue
        if c == open_:
            depth += 1
        elif c == close:
            depth -= 1
            if depth == 0:
                return s[i + 1 : j], j + 1
        j += 1
    return None


def _skip_ws(s: str, i: int) -> int:
    while i < len(s) and s[i] in " \t\r\n\f":
        i += 1
    return i


def _skip_optionals(s: str, i: int, limit: int | None = None) -> int:
    n = 0
    while limit is None or n < limit:
        n += 1
        j = _skip_ws(s, i)
        g = _balanced(s, j, "[", "]")
        if g is None:
            return i
        i = g[1]
    return i


def _clean(text: str) -> str:
    text = re.sub(r"\(\s*\)|\[\s*\]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([,.;:?!)])", r"\1", text)
    text = re.sub(r"([(])\s+", r"\1", text)
    return re.sub(r"([,;:])(?=[.?!])", "", text)


def citation_sentences(tex: str) -> list[CiteSentence]:
    """Sentences of the document body that contain at least one citation."""
    cites = set(CITE_COMMANDS)
    for m in _MACRO_DEF.finditer(tex):
        if m.group(2) in CITE_COMMANDS:
            cites.add(m.group(1))
    start = tex.find("\\begin{document}")
    body = tex[start + len("\\begin{document}") :] if start >= 0 else tex
    end = body.find("\\end{document}")
    if end >= 0:
        body = body[:end]
    return _scan(_MATH.sub(" ", body), cites, "")


def all_sentences(tex: str, *, leak_check: bool = True) -> list[CiteSentence]:
    """Every sentence of the document body (with or without citations), with its
    1-based `line` in `tex`. Math is blanked like in `citation_sentences`. Zero-argument
    text macros (`text_macros`) are expanded, so `\\sysname employs ...` reads
    `SpecOS employs ...`; `citation_sentences` (the evaluation's) is not expanded."""
    cites = set(CITE_COMMANDS)
    for m in _MACRO_DEF.finditer(tex):
        if m.group(2) in CITE_COMMANDS:
            cites.add(m.group(1))
    start = tex.find("\\begin{document}")
    off = start + len("\\begin{document}") if start >= 0 else 0
    body = tex[off:]
    end = body.find("\\end{document}")
    if end >= 0:
        body = body[:end]
    # blank math but keep its newlines, so line numbers stay true
    body = _MATH.sub(lambda m: " " + "\n" * m.group(0).count("\n"), body)
    return _scan(
        body,
        cites,
        "",
        every=True,
        line0=tex.count("\n", 0, off) + 1,
        macros=text_macros(tex),
        leak_check=leak_check,
        boxes=box_names(tex),
    )


def _is_abbrev(prefix: str) -> bool:
    prefix = prefix.rstrip()
    return bool(
        _ABBREV_WORD.search(prefix[-12:]) or _ABBREV_INITIAL.search(prefix[-3:])
    )


def _names_a_key(text: str, keys: list[str]) -> bool:
    """The sentence text still contains one of its bib keys as a whole token
    (a key leaked through an unknown cite macro would give the answer away)."""
    return any(
        re.search(r"(?<![\w:-])" + re.escape(k) + r"(?![\w:-])", text) for k in keys
    )


def _scan(
    body: str,
    cites: set[str],
    section: str,
    *,
    every: bool = False,
    line0: int = 0,
    abstract: bool = False,
    macros: dict[str, str] | None = None,
    leak_check: bool = True,
    top: str = "",
    part: str = "",
    boxes: tuple[frozenset[str], frozenset[str]] = (frozenset(), frozenset()),
) -> list[CiteSentence]:
    """Sentences with citations; with `every`, all sentences, numbered from `line0`.
    `leak_check`: drop a sentence whose text still names one of its keys. `top`: the
    top-level section the text starts in."""
    out: list[CiteSentence] = []
    buf: list[str] = []
    keys: list[str] = []
    brackets: list[tuple[int, tuple[str, ...]]] = []
    depth = 0
    first: int | None = None  # index in body of the sentence's first character
    top_before_acks = top
    parts: list[str] = []  # the `part` outside each open non-prose environment

    def flush() -> None:
        nonlocal buf, keys, first, brackets
        if keys or every:
            text = _clean("".join(buf))
            uniq = list(dict.fromkeys(keys))
            line = line0 + body.count("\n", 0, first or 0) if every else 0
            if (keys or re.search(r"[A-Za-z]", text)) and not (
                leak_check and _names_a_key(text, uniq)
            ):
                out.append(
                    CiteSentence(
                        text,
                        uniq,
                        section,
                        line,
                        abstract,
                        top,
                        part,
                        tuple(brackets),
                    )
                )
        buf, keys, first, brackets = [], [], None, []

    i, n = 0, len(body)
    while i < n:
        c = body[i]
        if c == "\\":
            m = re.match(r"\\([A-Za-z]+)", body[i:])
            if not m:
                nxt = body[i + 1 : i + 2]
                if nxt == "\\":
                    buf.append(" ")
                elif nxt in "%&_#$":
                    buf.append(nxt)
                i += 2
                continue
            name = m.group(1)
            i += m.end()
            star = body[i : i + 1] == "*"
            if name in cites:
                j = i + 1 if star else i
                j = _skip_optionals(body, j, _MAX_CITE_OPTIONALS)
                g = _balanced(body, _skip_ws(body, j))
                if g:
                    if first is None:
                        first = i
                    got = [k.strip() for k in g[0].split(",") if k.strip()]
                    keys.extend(got)
                    if got:
                        at = len(WORD.findall(_clean("".join(buf))))
                        brackets.append((at, tuple(got)))
                    i = g[1]
                else:
                    i = j
            elif name in _SECTION_COMMANDS:
                flush()
                # a heading ends the abstract even when `\end{abstract}` is missing, so
                # an unterminated abstract cannot hide the rest of the paper from the scan
                abstract = False
                j = _skip_optionals(body, i + 1 if star else i)
                g = _balanced(body, _skip_ws(body, j))
                if g:
                    section = _clean(
                        re.sub(r"\\[A-Za-z]+\*?", "", g[0])
                        .replace("{", "")
                        .replace("}", "")
                    ).lower()
                    if name == "section":
                        top = section
                    i = g[1]
                else:
                    i = j
            elif name in ("par", "item", "begin", "end"):
                flush()
                if name in ("begin", "end"):
                    g = _balanced(body, _skip_ws(body, _skip_optionals(body, i)))
                    if g and g[0].strip() == "abstract":
                        abstract = name == "begin"
                    elif g and (
                        g[0].strip().rstrip("*") in _NONPROSE_ENVS
                        or g[0].strip().rstrip("*") in boxes[0]
                    ):
                        if name == "begin":
                            parts.append(part)
                            part = _NONPROSE_ENVS.get(g[0].strip().rstrip("*"), "box")
                        elif parts:
                            part = parts.pop()
                    elif g and g[0].strip() in ("acks", "acknowledgments"):
                        # acmart's \begin{acks}: its own top-level part
                        if name == "begin":
                            top_before_acks, top = top, "acknowledgments"
                        else:
                            top = top_before_acks
                    i = g[1] if g else i
            elif name == "abstract" and not star:
                # `\abstract{...}` command form: its text is scanned as abstract
                flush()
                g = _balanced(body, _skip_ws(body, _skip_optionals(body, i)))
                if g:
                    nested = line0 + body.count("\n", 0, i) if every else 0
                    out.extend(
                        _scan(
                            g[0],
                            cites,
                            section,
                            every=every,
                            line0=nested,
                            abstract=True,
                            macros=macros,
                            leak_check=leak_check,
                            top=top,
                            part=part,
                            boxes=boxes,
                        )
                    )
                    i = g[1]
            elif name in ("footnote", "caption"):
                # own text: its sentences and cites are extracted separately
                if name == "caption":
                    flush()
                j = _skip_optionals(body, i + 1 if star else i)
                g = _balanced(body, _skip_ws(body, j))
                if g:
                    nested = line0 + body.count("\n", 0, i) if every else 0
                    out.extend(
                        _scan(
                            g[0],
                            cites,
                            section,
                            every=every,
                            line0=nested,
                            abstract=abstract,
                            macros=macros,
                            leak_check=leak_check,
                            top=top,
                            part="caption" if name == "caption" else part,
                            boxes=boxes,
                        )
                    )
                    i = g[1]
                else:
                    i = j
            elif name in boxes[1]:
                # a macro that boxes its argument(s): each is scanned as a box
                flush()
                j = _skip_optionals(body, i + 1 if star else i)
                while True:
                    g = _balanced(body, _skip_ws(body, j))
                    if not g:
                        break
                    nested = line0 + body.count("\n", 0, j) if every else 0
                    out.extend(
                        _scan(
                            g[0],
                            cites,
                            section,
                            every=every,
                            line0=nested,
                            abstract=abstract,
                            macros=macros,
                            leak_check=leak_check,
                            top=top,
                            part="box",
                            boxes=boxes,
                        )
                    )
                    j = g[1]
                i = j
            elif macros and name in macros:
                if first is None:
                    first = i - len(name) - 1
                buf.append(macros[name])
                if body[i : i + 2] == "{}":  # `\sysname{} text`
                    i += 2
                elif body[i : i + 2] == "\\ ":  # `\sysname\ text`
                    buf.append(" ")
                    i += 2
            elif name in _DROP_ARG:
                j = _skip_optionals(body, i + 1 if star else i)
                g = _balanced(body, j)
                i = g[1] if g else j
            # _KEEP_ARG and unknown commands: drop the name, keep following text
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth = max(0, depth - 1)
        elif c == "~":
            buf.append(" ")
        elif c == "\n" and re.match(r"\n[ \t\r]*\n", body[i:]):
            flush()
            i = _skip_ws(body, i)
            continue
        elif c in ".?!" and depth == 0 and (i + 1 >= n or body[i + 1] in " \t\r\n"):
            if first is None:
                first = i
            buf.append(c)
            if c != "." or not _is_abbrev("".join(buf[:-1])):
                flush()
        else:
            if first is None and not c.isspace():
                first = i
            buf.append(c)
        i += 1
    flush()
    return out


# --- bibliographies -------------------------------------------------------


def _plain(s: str) -> str:
    s = re.sub(r"\\(?:emph|textit|textbf|textsc|em|it|bf)\b\s*", "", s)
    s = s.replace("\\&", "&").replace("~", " ")
    s = s.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", s).strip()


def document_title(tex: str) -> str | None:
    """Plain text of the first `\\title[short]{...}`; `\\\\` breaks become spaces."""
    tex = _strip_comments(tex)
    for m in re.finditer(r"\\title\b", tex):
        j = _skip_optionals(tex, m.end())
        g = _balanced(tex, _skip_ws(tex, j))
        if g is not None:
            title = _plain(re.sub(r"\\\\(?:\[[^\]]*\])?", " ", g[0]))
            return title or None
    return None


def _bib_fields(body: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    pos = 0
    pat = re.compile(r"([A-Za-z][\w-]*)\s*=\s*")
    while True:
        m = pat.search(body, pos)
        if not m:
            return fields
        i = m.end()
        if i < len(body) and body[i] == "{":
            g = _balanced(body, i)
            val, pos = (g[0], g[1]) if g else (body[i + 1 :], len(body))
        elif i < len(body) and body[i] == '"':
            j = i + 1
            depth = 0
            while j < len(body) and not (body[j] == '"' and depth == 0):
                depth += {"{": 1, "}": -1}.get(body[j], 0)
                j += 1
            val, pos = body[i + 1 : j], j + 1
        else:
            j = body.find(",", i)
            j = len(body) if j < 0 else j
            val, pos = body[i:j], j
        fields[m.group(1).lower()] = _plain(val)


def _url_text(s: str) -> str:
    return re.sub(r"\\url\s*", "", s).strip()


def parse_bib(bib: str) -> dict[str, dict]:
    """BibTeX key -> {"title", "doi", "year", "eprint", "author", "venue", "type", "url", "howpublished", "note"} (braces removed; "" if absent)."""
    out: dict[str, dict] = {}
    for m in re.finditer(r"@(\w+)\s*([{(])\s*([^,\s{}]+)\s*,", bib):
        if m.group(1).lower() in {"comment", "string", "preamble"}:
            continue
        close = "}" if m.group(2) == "{" else ")"
        g = _balanced(bib, m.start(2), m.group(2), close)
        f = _bib_fields(g[0][g[0].find(",") + 1 :] if g else bib[m.end() :])
        doi = re.sub(
            r"^https?://(?:dx\.)?doi\.org/", "", f.get("doi", ""), flags=re.IGNORECASE
        )
        out[m.group(3)] = {
            "title": f.get("title", ""),
            "doi": doi,
            "year": f.get("year", ""),
            "eprint": f.get("eprint", ""),
            "author": f.get("author", ""),
            "venue": f.get("booktitle") or f.get("journal", ""),
            "type": m.group(1).lower(),
            "url": _url_text(f.get("url", "")),
            "howpublished": _url_text(f.get("howpublished", "")),
            "note": f.get("note", ""),
        }
    return out


def parse_bbl(bbl: str) -> dict[str, dict]:
    """\\bibitem key -> {"title"}: the longest \\newblock segment, else text between the first two periods."""
    out: dict[str, dict] = {}
    items = list(re.finditer(r"\\bibitem\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}", bbl))
    for k, m in enumerate(items):
        stop = items[k + 1].start() if k + 1 < len(items) else len(bbl)
        body = bbl[m.end() : stop]
        body = body.split("\\end{thebibliography}")[0]
        blocks = [_plain(b) for b in body.split("\\newblock")[1:]]
        blocks = [b for b in blocks if b]
        if blocks:
            title = max(blocks, key=len).rstrip(".").strip()
        else:
            text = _plain(body)
            p1 = text.find(".")
            p2 = text.find(".", p1 + 1) if p1 >= 0 else -1
            title = text[p1 + 1 : p2].strip() if p2 > p1 >= 0 else text
        out[m.group(1).strip()] = {"title": title}
    return out
