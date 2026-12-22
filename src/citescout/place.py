"""Where a citation goes in LaTeX source: the command line's port of the extensions'
placement rules (`extensions/vscode/src/core/locate.ts`, `latex.ts`,
`extensions/overleaf/src/core/cite.ts`). Pure functions over text and offsets.

`extensions/shared/placement-cases.json` is run by both implementations (pytest and
vitest), so they cannot drift apart.

- `locate`: the sentence (the scanner's cleaned text) in the source, near a line.
- `spot_point`: where the cite for one spot of that sentence goes.
- `insertion_point`: rule B, where the cite for a whole sentence goes.
- `cite_edit`: the edit that cites a key at a point (joins an adjacent cite command).
"""

from __future__ import annotations

import bisect
import difflib
import re
from typing import NamedTuple

ABBREV = re.compile(
    r"(?:^|[^A-Za-z])(?:e\.g|i\.e|w\.r\.t|et al|etc|approx|resp|viz|vs|cf|pp|vol|Figs?"
    r"|Secs?|Sects?|Eqs?|Tabs?|Thms?|Lems?|Defs?|Props?|Algs?|Chs?)\.$",
    re.IGNORECASE,
)
BOUNDARY_CMD = re.compile(
    r"^(?:item|bibitem|begin|end|part|chapter|(?:sub)*section|(?:sub)?paragraph)$"
)
MATH_ENV = re.compile(
    r"^(?:equation|align|alignat|flalign|gather|multline|eqnarray|displaymath|math)\*?$"
)
CITE_LIKE = re.compile(
    r"^(?:[a-z]*cite[a-z]*|ref|eqref|pageref|autoref|cref|Cref|nameref|label)$",
    re.IGNORECASE,
)
TERMINAL = ".?!。？！"
CLOSERS = "'\"’”)"
_WORD = re.compile(r"[^\W_]+")
# accent macros are part of the word: caf\'e reads cafe
_ACCENT = re.compile(
    r"\\(?:['\"^`~=.]|[uvHcdbkr](?=[\s{]))\s*(?:\{\s*\\?([A-Za-z])\s*\}|\\?([A-Za-z]))"
)
_LETTER = re.compile(r"[A-Za-z]")
_ALNUM = re.compile(r"[^\W_]")


class Span(NamedTuple):
    start: int
    end: int


class Tok(NamedTuple):
    w: str
    start: int
    end: int


class Edit(NamedTuple):
    start: int
    end: int
    text: str


# -- LaTeX helpers ---------------------------------------------------------------------


def is_abbrev(text: str, j: int) -> bool:
    """The `.` at `j` ends a known abbreviation (e.g., et al., Fig.)."""
    return bool(ABBREV.search(text[max(0, j - 10) : j + 1]))


def skip_group(text: str, i: int, to: int | None = None) -> int:
    """Index after the balanced {...} / [...] group starting at `i` (or `i`)."""
    to = len(text) if to is None else to
    if i >= len(text) or text[i] not in "{[":
        return i
    opener = text[i]
    closer = "}" if opener == "{" else "]"
    d = 0
    j = i
    while j < to:
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == opener:
            d += 1
        elif c == closer:
            d -= 1
            if d == 0:
                return j + 1
        j += 1
    return to


def skip_args(text: str, j: int, to: int | None = None) -> int:
    """Index after a command's optional star and its directly following arguments."""
    to = len(text) if to is None else to
    if j < len(text) and text[j] == "*":
        j += 1
    while True:
        k = j
        while k < to and text[k] in " \t":
            k += 1
        if k >= len(text) or text[k] not in "{[":
            return j
        j = skip_group(text, k, to)


def command_name(text: str, i: int) -> str:
    """Name of the control word at `i` (text[i] == "\\"), or ""."""
    j = i + 1
    while j < len(text) and _LETTER.match(text[j]):
        j += 1
    return text[i + 1 : j]


