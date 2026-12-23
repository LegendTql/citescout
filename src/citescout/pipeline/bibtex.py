"""Cite keys and BibTeX, built only from verified metadata (never LLM output).

The metadata is the work's own record: its DBLP or arXiv row in the index, or the
record the existence gate verified (OpenAlex, Crossref, arXiv). Where that record is
known to be incomplete, the work's own Crossref record (looked up by its DOI) fills
it in: an RFC's second author (Crossref lists an RFC's "Ed." as its editor, and
OpenAlex leaves editors out), a journal's volume and pages, and the published
version of an arXiv preprint whose record carries the publisher's DOI. Nothing is
ever taken from a model's output.
"""

from __future__ import annotations

import logging
import math
import re
import string
import unicodedata
from urllib.parse import urlsplit

from unidecode import unidecode

from citescout.bib_names import GROUP_AUTHOR, clean_authors
from citescout.ccf import ccf_lookup
from citescout.http import HttpClient
from citescout.index.authors import surname_key
from citescout.index.match import is_preprint
from citescout.models import Paper
from citescout.names import compact
from citescout.sources.base import SourceError
from citescout.sources.crossref import Crossref
from citescout.sources.dblp import Dblp
from citescout.text import normalize_title, title_similarity

log = logging.getLogger(__name__)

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

# Non-ASCII characters that pdflatex prints as they are with its defaults (utf8 input,
# OT1 font encoding), measured with pdfTeX 1.40.29 (TeX Live 2026): Latin-1 and Latin
# Extended-A letters and signs, except the ones listed here, and these punctuation marks
# and arrows. Any other character stops the build ("Unicode character ... not set up
# for use with LaTeX"), so it is written as LaTeX or, failing that, transliterated.
_PDFLATEX_UNSET = frozenset("«»ÐÞðþĄąĐđĘęĦħĮįĸĿŀŉŊŋŦŧŲųſ")
_PDFLATEX_MARKS = frozenset("‐‑‒–—―‖‘’“”†‡•…‰‱※‽⁄⁎⁒←↑→↓")
_GREEK_UPPER = frozenset(
    [
        "Gamma",
        "Delta",
        "Theta",
        "Lambda",
        "Xi",
        "Pi",
        "Sigma",
        "Upsilon",
        "Phi",
        "Psi",
        "Omega",
    ]
)
_GREEK_VARIANTS = {
    "FINAL SIGMA": "varsigma",
    "LUNATE EPSILON SYMBOL": "epsilon",
    "THETA SYMBOL": "vartheta",
    "PHI SYMBOL": "phi",
    "PI SYMBOL": "varpi",
    "RHO SYMBOL": "varrho",
    "KAPPA SYMBOL": "varkappa",
}
_MATH_SIGNS = {
    "∆": "\\Delta",
    "∇": "\\nabla",
    "≤": "\\leq",
    "≥": "\\geq",
    "≠": "\\neq",
    "≈": "\\approx",
    "≡": "\\equiv",
    "∼": "\\sim",
    "≪": "\\ll",
    "≫": "\\gg",
    "∝": "\\propto",
    "∞": "\\infty",
    "∈": "\\in",
    "∉": "\\notin",
    "∑": "\\sum",
    "∏": "\\prod",
    "√": "\\surd",
    "∂": "\\partial",
    "∀": "\\forall",
    "∃": "\\exists",
    "∧": "\\wedge",
    "∨": "\\vee",
    "⊕": "\\oplus",
    "⊗": "\\otimes",
    "⋅": "\\cdot",
    "∘": "\\circ",
    "⊂": "\\subset",
    "⊆": "\\subseteq",
    "∪": "\\cup",
    "∩": "\\cap",
    "∅": "\\emptyset",
    "⟨": "\\langle",
    "⟩": "\\rangle",
    "ℓ": "\\ell",
    "↔": "\\leftrightarrow",
    "⇒": "\\Rightarrow",
    "⇔": "\\Leftrightarrow",
    "−": "-",
    "∗": "*",
    "′": "\\prime",
}
# quotes the default font lacks ("<" and ">" print as inverted marks there)
_QUOTES = {"«": "``", "»": "''", "‹": "`", "›": "'", "„": "``", "‚": "`"}


def _math(cmd: str) -> str:
    return "{\\ensuremath{" + cmd + "}}"


