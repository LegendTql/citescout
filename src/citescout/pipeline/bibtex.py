"""Cite keys and BibTeX, built only from verified metadata (never LLM output)."""

from __future__ import annotations

import re
import string
from urllib.parse import urlsplit

from unidecode import unidecode

from citescout.ccf import ccf_lookup
from citescout.models import Paper
from citescout.sources.base import SourceError
from citescout.sources.dblp import Dblp

_STOPWORDS = frozenset(
    [
        "a",
        "an",
        "the",
        "of",
        "on",
        "in",
        "for",
        "and",
        "to",
        "with",
        "towards",
        "toward",
        "via",
        "from",
        "by",
        "at",
        "is",
        "are",
    ]
)
_SPECIALS = re.compile(r"([&%$#_{}])")


def _escape(text: str) -> str:
    return _SPECIALS.sub(r"\\\1", text)


def make_cite_key(paper: Paper, taken: set[str]) -> str:
    last = ""
    if paper.authors:
        tokens = paper.authors[0].split()
        if tokens:
            last = re.sub(r"[^a-z]", "", unidecode(tokens[-1]).lower())
    year = str(paper.year) if paper.year is not None else ""
    words = re.findall(r"[a-z0-9]+", unidecode(paper.title).lower())
    word = next((w for w in words if w not in _STOPWORDS), "")
    base = f"{last}{year}{word}" or "ref"
    key, i = base, 0
    low = {t.lower() for t in taken}  # BibTeX keys do not distinguish case
    while key.lower() in low:
        i += 1
        # b, c, ..., z, then zb, zc... never reached in practice
        key = base + (string.ascii_lowercase[i] if i < 26 else f"z{i}")
    taken.add(key)
    return key


def _render(entry: str, cite_key: str, fields: list[tuple[str, str]]) -> str:
    """Render an entry; fields whose value is blank are never emitted."""
    body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields if v.strip())
    return f"@{entry}{{{cite_key},\n{body}\n}}\n"


def _pages(pages: str) -> str:
    return _escape(re.sub(r"\s*[-\u2010-\u2015]+\s*", "--", pages.strip()))


_GROUP_AUTHOR = re.compile(
    r"\b(?:Team|Collaboration|Consortium|Group|Inc\.?|LLC|Ltd\.?)$"
)


def _author(name: str) -> str:
    """One author for BibTeX: a team or company is braced, so BibTeX does not split
    it into a first and a last name ("{Gemma Team}")."""
    name = _escape(name.strip())
    return f"{{{name}}}" if _GROUP_AUTHOR.search(name) else name


def _authors_field(paper: Paper) -> list[tuple[str, str]]:
    names = [_author(a) for a in paper.authors if a.strip()]
    return [("author", " and ".join(names))] if names else []


# venues whose papers appear in a journal (the conference is where they are given):
# a paper of theirs is cited as a journal article, with volume, number and article
JOURNAL_FIRST = {
    "journals/pvldb": "Proceedings of the VLDB Endowment",
    "journals/pacmmod": "Proceedings of the ACM on Management of Data",
    "journals/pacmpl": "Proceedings of the ACM on Programming Languages",
    "journals/pomacs": "Proceedings of the ACM on Measurement and Analysis of Computing Systems",
    "journals/pacmhci": "Proceedings of the ACM on Human-Computer Interaction",
    "journals/pacmse": "Proceedings of the ACM on Software Engineering",
    "journals/pacmnet": "Proceedings of the ACM on Networking",
}
_FINDINGS = re.compile(r"^10\.18653/v1/(\d{4})\.findings-([a-z]+)\.", re.IGNORECASE)
_FINDINGS_OF = {
    "acl": "ACL", "emnlp": "EMNLP", "naacl": "NAACL", "eacl": "EACL", "aacl": "AACL",
    "ijcnlp": "IJCNLP",
}  # fmt: skip
_ARTICLE_NO = re.compile(r"^\s*(\d+)\s*:\s*1\s*[-\u2010-\u2015]+\s*\1\s*:\s*(\d+)\s*$")