def skip_boundary(text: str, i: int, to: int | None = None) -> int:
    """Index after the structural boundary starting at `i` (\\item, \\begin, \\end,
    sectioning, display math, a math environment, \\label), or -1."""
    to = len(text) if to is None else to
    for opener, closer in (("\\[", "\\]"), ("$$", "$$")):
        if text.startswith(opener, i):
            c = text.find(closer, i + 2)
            return to if c < 0 or c + 2 > to else c + 2
    if i >= len(text) or text[i] != "\\":
        return -1
    name = command_name(text, i)
    if not BOUNDARY_CMD.match(name) and name != "label":
        return -1
    after = skip_args(text, i + 1 + len(name), to)
    if name == "begin":
        m = re.match(r"\{([^}]*)\}", text[i + 6 : i + 40])
        env = m.group(1) if m else ""
        if MATH_ENV.match(env):
            tag = f"\\end{{{env}}}"
            c = text.find(tag, after)
            return to if c < 0 or c + len(tag) > to else c + len(tag)
    return after


def is_boundary(text: str, i: int) -> bool:
    """A block boundary that ends a sentence starts at `i`."""
    if text.startswith("\\[", i) or text.startswith("$$", i):
        return True
    return (
        i < len(text)
        and text[i] == "\\"
        and bool(BOUNDARY_CMD.match(command_name(text, i)))
    )


# -- words -----------------------------------------------------------------------------


def _read_word(text: str, i: int) -> tuple[str, int] | None:
    w = []
    j = i
    while True:
        m = _WORD.match(text, j)
        if m:
            w.append(m.group(0))
            j = m.end()
            continue
        if j < len(text) and text[j] == "\\":
            a = _ACCENT.match(text, j)
            if a:
                w.append(a.group(1) or a.group(2))
                j = a.end()
                continue
        break
    return ("".join(w).lower(), j) if w else None


def tokenize(text: str, comments: bool = True) -> list[Tok]:
    """Lowercase words of LaTeX source (or of cleaned text, `comments` off) with their
    offsets. Skips comments, math, cite/ref/label commands with their arguments,
    control-word names and `~`."""
    out: list[Tok] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch == "%" and comments:
            nl = text.find("\n", i)
            i = n if nl < 0 else nl
        elif ch == "\\":
            word = _read_word(text, i)
            if word:
                out.append(Tok(word[0], i, word[1]))
                i = word[1]
                continue
            nx = text[i + 1] if i + 1 < n else ""
            if nx in ("(", "["):
                close = text.find("\\)" if nx == "(" else "\\]", i + 2)
                i = i + 2 if close < 0 else close + 2
            elif nx and _LETTER.match(nx):
                name = command_name(text, i)
                i += 1 + len(name)
                if CITE_LIKE.match(name):
                    i = skip_args(text, i)
                elif i < n and text[i] == "*":
                    i += 1
            else:
                i += 2
        elif ch == "$":
            dbl = text.startswith("$$", i)
            close = text.find("$$" if dbl else "$", i + (2 if dbl else 1))
            i = i + 1 if close < 0 else close + (2 if dbl else 1)
        else:
            word = _read_word(text, i)
            if word:
                out.append(Tok(word[0], i, word[1]))
                i = word[1]
            else:
                i += 1
    return out