def _tex_char(ch: str) -> str:
    """One non-ASCII character as pdflatex can print it: as it is when pdflatex knows
    it, a Greek letter or math sign as math, a super- or subscript digit raised or
    lowered, anything else transliterated (a character with no transliteration is
    left out)."""
    o = ord(ch)
    if (0xA0 <= o < 0x180 and ch not in _PDFLATEX_UNSET) or ch in _PDFLATEX_MARKS:
        return ch
    if ch in _QUOTES:
        return _QUOTES[ch]
    if ch in _MATH_SIGNS:
        sign = _MATH_SIGNS[ch]
        return _math(sign) if sign.startswith("\\") else sign
    name = unicodedata.name(unicodedata.normalize("NFD", ch)[0], "")
    if name.startswith("GREEK "):
        for variant, cmd in _GREEK_VARIANTS.items():
            if name.endswith(variant):
                return _math("\\" + cmd)
        letter = name.split()[-1].capitalize()
        if "SMALL LETTER" in name and letter not in ("Omicron",):
            return _math("\\" + letter.lower())
        if "CAPITAL LETTER" in name and letter in _GREEK_UPPER:
            return _math("\\" + letter)
    for side, mark in (("SUPERSCRIPT ", "^"), ("SUBSCRIPT ", "_")):
        if name.startswith(side) and unicodedata.digit(ch, None) is not None:
            return _math(f"{mark}{{{unicodedata.digit(ch)}}}")
    if unicodedata.category(ch)[0] in "CZ":  # format marks, other spaces
        return " " if unicodedata.category(ch) == "Zs" else ""
    return _escape_ascii(unidecode(ch))


def _escape_ascii(text: str) -> str:
    return _SPECIALS.sub(r"\\\1", text)


def tex_unicode(text: str) -> str:
    """`text` with every character pdflatex cannot print written as LaTeX (an
    already LaTeX-escaped `text` stays escaped: only non-ASCII characters change)."""
    if text.isascii():
        return text
    out = "".join(ch if ch.isascii() else _tex_char(ch) for ch in text)
    return re.sub(r"(?<=\S)  +(?=\S)", " ", out)  # "Zhong " + "Wen " + " title"


# inline math as titles carry it from DBLP and arXiv ("Self-attention Does Not Need
# $O(n^2)$ Memory", "$k$-means"); a price is not math ("$5 to $10")
_INLINE_MATH = re.compile(r"\$(?=\S)([^$\n]{1,60}?)(?<=\S)\$")
_MONEY = re.compile(r"[\d.,\s\-–]+[kKmMbB]?")


def _escape_plain(text: str) -> str:
    return tex_unicode(_SPECIALS.sub(r"\\\1", text).replace("^", "\\textasciicircum{}"))


def _escape(text: str) -> str:
    """`text` for a BibTeX field: LaTeX's specials escaped and characters pdflatex
    cannot print written as LaTeX; inline math the record carries stays math (its
    "^" outside math would stop the build)."""
    out, last = [], 0
    for m in _INLINE_MATH.finditer(text):
        if _MONEY.fullmatch(m.group(1)):
            continue
        out += [_escape_plain(text[last : m.start()]), f"${tex_unicode(m.group(1))}$"]
        last = m.end()
    out.append(_escape_plain(text[last:]))
    return "".join(out)


def make_cite_key(paper: Paper, taken: set[str]) -> str:
    last = ""
    authors = clean_authors(paper.authors)
    if authors:
        tokens = authors[0].split()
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


def _author(name: str) -> str:
    """One author for BibTeX: a team or company is braced, so BibTeX does not split
    it into a first and a last name ("{Gemma Team}")."""
    name = _escape(name.strip())
    return f"{{{name}}}" if GROUP_AUTHOR.search(name) else name


def _authors_field(paper: Paper) -> list[tuple[str, str]]:
    """Every author of the record, in its order (never "et al."); entries that are
    no one (a ":" or the label of a "Qwen: An Yang, ..." list) are left out."""
    names = [_author(a) for a in clean_authors(paper.authors)]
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


_RFC_DOI = re.compile(r"^10\.17487/rfc0*(\d+)$", re.IGNORECASE)
_ARXIV_DOI = "10.48550/arxiv."


def rfc_number(doi: str | None) -> str | None:
    """'8478' for an RFC's DOI (10.17487/rfc8478); None for any other DOI."""
    m = _RFC_DOI.match((doi or "").strip())
    return m.group(1) if m else None