def findings_venue(doi: str | None) -> str | None:
    """'Findings of the Association for Computational Linguistics: ACL 2025' for a
    Findings DOI (10.18653/v1/2025.findings-acl.554); None otherwise."""
    m = _FINDINGS.match(doi or "")
    if m is None:
        return None
    conf = _FINDINGS_OF.get(m.group(2).lower(), m.group(2).upper())
    return f"Findings of the Association for Computational Linguistics: {conf} {m.group(1)}"


def with_edition(name: str, abbr: str | None, year: int | None) -> str:
    """A conference's name with the edition a reader recognises: "USENIX Symposium on
    Operating Systems Design and Implementation (OSDI '24)"."""
    if not abbr or year is None or re.search(r"\b(?:19|20)\d\d\b|'\d\d", name):
        return name
    return f"{name} ({abbr} '{year % 100:02d})"


def _locator(paper: Paper, journal: bool) -> list[tuple[str, str]]:
    """volume, number and pages; for a journal paper numbered by article
    ("344:1-344:26") also the article number and its length."""
    out: list[tuple[str, str]] = []
    if journal:
        out += [
            ("volume", _escape(paper.volume or "")),
            ("number", _escape(paper.number or "")),
        ]
    if paper.pages:
        # DBLP's form "344:1--344:26" prints right in every style; the ACM styles
        # also read the article number and its length
        out.append(("pages", _pages(paper.pages)))
    m = _ARTICLE_NO.match(paper.pages or "")
    if journal and m:
        out += [("articleno", m.group(1)), ("numpages", m.group(2))]
    return out


def _arxiv_fields(arxiv_id: str) -> list[tuple[str, str]]:
    return [
        ("howpublished", f"arXiv preprint arXiv:{_escape(arxiv_id)}"),
        ("eprint", arxiv_id),
        ("archivePrefix", "arXiv"),
    ]


def _from_metadata(paper: Paper, cite_key: str) -> str:
    kind = paper.venue_kind
    if paper.source == "external" and (not paper.venue or paper.year is None):
        kind = None  # an external work without venue or year is cited as @misc
    if kind == "conference":
        entry, venue_field = "inproceedings", "booktitle"
    elif kind == "journal":
        entry, venue_field = "article", "journal"
    else:
        entry = "misc"
        venue_field = "howpublished" if paper.source == "external" else None
    findings = findings_venue(paper.doi)
    if findings:
        entry, venue_field, kind = "inproceedings", "booktitle", "conference"
    preprint = bool(paper.arxiv_id) and paper.venue_kind == "preprint"
    fields = _authors_field(paper)
    fields.append(("title", "{" + _escape(paper.title) + "}"))
    if paper.year is not None:
        fields.append(("year", str(paper.year)))
    if findings:
        fields.append(("booktitle", _escape(findings)))
    elif venue_field and paper.venue and not preprint:
        fields.append((venue_field, _escape(paper.venue)))
    fields += _locator(paper, kind == "journal")
    if paper.doi:
        fields.append(("doi", paper.doi))
    if preprint and paper.arxiv_id:
        fields += _arxiv_fields(paper.arxiv_id)
    return _render(entry, cite_key, fields)