class DocIndex:
    """Tokens and line starts of one document text (build once, locate many)."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.toks = tokenize(text)
        self.line_starts = [0]
        p = text.find("\n")
        while p >= 0:
            self.line_starts.append(p + 1)
            p = text.find("\n", p + 1)

    def line_of(self, off: int) -> int:
        return bisect.bisect_right(self.line_starts, off) - 1

    def hint_offset(self, line: int) -> int:
        """Offset of the first non-blank character of the 0-based `line`."""
        p = self.line_starts[min(max(0, line), len(self.line_starts) - 1)]
        while p < len(self.text) and self.text[p] in " \t":
            p += 1
        return p


# -- sentence ends ---------------------------------------------------------------------


def _rel_depth(text: str, start: int, to: int) -> int:
    d = 0
    i = start
    while i < to:
        c = text[i]
        if c == "\\":
            i += 1
        elif c == "%":
            nl = text.find("\n", i)
            i = to if nl < 0 or nl >= to else nl
        elif c == "{":
            d += 1
        elif c == "}":
            d -= 1
        i += 1
    return d


def _is_blank_line_at(text: str, nl: int) -> bool:
    chunk = text[nl : nl + 64]
    return bool(re.match(r"\n[ \t]*\r?\n", chunk) or re.match(r"\n[ \t]*\r?$", chunk))


def terminal_at(text: str, j: int) -> bool:
    """A terminal mark that ends a sentence: not inside a word/number, not an
    abbreviation."""
    c = text[j]
    if c not in TERMINAL:
        return False
    if c != ".":
        return True
    if j + 1 < len(text) and _ALNUM.match(text[j + 1]):
        return False
    return not is_abbrev(text, j)


def extend_end(text: str, start: int, last_end: int) -> int:
    """The end of a sentence that starts at `start` and whose last word ends at
    `last_end`: extended over `~`, inline math, \\ref/\\cite commands, closing braces
    and quotes, abbreviation dots, up to and including the terminal punctuation.
    Never crosses a blank line or a block boundary."""
    depth = max(0, _rel_depth(text, start, last_end))
    e = j = last_end
    n = len(text)
    while j < n:
        c = text[j]
        if c in " \t\r~":
            j += 1
            continue
        if c == "\n":
            if _is_blank_line_at(text, j):
                break
            j += 1
            continue
        if c == "%":
            nl = text.find("\n", j)
            j = n if nl < 0 else nl
            continue
        if c == "}":
            if depth == 0:
                break
            depth -= 1
            e = j = j + 1
            continue
        if c == "$":
            if text.startswith("$$", j):
                break
            close = text.find("$", j + 1)
            if close < 0:
                break
            e = j = close + 1
            continue
        if c == "\\":
            nx = text[j + 1] if j + 1 < n else ""
            if nx == "(":
                close = text.find("\\)", j + 2)
                if close < 0:
                    break
                e = j = close + 2
                continue
            if nx in (",", ";", " "):
                j += 2
                continue
            name = command_name(text, j)
            if name and CITE_LIKE.match(name):
                e = j = skip_args(text, j + 1 + len(name))
                continue
            break
        if c in CLOSERS:
            e = j = j + 1
            continue
        if c in TERMINAL:
            e = j = j + 1
            if not terminal_at(text, j - 1) or depth > 0:
                continue
            while e < n and text[e] in CLOSERS:
                e += 1
            return e
        break
    return e


def insertion_point(text: str, span: Span) -> int:
    """Rule B: where the cite for the sentence in `span` goes, never outside it.
    Before the last terminal punctuation (outside braces, brackets and math; not an
    abbreviation or decimal); otherwise (or when words follow it) at the end of the
    last word or closing construct."""
    end = min(span.end, len(text))
    depth = brack = 0
    last_term = -1
    after_term = False
    last_content = -1

    def content(to: int) -> None:
        nonlocal last_content, after_term
        last_content = to
        if last_term >= 0:
            after_term = True

    j = max(0, span.start)
    while j < end:
        c = text[j]
        if c in " \t\r\n~":
            j += 1
            continue
        if c == "%":
            nl = text.find("\n", j)
            j = end if nl < 0 or nl > end else nl
            continue
        if depth == 0 and brack == 0 and is_boundary(text, j):
            if last_content >= 0:
                break  # the range ends before the next block
            j = max(skip_boundary(text, j, end), j + 1)
            continue
        if c == "\\":
            nx = text[j + 1] if j + 1 < len(text) else ""
            if nx == "\\":  # line break
                j = skip_args(text, j + 2, end)
                continue
            if nx in ("(", "["):
                close = text.find("\\)" if nx == "(" else "\\]", j + 2)
                j = end if close < 0 or close + 2 > end else close + 2
                content(j)
                continue
            if nx in (",", ";", ":", "!", " "):
                j += 2
                continue
            name = command_name(text, j)
            j += 1 + len(name) if name else 2
            content(min(j, end))
            continue
        if c == "$":
            dbl = text.startswith("$$", j)
            close = text.find("$$" if dbl else "$", j + (2 if dbl else 1))
            j = end if close < 0 or close >= end else close + (2 if dbl else 1)
            content(j)
            continue
        if c == "{":
            depth += 1
            j += 1
            continue
        if c == "}":
            if depth == 0:
                # the span began inside a group that ends here (a heading macro in
                # front of the sentence): the sentence goes on, and punctuation
                # inside that group was not its end
                j += 1
                last_content = j
                last_term = -1
                after_term = False
                continue
            depth -= 1
            j += 1
            content(j)
            continue
        if c == "[":
            brack += 1
            j += 1
            continue
        if c == "]":
            brack = max(0, brack - 1)
            j += 1
            content(j)
            continue
        if c in CLOSERS:
            j += 1
            last_content = j
            continue
        if depth == 0 and brack == 0 and terminal_at(text, j):
            last_content = j + 1
            last_term = j
            after_term = False
            j += 1
            continue
        j += 1
        content(j)
    if last_term >= 0 and not after_term:
        p = last_term
        while text[p] == "." and p > span.start and text[p - 1] == ".":
            p -= 1  # ellipsis
        return p
    if last_content >= 0:
        return last_content
    return end


# -- finding the sentence --------------------------------------------------------------


def _paragraph(text: str, off: int) -> tuple[int, int]:
    """The paragraph (text between blank lines) around `off`."""
    ps, pe = 0, len(text)
    for m in re.finditer(r"\n[ \t]*\r?\n", text):
        if m.end() <= off:
            ps = m.end()
        elif m.start() >= off:
            pe = m.start()
            break
        else:
            ps = m.end()
    return ps, pe


def _exact(idx: DocIndex, words: list[str], hint: int, max_lines: float) -> Span | None:
    toks = idx.toks
    n = len(words)
    hint_line = idx.line_of(hint)
    best, best_key = -1, (float("inf"), float("inf"))
    first = words[0]
    for i in range(len(toks) - n + 1):
        if toks[i].w != first:
            continue
        if any(toks[i + k].w != words[k] for k in range(1, n)):
            continue
        ld = abs(idx.line_of(toks[i].start) - hint_line)
        if ld > max_lines:
            continue
        key = (ld, abs(toks[i].start - hint))
        if key < best_key:
            best, best_key = i, key
    if best < 0:
        return None
    start = toks[best].start
    return Span(start, extend_end(idx.text, start, toks[best + n - 1].end))


def _fuzzy(idx: DocIndex, words: list[str], hint: int) -> Span | None:
    """The cheapest window of the paragraph around the hint that reads like `words`
    (edit distance over words, free start and end); at most 30% edits, none for
    fewer than 4 words."""
    bs, be = _paragraph(idx.text, hint)
    pool = [t for t in idx.toks if t.start >= bs and t.end <= be]
    n, m = len(words), len(pool)
    if m == 0:
        return None
    max_cost = 0 if n < 4 else int(0.3 * n)
    prev = [0] * (m + 1)
    prev_s = list(range(m + 1))
    for i in range(1, n + 1):
        cur = [i] + [0] * m
        cur_s = [0] * (m + 1)
        si = words[i - 1]
        for j in range(1, m + 1):
            v = prev[j - 1] + (0 if si == pool[j - 1].w else 1)
            s = prev_s[j - 1]
            if prev[j] + 1 < v:
                v, s = prev[j] + 1, prev_s[j]
            if cur[j - 1] + 1 < v:
                v, s = cur[j - 1] + 1, cur_s[j - 1]
            cur[j], cur_s[j] = v, s
        prev, prev_s = cur, cur_s
    best_cost = min(prev[1:])
    if best_cost > max_cost:
        return None
    j = next(j for j in range(1, m + 1) if prev[j] == best_cost)
    start = pool[min(prev_s[j], j - 1)].start
    return Span(start, extend_end(idx.text, start, pool[j - 1].end))


def locate(
    doc: DocIndex | str, sentence: str, line: int, *, max_lines: float = 60
) -> tuple[Span, bool] | None:
    """`sentence` (the scanner's cleaned text) in the source, near the 1-based `line`:
    (span from its first word to the sentence end, approximate?). Exact word match
    nearest the line first, then the fuzzy alignment in the paragraph around it; None
    when the text is not there."""
    idx = DocIndex(doc) if isinstance(doc, str) else doc
    words = [t.w for t in tokenize(sentence, comments=False)]
    if not words:
        return None
    hint = idx.hint_offset(line - 1)
    span = _exact(idx, words, hint, max_lines)
    if span is not None:
        return span, False
    span = _fuzzy(idx, words, hint)
    return (span, True) if span is not None else None


def spot_point(text: str, span: Span, sentence: str, spot: tuple[int, int]) -> int:
    """Where the cite for the spot `spot` (character offsets in the cleaned
    `sentence`) goes inside the sentence's source `span`: right after the spot's last
    word (and the braces and quotes that close around it). A spot that ends the
    sentence, or that cannot be mapped to the source, gets rule B (`insertion_point`)."""
    s_toks = tokenize(sentence, comments=False)
    inside = [
        k for k, t in enumerate(s_toks) if t.start >= spot[0] and t.end <= spot[1]
    ]
    if not inside:
        return insertion_point(text, span)
    d_toks = [t for t in tokenize(text[span.start : span.end])]
    sm = difflib.SequenceMatcher(
        None, [t.w for t in s_toks], [t.w for t in d_toks], autojunk=False
    )
    mapped: dict[int, int] = {}
    for a, b, size in sm.get_matching_blocks():
        for k in range(size):
            mapped[a + k] = b + k
    last = next((mapped[k] for k in reversed(inside) if k in mapped), None)
    if last is None:
        return insertion_point(text, span)
    first = next((mapped[k] for k in inside if k in mapped), last)
    # a run-in heading (a bold "Data Deduplication." before the sentence) is not
    # a place to cite: the same words later in the sentence, else the sentence end
    head = _heading_end(text, span, d_toks)
    if head is not None and span.start + d_toks[last].end <= head:
        words = [s_toks[k].w for k in inside]
        again = _find_words(d_toks, words, head - span.start)
        if again is None:
            return insertion_point(text, span)
        first, last = again, again + len(words) - 1
    p = _after_token(text, span, d_toks[first].start, d_toks[last].end)
    if inside[-1] == len(s_toks) - 1 and last == len(d_toks) - 1:
        # the spot ends the sentence: rule B (before the final mark, after what
        # closes around the sentence), unless only a parenthesis opened before the
        # spot stands between: "(e.g., S3, R2)." cites R2 inside it
        end = insertion_point(text, span)
        between = text[p:end]
        if not (")" in between and not between.strip(" \t\r\n~)" + CLOSERS)):
            return end
    return p


_GLUE = "+*#"  # "FM++", "C#": signs that belong to the name before them


def _after_token(text: str, span: Span, first: int, last_end: int) -> int:
    r"""The point after the spot whose words run from `first` to `last_end` (offsets
    in the span): past the rest of a glued token ("CountSketch-based", "FM++"), the
    braces that close around it, closing quotes, and a closing parenthesis only when
    its opening one is inside the spot ("Content-Defined Chunking (CDC)"; in
    "(e.g., S3, R2)" the cite for R2 stays inside)."""
    p = span.start + last_end
    while p < span.end:
        c = text[p]
        if c == "-" and text.startswith("--", p):
            break  # a dash, not a hyphen
        nxt = text[p + 1] if p + 1 < span.end else ""
        if c in _GLUE or (c in "-/" and nxt.isalnum()) or c.isalnum():
            p += 1
        else:
            break
    start = span.start + first
    depth = _rel_depth(text, span.start, p)
    while p < span.end:
        c = text[p]
        if c == "}" and depth > 0:
            depth -= 1
            p += 1
        elif c == ")":
            if text.count("(", start, p) <= text.count(")", start, p):
                break  # opened before the spot: the cite goes inside
            p += 1
        elif c in CLOSERS:
            p += 1
        else:
            break
    return p


_HEAD_OPEN = re.compile(r"\\([A-Za-z]+)\*?\s*\{\s*$")
# commands whose argument is a heading whatever it ends with
_HEAD_CMDS = frozenset(
    {"paragraph", "subparagraph", "section", "subsection", "subsubsection"}
)
MAX_HEADING_WORDS = 12


def _heading_end(text: str, span: Span, d_toks: list[Tok]) -> int | None:
    r"""The offset after a run-in heading that opens the sentence, or None. A heading
    here: the sentence starts inside a command's group (`\textbf{...}`,
    `\paragraph{...}`, a project's own `\phead{...}`), the group ends with a full
    stop, `?` or `!`, is short, and the sentence goes on after it. A label ending in
    a colon ("\item \textbf{ZipNN:} a codec ...") is not a heading: authors cite the
    named thing right there."""
    opened = _HEAD_OPEN.search(text[max(0, span.start - 40) : span.start])
    if not opened:
        return None
    close = skip_group(text, text.rfind("{", 0, span.start), span.end)
    if close <= span.start or close >= span.end:
        return None
    body = text[span.start : close - 1].rstrip()
    if not body or (body[-1] not in TERMINAL and opened.group(1) not in _HEAD_CMDS):
        return None
    inside = [t for t in d_toks if span.start + t.end <= close]
    if not inside or len(inside) > MAX_HEADING_WORDS or len(inside) == len(d_toks):
        return None
    return close


def _find_words(d_toks: list[Tok], words: list[str], from_off: int) -> int | None:
    """Index of the first run of `words` among the tokens starting at or after
    `from_off` (an offset in the span)."""
    n = len(words)
    for i in range(len(d_toks) - n + 1):
        if d_toks[i].start >= from_off and all(
            d_toks[i + k].w == words[k] for k in range(n)
        ):
            return i
    return None


# -- the edit --------------------------------------------------------------------------

_NAMES = "cite|citep|citet|autocite|parencite|textcite"
_CITE_BODY = rf"\\(?:{_NAMES})\*?(?:\[[^\]]*\])*\{{([^}}]*)\}}"
_CITE_AFTER = re.compile(_CITE_BODY)
_CITE_BEFORE = re.compile(_CITE_BODY + r"$")
_GAP = " \t\r\n~"


def cited_keys(text: str) -> set[str]:
    """The keys cited in `text` (a piece of LaTeX source)."""
    return {
        k.strip() for m in _CITE_AFTER.finditer(text) for k in m.group(1).split(",")
    } - {""}


def cite_edit(text: str, at: int, key: str, command: str = "cite") -> Edit | None:
    """The edit that cites `key` at `at`, or None when it is already cited there.
    A point after `.`, `,` or `;` moves in front of it. A cite command directly
    before or after the point (only spaces, a line break or `~` between) takes the
    key; otherwise `~\\<command>{key}` is inserted."""

    def join(keys: str, close: int) -> Edit | None:
        if any(k.strip() == key for k in keys.split(",")):
            return None
        return Edit(close, close, key if not keys.strip() else f",{key}")

    p = at
    if (
        p > 0
        and text[p - 1] in ".,;"
        and not (text[p - 1] == "." and is_abbrev(text, p - 1))
    ):
        p -= 1
    q = p
    while q > 0 and text[q - 1] in _GAP:
        q -= 1
    before = _CITE_BEFORE.search(text[:q])
    if before:
        return join(before.group(1), q - 1)
    a = at
    while a < len(text) and text[a] in _GAP:
        a += 1
    after = _CITE_AFTER.match(text, a)
    if after:
        return join(after.group(1), after.end() - 1)
    return Edit(p, p, f"~\\{command}{{{key}}}")


def apply_edits(text: str, edits: list[Edit]) -> str:
    """`text` with `edits` applied (offsets refer to the original text; edits at the
    same point keep their order)."""
    out = text
    for e in sorted(enumerate(edits), key=lambda x: (x[1].start, x[0]), reverse=True):
        _, ed = e
        out = out[: ed.start] + ed.text + out[ed.end :]
    return out


def mask_dead_text(text: str) -> str:
    """`text` with `%` comments and disabled blocks (`\\if 0 ... \\fi`,
    `\\iffalse ... \\fi`) replaced by spaces (a comment-only line keeps one `%`).
    Offsets and line breaks stay, so a position found in the mask is a position in
    the file; a sentence is then never found (and a citation never placed) inside
    text that is not part of the paper."""
    from citescout.evaluation.latex import blank_dead_code

    out = []
    for line in text.split("\n"):
        i = 0
        while i < len(line):
            if line[i] == "\\":
                i += 2
                continue
            if line[i] == "%":
                cr = "\r" if line.endswith("\r") else ""
                # a line that is only a comment keeps its `%`: it must not read as a
                # blank line (TeX joins the lines around it; no paragraph ends there)
                keep = "" if line[:i].strip() else "%"
                line = (
                    line[:i] + keep + " " * (len(line) - i - len(cr) - len(keep)) + cr
                )
                break
            i += 1
        out.append(line)
    return blank_dead_code("\n".join(out))