def _rfc_entry(paper: Paper, cite_key: str, number: str) -> str:
    """An RFC as the RFC Editor's own BibTeX writes it: @misc in the series "Request
    for Comments" with its number, publisher and address (all known from the DOI)."""
    fields = _authors_field(paper)
    fields.append(("title", "{" + _escape(paper.title) + "}"))
    if paper.year is not None:
        fields.append(("year", str(paper.year)))
    fields += [
        ("series", "Request for Comments"),
        ("number", number),
        ("howpublished", f"RFC {number}"),
        ("publisher", "RFC Editor"),
        ("doi", paper.doi or ""),
        ("url", f"https://www.rfc-editor.org/info/rfc{number}"),
    ]
    return _render("misc", cite_key, fields)


def _from_metadata(paper: Paper, cite_key: str) -> str:
    number = rfc_number(paper.doi)
    if number:
        return _rfc_entry(paper, cite_key, number)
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


# DBLP files the proceedings of some conferences under a journal's key: AISTATS,
# COLT, UAI... of 2007-2016 under journals/jmlr, as papers of "JMLR Workshop and
# Conference Proceedings". Such a record is a proceedings paper (DBLP's own BibTeX
# says @inproceedings) and has no volume in the index, where every article has one.
PROCEEDINGS_UNDER_JOURNAL = {
    "journals/jmlr": "JMLR Workshop and Conference Proceedings",
}


def bibtex_from_index(
    paper: Paper, cite_key: str, venue_name: str | None, abbr: str | None = None
) -> str:
    """Offline entry for an index paper (its DBLP or arXiv record is authoritative).

    What the work IS decides the entry: a DBLP `journals/...` record is an article
    (also for a venue such as PVLDB or SIGMOD whose papers appear in a journal),
    except a proceedings paper DBLP files under a journal key (JMLR W&CP: AISTATS
    2010 is not a JMLR article), a Findings DOI is Findings, a conference name
    carries its edition ("(OSDI '24)"), a journal article its volume, number and
    article number, and a preprint prints its arXiv number. Workshop rows are
    @inproceedings."""
    kind = paper.venue_kind
    prefix = "/".join((paper.dblp_key or "").split("/")[:2])
    series = (
        PROCEEDINGS_UNDER_JOURNAL.get(prefix)
        if not (paper.volume or "").strip()
        else None
    )
    if series:
        kind = "conference"
    elif prefix.startswith("journals/"):
        kind = "journal"
    elif kind is None and paper.dblp_key:
        kind = {"conf": "conference", "journals": "journal"}.get(
            paper.dblp_key.split("/", 1)[0]
        )
    venue = (venue_name or paper.venue or "").strip()
    findings = findings_venue(paper.doi)
    if findings:
        kind, venue = "conference", findings
    elif series:
        venue = series  # the series, not the journal; the edition is not known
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


# --- versions of one work ---------------------------------------------------------

VERSION_YEARS = 4  # a journal version may follow its conference paper by this much
VERSION_SHARE = 0.5  # words of the shorter title / words of the longer, at least
VERSION_MIN_WORDS = 4  # a title contained in a longer one: at least this many words
_TITLE_TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)*")
_TITLE_STOP = frozenset(
    ["a", "an", "the", "of", "on", "in", "for", "and", "to", "with", "via", "from",
     "by", "at", "is", "are", "using", "towards", "toward", "its", "their", "our"]
)  # fmt: skip


def _title_words(title: str) -> set[str]:
    """Content words of a title, case and punctuation aside, a plural "s" dropped
    ("Networks" = "Network", "Heuristics" = "Heuristic")."""
    out = set()
    for w in _TITLE_TOKEN.findall(unidecode(title).lower()):
        if w in _TITLE_STOP:
            continue
        if len(w) > 3 and w.isalpha() and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(w)
    return out


def _person_surnames(paper: Paper) -> list[str]:
    names = [n for n in clean_authors(paper.authors) if not GROUP_AUTHOR.search(n)]
    return [k for k in map(surname_key, names) if k]