def bibtex_from_index(
    paper: Paper, cite_key: str, venue_name: str | None, abbr: str | None = None
) -> str:
    """Offline entry for an index paper (its DBLP or arXiv record is authoritative).

    What the work IS decides the entry: a DBLP `journals/...` record is an article
    (also for a venue such as PVLDB or SIGMOD whose papers appear in a journal), a
    Findings DOI is Findings, a conference name carries its edition ("(OSDI '24)"),
    a journal article its volume, number and article number, and a preprint prints
    its arXiv number. Workshop rows are @inproceedings."""
    kind = paper.venue_kind
    prefix = "/".join((paper.dblp_key or "").split("/")[:2])
    if prefix.startswith("journals/"):
        kind = "journal"
    elif kind is None and paper.dblp_key:
        kind = {"conf": "conference", "journals": "journal"}.get(
            paper.dblp_key.split("/", 1)[0]
        )
    venue = (venue_name or paper.venue or "").strip()
    findings = findings_venue(paper.doi)
    if findings:
        kind, venue = "conference", findings
    elif prefix in JOURNAL_FIRST:
        venue = JOURNAL_FIRST[prefix]
    elif kind in ("conference", "workshop"):
        venue = with_edition(venue, abbr, paper.year)
    if kind in ("conference", "workshop"):
        entry, venue_field = "inproceedings", "booktitle"
    elif kind == "journal":
        entry, venue_field = "article", "journal"
    else:
        entry, venue_field = "misc", "howpublished"
    preprint = kind == "preprint" and bool(paper.arxiv_id)
    fields = _authors_field(paper)
    fields.append(("title", "{" + _escape(paper.title) + "}"))
    if paper.year is not None:
        fields.append(("year", str(paper.year)))
    if venue and not preprint:
        fields.append((venue_field, _escape(venue)))
    fields += _locator(paper, kind == "journal")
    if paper.doi:
        fields.append(("doi", paper.doi))
    if preprint and paper.arxiv_id:
        fields += _arxiv_fields(paper.arxiv_id)
    return _render(entry, cite_key, fields)


async def bibtex_for(paper: Paper, cite_key: str, dblp: Dblp) -> str:
    if paper.source == "index":
        info = ccf_lookup(paper)
        return bibtex_from_index(
            paper,
            cite_key,
            info.name if info else None,
            info.abbr if info else None,
        )
    if paper.dblp_key:
        try:
            raw = await dblp.bibtex(paper.dblp_key)
        except SourceError:
            return _from_metadata(paper, cite_key)
        return re.sub(
            r"^(\s*@\w+\{)[^,]*,", lambda m: f"{m.group(1)}{cite_key},", raw, count=1
        )
    return _from_metadata(paper, cite_key)


_TEX_SPECIALS = {
    "\\": "\\textbackslash{}",
    "{": "\\{",
    "}": "\\}",
    "%": "\\%",
    "#": "\\#",
    "&": "\\&",
    "_": "\\_",
    "$": "\\$",
    "^": "\\textasciicircum{}",
    "~": "\\textasciitilde{}",
}
TEXT_MAX = 200
_URL_BAD = re.compile(r"[\s\x00-\x1f\x7f\"'`{}\\<>]")


def tex_text(text: str, limit: int = TEXT_MAX) -> str:
    """`text` for a BibTeX field: whitespace (newlines) collapsed, cut to `limit`
    characters, every LaTeX special escaped."""
    flat = " ".join(text.split())[:limit]
    return "".join(_TEX_SPECIALS.get(ch, ch) for ch in flat)


def valid_page_url(url: object) -> bool:
    """An http(s) url with a host and none of whitespace, control characters, quotes,
    braces, backslash or angle brackets. Used for every remote url."""
    if not isinstance(url, str) or _URL_BAD.search(url):
        return False
    parts = urlsplit(url)
    return parts.scheme in ("http", "https") and bool(parts.hostname)


_REF_MARK = re.compile(
    r"https?://|\bURL\b:?|\b(?:Ac-?\s?cessed|Online|Retrieved|Available at)\b",
    re.IGNORECASE,
)
_URL_DEBRIS = re.compile(
    r"(?:\.?(?:Ac-?cessed|Online|Retrieved)\b.*|[.,;:)\]])$", re.IGNORECASE
)
_TRACKING = re.compile(r"^(?:utm_\w+|ref|fbclid|gclid|local-app)$", re.IGNORECASE)
# words of a name that say nothing about which site is its own
_GENERIC = frozenset(
    [
        "the",
        "model",
        "models",
        "data",
        "dataset",
        "datasets",
        "system",
        "systems",
        "library",
        "documentation",
        "docs",
        "format",
        "file",
        "files",
        "page",
        "language",
        "metadata",
        "base",
        "storage",
        "service",
        "cloud",
        "hub",
        "open",
        "source",
        "code",
        "tool",
        "tools",
        "framework",
        "project",
        "official",
        "solver",
        "solvers",
    ]
)
PAGE_TITLE_MAX = 120


