"""Text normalization helpers."""

import re

from unidecode import unidecode

_MAX_CHARS = 2000


def paper_text(title: str, abstract: str | None) -> str:
    """Text embedded for a paper: 'title. abstract', or the title alone."""
    text = f"{title}. {abstract}" if abstract and abstract.strip() else title
    return text[:_MAX_CHARS]


def normalize_title(t: str) -> str:
    """ASCII-fold, lowercase, replace non-alphanumerics with spaces, collapse spaces."""
    t = unidecode(t).lower()
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return t.strip()


_CAP = "[A-Z\u00c0-\u00de]"
_NAME_WORD = rf"(?:{_CAP}[\w'\u2019-]*\.?)"
_NAME = rf"{_CAP}[\w'\u2019-]+(?:\s+{_NAME_WORD}){{1,3}}"
_AUTHOR_PREFIX = re.compile(
    rf"^{_NAME}(?:\s*,\s*(?:and\s+)?{_NAME})+(?:,)?(?:\s*,?\s+and\s+{_NAME})?\.\s+"
    rf"|^{_NAME}\s+and\s+{_NAME}\.\s+"
)


def strip_author_prefix(title: str) -> str:
    """Drop a leading 'Name Name, Name Name, and Name Name. ' author list (PDF extraction glue).

    Returns the input unchanged when nothing matches or the rest is under 15 characters.
    """
    m = _AUTHOR_PREFIX.match(title)
    if not m:
        return title
    rest = title[m.end() :]
    return rest if len(rest.strip()) >= 15 else title


_COMMENT = re.compile(r"(?<!\\)%[^\n]*")
_CITE = re.compile(r"\\[a-zA-Z]*[Cc]ite[a-zA-Z]*\*?(?:\s*\[[^\]]*\])*(?:\s*\{[^}]*\})+")
_REF = re.compile(r"\\(?:ref|eqref|label)\{[^}]*\}")
_STYLE_OPEN = re.compile(r"\\(?:emph|textbf|textit)\{")
_MATH = re.compile(r"\$([^$]*)\$")
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([.,;:!?])")
_DOCUMENT = re.compile(r"\\begin\{document\}(.*?)(?:\\end\{document\}|\Z)", re.DOTALL)
_PREAMBLE_LINE = re.compile(
    r"^[ \t]*\\(?:documentclass|usepackage)\b[^\n]*$", re.MULTILINE
)
_ENV_MARKER = re.compile(r"\\(?:begin|end)\{[^}]*\}(?:\[[^\]]*\])?")
_SECTION = re.compile(r"\\(?:sub)*(?:section|paragraph)\*?(?:\[[^\]]*\])?\{([^}]*)\}")
_BARE_COMMANDS = re.compile(r"\\(?:maketitle|item)\b(?:\[[^\]]*\])?")


def _unwrap_styles(text: str) -> str:
    """Replace \\emph{..}/\\textbf{..}/\\textit{..} by their (brace-balanced) content."""
    while m := _STYLE_OPEN.search(text):
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        end = i if depth == 0 else len(text)
        inner = text[m.end() : end - 1 if depth == 0 else end]
        text = text[: m.start()] + inner + text[end:]
    return text


def clean_latex(text: str) -> str:
    """Strip common LaTeX markup (citations, refs, comments, styling, inline math).

    Whole documents are reduced to the text between \\begin{document} and
    \\end{document}; preamble lines, environment markers, \\maketitle and \\item
    are dropped and \\section{X} becomes X. Not a LaTeX parser: only the
    constructs that appear in pasted prose.
    """
    text = _COMMENT.sub("", text)
    if m := _DOCUMENT.search(text):
        text = m.group(1)  # whole document: only the body counts
    text = _PREAMBLE_LINE.sub("", text)
    text = _ENV_MARKER.sub(" ", text)
    text = _SECTION.sub(r" \1 ", text)
    text = _BARE_COMMANDS.sub(" ", text)
    text = _CITE.sub("", text)
    text = _REF.sub("", text)
    text = _unwrap_styles(text).replace("{", "").replace("}", "")
    text = text.replace(r"\$", "\x00")
    text = _MATH.sub(r"\1", text)
    text = text.replace("\x00", "$").replace(r"\%", "%").replace("~", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return _SPACE_BEFORE_PUNCT.sub(r"\1", text)


def normalize_ws(text: str) -> str:
    """Collapse whitespace and lowercase."""
    return re.sub(r"\s+", " ", text).strip().lower()


def title_similarity(a: str, b: str) -> float:
    """0-100 token-sort similarity of two titles after normalization."""
    from rapidfuzz import fuzz

    return fuzz.token_sort_ratio(normalize_title(a), normalize_title(b))


def model_key(name: str) -> str:
    """A model's name as compared between the index and an embedder: one model goes by
    several spellings. Our GPU server calls it "qwen3-embedding-8b", a provider
    "Qwen/Qwen3-Embedding-8B", Ollama adds ":latest". Case, the organisation before
    the slash and that tag are ignored."""
    name = name.strip().lower().removesuffix(":latest")
    return name.rsplit("/", 1)[-1]