def _authors_agree(a: Paper, b: Paper) -> bool | None:
    """The same first author, or at least half of the shorter list in common (by
    surname, so "Han" and "Song Han" agree); None when a side lists no one."""
    sa, sb = _person_surnames(a), _person_surnames(b)
    if not sa or not sb:
        return None
    if sa[0] == sb[0]:
        return True
    shorter = min(len(set(sa)), len(set(sb)))
    return len(set(sa) & set(sb)) >= max(1, math.ceil(shorter / 2))


def versions_of_one_work(a: Paper, b: Paper) -> bool:
    """Are `a` and `b` two versions of one work: a preprint and its published
    version, or a conference paper and its journal version?

    - one DOI or one arXiv id on both: yes;
    - years known and more than VERSION_YEARS apart: no;
    - author lists known on both sides that do not agree (`_authors_agree`): no;
    - the titles must carry the same numbers and versions ("Qwen2" is not
      "Qwen2.5", "Llama 2" is not "LLaMA"), and then either the same words (case,
      punctuation and a plural "s" aside: "Neural Network" and "Neural Networks"),
      or, with agreeing authors, every word of a title of at least
      VERSION_MIN_WORDS words within a longer one that is at most twice as long (a
      journal version's longer title).
    Without authors on one side, only the same words within one year count (as
    `pipeline.local.same_work`)."""
    if a.doi and b.doi and a.doi.lower() == b.doi.lower():
        return True
    if a.arxiv_id and b.arxiv_id and a.arxiv_id.lower() == b.arxiv_id.lower():
        return True
    if (
        a.year is not None
        and b.year is not None
        and abs(a.year - b.year) > VERSION_YEARS
    ):
        return False
    agree = _authors_agree(a, b)
    if agree is False:
        return False
    wa, wb = _title_words(a.title), _title_words(b.title)
    if not wa or not wb:
        return False
    if {w for w in wa if any(c.isdigit() for c in w)} != {
        w for w in wb if any(c.isdigit() for c in w)
    }:
        return False
    if agree is None:
        return (
            wa == wb
            and a.year is not None
            and b.year is not None
            and abs(a.year - b.year) <= 1
        )
    if wa == wb:
        return True
    short, long = sorted((wa, wb), key=len)
    return (
        len(short) >= VERSION_MIN_WORDS
        and short <= long
        and len(short) >= VERSION_SHARE * len(long)
    )


# --- completing a record from its Crossref record ----------------------------------


def _publisher_doi(paper: Paper) -> str | None:
    """The paper's DOI when it is a publisher's (not arXiv's)."""
    doi = (paper.doi or "").strip()
    return doi if doi and not doi.lower().startswith(_ARXIV_DOI) else None


def _titles_agree(a: str, b: str) -> bool:
    if not a.strip() or not b.strip():
        return False
    main = (a.split(": ", 1)[0], b.split(": ", 1)[0])
    return (
        title_similarity(a, b) >= 90
        or normalize_title(main[0]) == normalize_title(b)
        or normalize_title(a) == normalize_title(main[1])
    )


def complete_from_crossref(paper: Paper, record: Paper | None) -> Paper:
    """`paper` with what the Crossref record of its own DOI adds (`record`, the same
    title): the authors when the record names more people and every one of
    `paper`'s (an RFC's "Ed.", whom OpenAlex leaves out); the volume, number and
    pages, the venue and the year when `paper` has none. Nothing is invented: each
    value is the record's."""
    if record is None or not _titles_agree(paper.title, record.title):
        return paper
    upd: dict = {}
    mine, theirs = clean_authors(paper.authors), clean_authors(record.authors)
    if len(theirs) > len(mine):
        have = [surname_key(n) for n in theirs]
        if all(surname_key(n) in have for n in mine):
            upd["authors"] = theirs
    for name in ("volume", "number", "pages", "venue", "year"):
        if getattr(paper, name) in (None, "") and getattr(record, name) not in (
            None,
            "",
        ):
            upd[name] = getattr(record, name)
    if "venue" in upd and paper.venue_kind in (None, "other") and record.venue_kind:
        upd["venue_kind"] = record.venue_kind
    return paper.model_copy(update=upd) if upd else paper


def published_version(preprint: Paper, record: Paper | None) -> Paper | None:
    """The published version of an arXiv preprint, from the Crossref record of the
    publisher's DOI its arXiv record carries (`record`): a conference or journal
    paper with the same title and first author. None otherwise."""
    if record is None or record.venue_kind not in ("conference", "journal"):
        return None
    if not record.venue or not _titles_agree(preprint.title, record.title):
        return None
    if _authors_agree(preprint, record) is False:
        return None
    return record.model_copy(
        update={
            "source": "web",
            "arxiv_id": preprint.arxiv_id,
            "authors": clean_authors(record.authors) or clean_authors(preprint.authors),
        }
    )