def page_title(raw: str, thing: str = "") -> str:
    """A printable title for a web page from what an earlier paper's reference list
    says about it. Such a string is often a whole reference ("Postgresql.
    https://www.postgresql.org/. Ac- cessed: 2025-02-03."): the part before the
    address, without a trailing year and with line-break hyphens joined; the thing's
    own name when nothing usable is left."""
    text = " ".join(raw.split())
    m = _REF_MARK.search(text)
    if m is None:
        return text or thing
    head = re.sub(r"(?<=[a-z])- (?=[a-z])", "", text[: m.start()])
    head = re.sub(r"[\s,.;:(\[]*(?:\b(?:19|20)\d{2}\b[\s,.;:]*)?$", "", head)
    if not head or len(head) > PAGE_TITLE_MAX:
        return thing or head[:PAGE_TITLE_MAX] or text
    if thing and head.lower() == thing.lower():
        return thing  # the author's own spelling of the name
    return head


def clean_page_url(url: str) -> str:
    """`url` without what a reference string left stuck to it (".Ac-cessed", a
    closing bracket, a final full stop) and without tracking parameters."""
    url = url.strip()
    while True:
        cut = _URL_DEBRIS.sub("", url)
        if cut == url:
            break
        if url.endswith(")") and url.count("(") >= url.count(")"):
            break  # ".../Brotli_(software)": the bracket is part of the address
        url = cut
    parts = urlsplit(url)
    if parts.query:
        keep = [
            kv
            for kv in parts.query.split("&")
            if kv and not _TRACKING.match(kv.split("=", 1)[0])
        ]
        url = parts._replace(query="&".join(keep)).geturl()
    return url


def url_names(thing: str, url: str) -> bool:
    """Does the address itself name the thing? ("git-lfs.com" for Git LFS,
    ".../AmazonS3/..." for S3.) A page taken from other papers' reference lists is
    written without the author looking only when it does: the address found for
    "Zstandard" was once a PDF about something else."""
    parts = urlsplit(url)
    path = f"{parts.netloc} {parts.path}".lower()
    tokens = re.findall(r"[a-z0-9]+", path)
    compact = "".join(tokens)
    whole = re.sub(r"[^a-z0-9]", "", thing.lower())
    if not whole:
        return False
    if len(whole) < 4:  # "S3", "R2": a part of the address, not letters inside a word
        return any(
            t == whole or t.startswith(whole) or t.endswith(whole) for t in tokens
        )
    if whole in compact:
        return True
    words = set()
    for w in re.findall(r"[a-z0-9]+", thing.lower()):
        # also without a version or size at its end: "xxHash128" lives at ".../xxHash"
        words |= {w, w.rstrip("0123456789")}
    return any(len(w) >= 4 and w not in _GENERIC and w in compact for w in words)


def page_bibtex(title: str, url: str, key: str) -> str:
    """BibTeX of a web page (a tool's site, a repository, a manual). Built from what
    is known only: a title and a url. It never claims an author, a year or an access
    date: CiteScout does not open the page, so the date is the author's to add (the
    `cite` report says which entries). The title is fully LaTeX-escaped and braced
    twice, so a style keeps its capitals; `key` lets BibTeX sort an entry that has
    no author; the url goes in `\\url{}` as given (callers validate it)."""
    text = tex_text(title)
    return (
        f"@misc{{{key},\n"
        f"  title = {{{{{text}}}}},\n"
        f"  key = {{{text}}},\n"
        f"  howpublished = {{\\url{{{url}}}}}\n"
        "}"
    )