def _crossref_of(dblp: object) -> Crossref | None:
    """A Crossref client on the run's shared HTTP client (the one `dblp` uses)."""
    http = getattr(dblp, "http", None)
    return Crossref(http) if isinstance(http, HttpClient) else None


async def _crossref_record(crossref: Crossref, doi: str) -> Paper | None:
    try:
        return await crossref.by_doi(doi)
    except Exception as e:  # noqa: BLE001 - the record as verified is still written
        log.info("crossref lookup of %s failed: %r", doi, e)
        return None


async def bibtex_for(
    paper: Paper, cite_key: str, dblp: Dblp, crossref: Crossref | None = None
) -> str:
    """The entry of a verified paper.

    An index paper is written offline from its row, except an arXiv preprint whose
    record carries a publisher's DOI: the Crossref record of that DOI is its
    published version, and that is written (Model Cards, FAT* '19). A paper with a
    DBLP key takes DBLP's BibTeX. Any other paper with a publisher's DOI is first
    completed from its Crossref record (`complete_from_crossref`). `crossref`
    defaults to a client on `dblp`'s HTTP client; without one, no lookup is made."""
    if crossref is None:
        crossref = _crossref_of(dblp)
    if paper.source == "index":
        doi = _publisher_doi(paper)
        if crossref is not None and doi and is_preprint(paper):
            published = published_version(paper, await _crossref_record(crossref, doi))
            if published is not None:
                return _from_metadata(published, cite_key)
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
    doi = _publisher_doi(paper)
    if crossref is not None and doi:
        paper = complete_from_crossref(paper, await _crossref_record(crossref, doi))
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
    return tex_unicode("".join(_TEX_SPECIALS.get(ch, ch) for ch in flat))


def valid_page_url(url: object) -> bool:
    """An http(s) url with a host and none of whitespace, control characters, quotes,
    braces, backslash or angle brackets. Used for every remote url."""
    if not isinstance(url, str) or _URL_BAD.search(url):
        return False
    parts = urlsplit(url)
    return parts.scheme in ("http", "https") and bool(parts.hostname)


# where the address begins in a reference string; PDF extraction spaces it out
# ("https: //www.netapp.com", "http : / / aws . amazon . com")
_REF_MARK = re.compile(
    r"https?\s*:\s*/\s*/|(?-i:\bwww\.\s?[a-z0-9])|\bURL\b:?"
    r"|\b(?:Ac-?\s?cessed|Online|Retrieved|Available at)\b",
    re.IGNORECASE,
)
_URL_DEBRIS = re.compile(
    r"(?:\.?(?:Ac-?cessed|Online|Retrieved)\b.*|[.,;:)\]])$", re.IGNORECASE
)
# parameters that only say who sent the visitor (or which inference provider a
# model page should show): never part of the page
_TRACKING = re.compile(
    r"^(?:utm_\w+|ref|ref_src|ref_url|fbclid|gclid|gbraid|wbraid|dclid|msclkid"
    r"|mc_cid|mc_eid|igshid|yclid|_ga|_gl|_hsenc|_hsmi|trk|spm|local-app"
    r"|inference_provider)$",
    re.IGNORECASE,
)
# sites whose pages are named by their path alone: a query there only changes the
# view ("huggingface.co/models?sort=downloads"); on the repository hosts a fragment
# only scrolls (elsewhere it may be a route: "x.github.io/#/guide")
_PATH_SITES = frozenset(
    ["github.com", "gitlab.com", "huggingface.co", "pypi.org", "crates.io"]
)
_PATH_SITE_SUFFIXES = (".github.io", ".readthedocs.io")
# encyclopedias and dictionaries: they describe a thing, they are not its origin,
# so they are never offered as the page to cite
_NOT_ORIGINS = ("wikipedia.org", "wikiwand.com", "wiktionary.org", "wikimedia.org")
_MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?"
    r"|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
)
_TRAILING_DATE = re.compile(
    rf"[\s,.;:(\[]*(?:\b{_MONTH}\.?\s*)?(?:\b\d{{1,2}},?\s*)?\b(?:19|20)\d{{2}}\b"
    r"[\s,.;:)\]]*$",
    re.IGNORECASE,
)
# "Author. Title": a full stop after a word (not after an initial or "vs.")
_SEGMENT_END = re.compile(
    r"(?<=[^\W\d_]{2})(?<!\bvs)(?<!\bcf)(?<!\bno)(?<!\bvol)(?<!\bpp)\.\s+(?=\S)",
    re.IGNORECASE,
)
_AUTHOR_WORDS = re.compile(
    r"\b(?:and|et al|contributors|developers|authors|team|community)\b|&",
    re.IGNORECASE,
)
_ORG_END = re.compile(
    r"\b(?:Inc|LLC|Ltd|Corp|Corporation|Foundation|GmbH|Co|Project)\.?$"
)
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


def _author_like(segment: str) -> bool:
    """Does the first sentence of a reference read as its author ("NetApp", "Yann
    Collet and contributors", "Gurobi Optimization, LLC") rather than as a title?"""
    if _AUTHOR_WORDS.search(segment) or _ORG_END.search(segment):
        return True
    words = segment.split()
    return len(words) <= 3 and all(
        w[:1].isupper() and not any(c.isdigit() for c in w) for w in words
    )


def _mentions(text: str, thing: str) -> bool:
    """`text` names `thing` (all of it, or one of its distinctive words)."""
    hay, whole = compact(text), compact(thing)
    if whole and whole in hay:
        return True
    words = re.findall(r"[a-z0-9]+", unidecode(thing).lower())
    return any(len(w) >= 4 and w not in _GENERIC and w in hay for w in words)


def page_title(raw: str, thing: str = "") -> str:
    """A printable title for a web page from what an earlier paper's reference list
    says about it. Such a string is often a whole reference ("NetApp. Ontap data
    management software. https: //www.netapp.com/..., 2024."): the part before the
    address (also when PDF extraction spaced the address out), with line-break
    hyphens joined and without a trailing date. When that part reads "Author.
    Title", the author ("NetApp", "Yann Collet and contributors") is left out, unless
    only it names the thing ("PostgreSQL. Transaction isolation" becomes
    "PostgreSQL: Transaction isolation"). The thing's own name when nothing usable is
    left."""
    text = " ".join(raw.split())
    m = _REF_MARK.search(text)
    if m is None:
        return text or thing
    head = re.sub(r"(?<=[a-z])- (?=[a-z])", "", text[: m.start()])
    head = _TRAILING_DATE.sub("", head)
    head = re.sub(r"[\s,.;:(\[]+$", "", head)
    parts = [p.strip() for p in _SEGMENT_END.split(head) if p.strip()]
    if len(parts) >= 2 and _author_like(parts[0]):
        who, rest = parts[0].rstrip(",.;: "), parts[1].rstrip(",.;: ")
        if thing and _mentions(who, thing) and not _mentions(rest, thing):
            head = f"{who}: {rest}"
        else:
            head = rest
    elif len(parts) >= 2:
        head = parts[0].rstrip(",.;: ")  # "Title. Publisher": the title
    if not head or len(head) > PAGE_TITLE_MAX:
        return thing or head[:PAGE_TITLE_MAX] or text
    if thing and head.lower() == thing.lower():
        return thing  # the author's own spelling of the name
    return head


def not_an_origin(url: str) -> bool:
    """An encyclopedia or dictionary page (Wikipedia): it describes a technique or a
    tool, it did not introduce it, so it is never the page to cite."""
    host = (urlsplit(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in _NOT_ORIGINS)


def clean_page_url(url: str) -> str:
    """`url` without what a reference string left stuck to it (".Ac-cessed", a
    closing bracket, a final full stop), without tracking parameters, and on a site
    whose pages are named by their path (GitHub, Hugging Face) without any query or
    fragment."""
    url = url.strip()
    while True:
        cut = _URL_DEBRIS.sub("", url)
        if cut == url:
            break
        if url.endswith(")") and url.count("(") >= url.count(")"):
            break  # ".../Brotli_(software)": the bracket is part of the address
        url = cut
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    if host in _PATH_SITES:
        return parts._replace(query="", fragment="").geturl()
    if host.endswith(_PATH_SITE_SUFFIXES):
        return parts._replace(query="").geturl()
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
