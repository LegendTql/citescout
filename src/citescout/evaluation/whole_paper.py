"""The whole-paper test: a real paper with every citation removed (and, cold start,
its bibliography emptied), cited again by CiteScout, scored against the citations the
authors made.

Layout: the authors' source stays untouched; the test folder is one copy of it,

    <test>/                 the paper without citations (every `\\cite` removed, every
                            .bib emptied, no .bbl); CiteScout runs directly on it
    <test>/ground_truth.json   every sentence that had citations: its file, line and
                            text, the works the authors cite there and where each
                            of their brackets stands

- `prepare`: write the test folder from the source.
- `place_check`: place the authors' own keys in the test copy and check them (free).
- `score_written`: judge what `citescout cite` wrote against the ground truth.
- `run_condition` / `score`: engine comparisons without writing (conditions A-D).
"""

from __future__ import annotations

import difflib
import json
import re
import sqlite3
import time
import unicodedata
from dataclasses import dataclass
from dataclasses import field as _field
from pathlib import Path

from pydantic import BaseModel

from citescout.evaluation.latex import (
    WORD,
    _strip_comments,
    all_sentences,
    find_main_tex,
    flatten_map,
    parse_bbl,
    parse_bib,
)

TEXT_SUFFIXES = (".tex", ".bib", ".bbl", ".sty", ".cls")
GROUND_TRUTH = "ground_truth.json"
# a citation command with its leading space/tie; never eats a newline, so the draft
# keeps the source's line numbers
CITE_RE = re.compile(
    r"[ \t]*~?\\(?:no)?(?:cite|citep|citet|citealp|citealt|citeauthor|citeyear"
    r"|citeyearpar|autocite|parencite|textcite)\*?(?:\[[^\]\n]*\]){0,2}\{[^}\n]*\}",
    re.IGNORECASE,
)
CONDITIONS = {
    "A": {"paper_memory": False, "session": False},
    "B": {"paper_memory": True, "session": False},
    "C": {"paper_memory": True, "session": True},
    # C, plus one-click citing: the engine's own choice is
    # recorded as inserted while the scan runs, so the bibliography grows like a real
    # draft's (our suggestions only, never the answer key)
    "D": {"paper_memory": True, "session": True, "auto_cite": True},
}


class SiteRef(BaseModel):
    """One work the authors cite at a site, spelled out for a reader of the file."""

    key: str
    title: str = ""
    in_index: bool = False
    url: str = ""


class GoldBracket(BaseModel):
    """One citation command of the authors in a sentence: where it stands (`at`: the
    words of the cleaned sentence before it; `before`: the last of those words, for a
    reader) and the keys it holds."""

    at: int
    before: str = ""
    keys: list[str]


class GoldSite(BaseModel):
    file: str
    line: int
    section: str
    sentence: str
    keys: list[str]
    references: list[SiteRef] = []  # the works behind `keys` (for reading)
    # "caption", "table", ... when the sentence is not running prose (CiteScout does
    # not cite there); "" otherwise
    part: str = ""
    top: str = ""  # the enclosing top-level section, lowercased
    # the authors' brackets in order (empty in a ground truth written before
    # 2026-12-22: then any place in the sentence counts as theirs)
    brackets: list[GoldBracket] = []


class GoldWork(BaseModel):
    key: str
    title: str = ""
    node: str | None = None  # the local index paper / external work, when resolved
    url: str = ""  # a web page the entry points to (tools, docs, blog posts)
    # what else identifies the work, to recognise another version or a record
    # without an index id: from the .bib entry, else from the index
    doi: str = ""
    arxiv: str = ""
    authors: list[str] = []  # surnames, lowercased, in order
    year: int | None = None


_URL = re.compile(r"https?://[^\s{}]+")


def entry_url(entry: dict | None, raw: str = "") -> str:
    """The first web address of a .bib entry: its url field, else a \\url{...} in
    howpublished / note, else any address in the raw entry text."""
    for field in ("url", "howpublished", "note"):
        m = _URL.search((entry or {}).get(field) or "")
        if m:
            return m.group(0).rstrip(".,)")
    m = _URL.search(raw)
    return m.group(0).rstrip(".,)") if m else ""


def _raw_entries(files: dict[str, str]) -> dict[str, str]:
    out = {}
    for name, text in files.items():
        if name.endswith(".bib"):
            for m in re.finditer(
                r"@\w+\s*\{\s*([^,\s]+)\s*,(.*?)(?=\n\s*@|\Z)", text, re.DOTALL
            ):
                out[m.group(1)] = m.group(2)
    return out


# path segments that name a language, not a page ("/docs/safetensors/en/index")
_LANG_SEGMENTS = frozenset(
    {"en", "en-us", "en-gb", "en_us", "zh", "zh-cn", "zh-hans", "ja", "ko", "de",
     "fr", "es", "it", "pt", "pt-br", "ru"}
)  # fmt: skip
_INDEX_PAGE = re.compile(r"^(?:index|default)(?:\.\w+)?$")


def page_key(url: str) -> tuple[str, tuple[str, ...]]:
    """A web address reduced to what names the page: the host without `www.` and the
    path segments, without a language segment ("en"), a closing index page, the
    scheme, the query, the fragment, or what a reference string glued on
    ("postgresql.org/.Accessed"); lowercase."""
    m = re.match(
        r"\s*(?:https?://)?(?:www\.)?([^/?#\s]+)([^?#\s]*)", url.strip().lower()
    )
    if not m:
        return "", ()
    segs = [s for s in m.group(2).split("/") if s and s not in _LANG_SEGMENTS]
    if segs and segs[-1].startswith("."):
        segs.pop()
    if segs and _INDEX_PAGE.match(segs[-1]):
        segs.pop()
    return m.group(1).rstrip("."), tuple(segs)


def _moved(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    """`a` is `b` with folders left out, the same page name last
    (netapp.com/ontap-data-management-software for
    netapp.com/data-management/ontap-data-management-software)."""
    if not a or not b or a[-1] != b[-1] or len(a) >= len(b):
        return False
    it = iter(b)
    return all(x in it for x in a)


def same_page(gold: str, page: str) -> bool:
    """`page` names the authors' page `gold`: the same host and the same path, or a
    page under it (github.com/git-lfs/git-lfs/wiki for github.com/git-lfs/git-lfs),
    or a project page above a deep link of theirs (github.com/facebook/zstd for
    .../zstd/blob/dev/README.md; never a site's root or a one-segment section:
    huggingface.co/docs is not huggingface.co/docs/safetensors), or the same page
    name with a folder more or less (`_moved`). The host alone is never enough:
    aws.amazon.com/publicdatasets is not aws.amazon.com/s3."""
    gh, gp = page_key(gold)
    ph, pp = page_key(page)
    if not gh or gh != ph:
        return False
    if pp == gp:
        return True
    if not gp or not pp:  # a site's root matches only its root
        return False
    if pp[: len(gp)] == gp or _moved(pp, gp) or _moved(gp, pp):
        return True
    return len(pp) >= 2 and gp[: len(pp)] == pp


# -- what identifies a work besides its index id ----------------------------------

_TITLE_STOP = frozenset(
    {"a", "an", "the", "of", "for", "and", "in", "on", "with", "to", "via", "using",
     "by", "from", "at", "is", "are", "its", "into", "toward", "towards"}
)  # fmt: skip
_ARXIV_ID = re.compile(
    r"(?:arxiv\.org/(?:abs|pdf)/|arxiv[:\s.]\s*)(\d{4}\.\d{4,5})", re.IGNORECASE
)
_PLAIN_ARXIV = re.compile(r"^(\d{4}\.\d{4,5})(?:v\d+)?$")


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def title_words(title: str) -> tuple[str, ...]:
    """The words of a title, lowercased, without LaTeX markup, a plural `s` dropped
    ("Heuristics" and "Heuristic" are the same title)."""
    t = re.sub(r"\\[A-Za-z]+|[{}$]", " ", _ascii(title)).lower()
    return tuple(
        w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
        for w in re.findall(r"[a-z0-9]+", t)
    )


def surnames(authors: str | list[str]) -> list[str]:
    """Surnames, lowercased, from a BibTeX author field ("Collet, Yann and Nick
    Terrell") or a list of names."""
    names = (
        authors if isinstance(authors, list) else re.split(r"\s+and\s+", authors or "")
    )
    out = []
    for n in names:
        n = re.sub(r"[{}\\]", "", _ascii(n or "")).strip()
        if not n or n.lower() in ("others", "et al", "et al."):
            continue
        last = n.split(",")[0] if "," in n else n.split()[-1]
        last = re.sub(r"[^a-z-]", "", last.lower())
        if last:
            out.append(last)
    return out


def arxiv_id(*texts: str) -> str:
    """The first arXiv identifier in `texts` (an eprint field, a URL, a venue field
    "arXiv preprint arXiv:...", a DOI 10.48550/arXiv....), or ""."""
    for t in texts:
        t = (t or "").strip()
        m = _PLAIN_ARXIV.match(t) or _ARXIV_ID.search(t)
        if m:
            return m.group(1)
    return ""


def norm_doi(doi: str) -> str:
    return re.sub(
        r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", (doi or "").strip().lower()
    )


def _year(v) -> int | None:
    m = re.search(r"\d{4}", str(v or ""))
    return int(m.group(0)) if m else None


@dataclass
class _Work:
    """One work, as either side knows it."""

    node: str | None = None
    titles: list[str] = _field(default_factory=list)
    url: str = ""
    doi: str = ""
    arxiv: str = ""
    authors: list[str] = _field(default_factory=list)
    year: int | None = None


def _db_work(db: sqlite3.Connection | None, node: str | None, memo: dict) -> _Work:
    """What the index holds about `node` (title, DOI, arXiv id, authors, year)."""
    if db is None or not node:
        return _Work()
    if node in memo:
        return memo[node]
    w = _Work(node=node)
    kind, _, ident = node.partition(":")
    if kind == "p" and ident.isdigit():
        row = db.execute(
            "SELECT title, doi, arxiv_id, authors, year FROM papers WHERE id = ?",
            (int(ident),),
        ).fetchone()
        if row is not None:
            try:
                names = json.loads(row[3] or "[]")
            except ValueError:
                names = []
            w = _Work(
                node=node,
                titles=[row[0] or ""],
                doi=norm_doi(row[1] or ""),
                arxiv=arxiv_id(row[2] or "", row[1] or ""),
                authors=surnames(names if isinstance(names, list) else []),
                year=row[4],
            )
    elif kind == "x" and ident:
        row = db.execute(
            "SELECT title, doi, year FROM external_works WHERE openalex_id = ?",
            (ident,),
        ).fetchone()
        if row is not None:
            w = _Work(
                node=node,
                titles=[row[0] or ""],
                doi=norm_doi(row[1] or ""),
                arxiv=arxiv_id(row[1] or ""),
                year=row[2],
            )
    memo[node] = w
    return w


def _gold_work(g: GoldWork, db: sqlite3.Connection | None, memo: dict) -> _Work:
    """The authors' work: its .bib fields first, the index for what they lack (a
    ground truth written before these fields existed still gets them)."""
    d = _db_work(db, g.node, memo)
    return _Work(
        node=g.node,
        titles=[t for t in (g.title, *d.titles) if t],
        url=g.url,
        doi=norm_doi(g.doi) or d.doi,
        arxiv=g.arxiv or d.arxiv,
        authors=g.authors or d.authors,
        year=g.year or d.year,
    )


def _written_work(
    i: dict, bib: dict[str, dict], db: sqlite3.Connection | None, memo: dict
) -> _Work:
    """A written citation: the index record behind it when it has one (a key can
    stand for two versions in one run), else its .bib entry."""
    e = bib.get(i.get("key", "")) or {}
    d = _db_work(db, i.get("node"), memo)
    has_db = bool(d.titles)
    eprint = arxiv_id(e.get("eprint", ""), e.get("url", ""), e.get("venue", ""))
    return _Work(
        node=i.get("node"),
        titles=[t for t in (i.get("title", ""), *d.titles, e.get("title", "")) if t],
        url=i.get("url") or "",
        doi=d.doi if has_db else norm_doi(e.get("doi", "")),
        arxiv=d.arxiv if has_db else (eprint or arxiv_id(e.get("doi", ""))),
        authors=d.authors or surnames(e.get("author", "")),
        year=d.year if has_db else _year(e.get("year")),
    )


def _versions(a: _Work, g: _Work) -> bool:
    """Two records of one work (an arXiv and a conference version, a conference
    paper and its extended article): the same first author, nearly the same authors, at most 4
    years apart, the same numbers in the title ("Qwen2.5" is not "Qwen2"), and the
    same title words (60% of them) or the same name before the colon ("OpenZL: ...")."""
    if not a.authors or not g.authors or a.authors[0] != g.authors[0]:
        return False
    sa, sg = set(a.authors), set(g.authors)
    if len(sa & sg) < 0.8 * min(len(sa), len(sg)):
        return False
    if a.year and g.year and abs(int(a.year) - int(g.year)) > 4:
        return False
    for ta in a.titles:
        for tg in g.titles:
            ca = {w for w in title_words(ta) if w not in _TITLE_STOP}
            cg = {w for w in title_words(tg) if w not in _TITLE_STOP}
            if not ca or not cg:
                continue
            digits = {w for w in ca if any(c.isdigit() for c in w)}
            if digits != {w for w in cg if any(c.isdigit() for c in w)}:
                continue
            if len(ca & cg) / len(ca | cg) >= 0.6:
                return True
            ha = title_words(ta.split(":")[0]) if ":" in ta else ()
            hg = title_words(tg.split(":")[0]) if ":" in tg else ()
            if ha and ha == hg and len(ha) <= 3:
                return True
    return False


def same_work(a: _Work, g: _Work) -> str:
    """How the written work `a` is the authors' work `g`: "node", "doi", "arxiv",
    "page" (`same_page`), "title" (the same words, at least 3), "version"
    (`_versions`); "" when it is not."""
    if a.node and a.node == g.node:
        return "node"
    if a.doi and a.doi == g.doi:
        return "doi"
    if a.arxiv and a.arxiv == g.arxiv:
        return "arxiv"
    if a.url and g.url and same_page(g.url, a.url):
        return "page"
    ga = {title_words(t) for t in g.titles}
    if any(len(w) >= 3 and w in ga for w in map(title_words, a.titles)):
        return "title"
    if _versions(a, g):
        return "version"
    return ""


class Gold(BaseModel):
    title: str = ""
    sites: list[GoldSite]
    works: dict[str, GoldWork]

    def nodes(self, keys: list[str]) -> set[str]:
        return {w.node for k in keys if (w := self.works.get(k)) and w.node}


def strip_cites(tex: str) -> str:
    return CITE_RE.sub("", tex)


def read_project(src: Path) -> dict[str, str]:
    """The text files of a paper folder; hidden folders (`.citescout`) are skipped."""
    out = {}
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if any(part.startswith(".") for part in rel.parts):
            continue
        if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES:
            out[rel.as_posix()] = p.read_text(encoding="utf-8", errors="replace")
    return out


def load_gold(out: Path) -> Gold:
    return Gold.model_validate_json((out / GROUND_TRUTH).read_text(encoding="utf-8"))


def _entries(files: dict[str, str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for name, text in files.items():
        if name.endswith(".bbl"):
            for k, v in parse_bbl(text).items():
                out.setdefault(k, v)
    for name, text in files.items():
        if name.endswith(".bib"):
            out.update(parse_bib(text))  # a .bib beats the compiled .bbl
    return out


def _brackets(text: str, raw) -> list[GoldBracket]:
    words = list(WORD.finditer(text))
    out = []
    for at, keys in raw:
        at = min(at, len(words))
        before = text[words[max(0, at - 6)].start() : words[at - 1].end()] if at else ""
        out.append(GoldBracket(at=at, before=before, keys=list(keys)))
    return out


def gold_sites(files: dict[str, str]) -> tuple[list[GoldSite], str]:
    """Every sentence of the paper that holds citations, with where each bracket
    stands (also used on a written copy, to see where CiteScout put its brackets)."""
    main = find_main_tex(files)
    if main is None:
        raise ValueError("no main .tex file (with \\documentclass) found")
    flat, lmap = flatten_map(files, main)
    sites = []
    for s in all_sentences(flat, leak_check=False):  # named + cited is a real site
        if not s.keys:
            continue
        f, ln = lmap[s.line - 1] if 0 < s.line <= len(lmap) else (main, s.line)
        sites.append(
            GoldSite(
                file=f,
                line=ln,
                section=s.section,
                sentence=s.text,
                keys=s.keys,
                part=s.part,
                top=s.top,
                brackets=_brackets(s.text, s.brackets),
            )
        )
    return sites, main


def _arxiv_node(db: sqlite3.Connection | None, aid: str) -> str | None:
    """The index paper with this arXiv id. The ground truth's title lookup misses a
    work whose .bib entry carries another version's title (a renamed conference
    version, a dropped subtitle) although its arXiv id is in the index."""
    if db is None or not aid:
        return None
    r = db.execute("SELECT id FROM papers WHERE arxiv_id = ?", (aid,)).fetchone()
    return f"p:{r[0]}" if r else None


def prepare(src: Path, out: Path, db: sqlite3.Connection | None = None) -> Gold:
    """Write the test folder `out`: a copy of the paper `src` with every citation
    removed, every .bib emptied and no .bbl (cold start), plus `ground_truth.json`.
    An existing test folder (one that holds a ground truth file) is replaced; any
    other existing non-empty folder is refused."""
    import shutil

    from citescout.evaluation.sentences import _Resolver
    from citescout.index.match import external_index
    from citescout.pipeline.context import readable_title

    o, s_ = out.resolve(), src.resolve()
    if o == s_ or o in s_.parents or s_ in o.parents:
        raise ValueError(
            "the test folder must be separate from the paper's folder (not the same, "
            "not inside it, not around it)"
        )
    if out.exists() and any(out.iterdir()) and not (out / GROUND_TRUTH).exists():
        raise ValueError(f"{out} exists and is not a test folder; choose another path")
    files = read_project(src)
    sites, main = gold_sites(files)
    entries = _entries(files)
    raw = _raw_entries(files)
    keys = sorted({k for s in sites for k in s.keys})
    resolve = _Resolver(db, entries, external_index(db)) if db is not None else None
    works = {}
    memo: dict = {}
    for k in keys:
        ref = resolve(k) if resolve is not None else None
        e = entries.get(k) or {}
        aid = arxiv_id(
            e.get("eprint", ""), e.get("url", ""), e.get("venue", ""), e.get("doi", "")
        )
        node = ref.node if ref else _arxiv_node(db, aid)
        d = _db_work(db, node, memo)
        works[k] = GoldWork(
            key=k,
            title=e.get("title", ""),
            node=node,
            url=entry_url(e, raw.get(k, "")),
            doi=norm_doi(e.get("doi", "")) or d.doi,
            arxiv=aid or d.arxiv,
            authors=surnames(e.get("author", "")) or d.authors,
            year=_year(e.get("year")) or d.year,
        )
    for site in sites:
        site.references = [
            SiteRef(
                key=k,
                title=works[k].title,
                in_index=works[k].node is not None,
                url=works[k].url,
            )
            for k in site.keys
        ]
    gold = Gold(
        # the flattened paper: a title macro may be defined in an included file
        title=readable_title(flatten_map(files, main)[0]),
        sites=sites,
        works=works,
    )
    if out.exists():
        shutil.rmtree(out)
    # the whole paper (figures, class files): the copy still compiles
    shutil.copytree(src, out, ignore=shutil.ignore_patterns(".*", "*.bbl"))
    for name, text in files.items():
        # only the paper's text changes; class and style files stay byte for byte
        # (the compiled .bbl, which would give the answers away, is not copied)
        if name.endswith(".bib"):
            (out / name).write_text("")
        elif name.endswith(".tex"):
            stripped = strip_cites(text)
            if stripped != text:
                (out / name).write_text(stripped, encoding="utf-8")
    (out / GROUND_TRUTH).write_text(gold.model_dump_json(indent=1), encoding="utf-8")
    return gold


# -- aligning the scan with the answer key ------------------------------------------


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _similar(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _words(a), _words(b), autojunk=False).ratio()


MIN_SIMILAR = 0.6


def align(sites: list[GoldSite], items: list[dict]) -> list[int | None]:
    """For each gold site, the index of the scan item holding the same sentence:
    same file, nearest line (within 3), most similar text; None when none fits."""
    out: list[int | None] = []
    for s in sites:
        best, best_score = None, MIN_SIMILAR
        for i, it in enumerate(items):
            if it.get("file") and it["file"] != s.file:
                continue
            if abs(int(it.get("line", 0)) - s.line) > 3:
                continue
            score = _similar(s.sentence, it.get("sentence", ""))
            if score > best_score:
                best, best_score = i, score
        out.append(best)
    return out


def _cands(item: dict) -> list[dict]:
    seen, out = set(), []
    for r in item.get("slot_results") or []:
        for c in r.get("candidates") or []:
            p = c["rec"]["paper"]
            node = f"p:{p['index_id']}" if p.get("index_id") is not None else None
            key = node or p.get("title", "").lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(
                {
                    "node": node,
                    "title": p.get("title", ""),
                    "own": c.get("own_work", False),
                }
            )
    return out


class Score(BaseModel):
    condition: str
    sites: int
    sites_found: int  # gold sites whose sentence the scan flagged as needing a citation
    extra_spots: int  # sentences flagged that the authors did not cite
    works: int
    works_in_index: int
    works_found: int  # cited works shown at a site where the authors cite them
    shown: int  # candidates shown at gold sites
    shown_author: int
    shown_linked: int
    shown_co_cited: int
    shown_other: int  # no citation evidence
    shown_outside_index: int
    own_works: int  # cited works by the authors themselves (in the index)
    own_found: int
    web_works: int = 0  # cited works outside the index that have a web address
    web_found: int = 0  # ... whose page was suggested where the authors cite them
    pages_shown: int = 0  # web pages suggested at citation sites
    seconds: float = 0.0
    tokens: int = 0
    cache_hit: int = 0
    cache_miss: int = 0
    usd: float = 0.0
    compactions: int = 0
    reused_claims: int = 0
    inserted: int = 0  # D: papers the simulated author inserted


def score(
    gold: Gold,
    report: dict,
    db: sqlite3.Connection | None,
    condition: str = "",
    own_nodes: set[str] | None = None,
    usage: dict | None = None,
) -> Score:
    from citescout.evaluation.alternatives import classify

    items = report.get("items") or []
    match = align(gold.sites, items)
    flagged = {i for i, it in enumerate(items) if it.get("needs_citation")}
    found_sites = sum(1 for m in match if m is not None and m in flagged)
    found_works: set[str] = set()
    kinds = {"author": 0, "linked": 0, "co_cited": 0, "other": 0}
    shown = outside = 0
    for s, m in zip(gold.sites, match):
        if m is None or m not in flagged:
            continue
        want = gold.nodes(s.keys)
        for c in _cands(items[m]):
            shown += 1
            if c["node"] is None:
                outside += 1
                continue
            if c["node"] in want:
                found_works |= {k for k in s.keys if gold.works[k].node == c["node"]}
            if db is not None:
                kinds[classify(c["node"], [want], db)] += 1
            elif c["node"] in want:
                kinds["author"] += 1
            else:
                kinds["other"] += 1
    web = {k for k, w in gold.works.items() if not w.node and w.url}
    web_found: set[str] = set()
    pages_shown = 0
    for s, m in zip(gold.sites, match):
        if m is None or m not in flagged:
            continue
        pages = [
            pg.get("url", "")
            for r in items[m].get("slot_results") or []
            for pg in r.get("pages") or []
        ]
        pages_shown += len(pages)
        for k in s.keys:
            if k in web and any(same_page(gold.works[k].url, u) for u in pages):
                web_found.add(k)
    own = {k for k, w in gold.works.items() if own_nodes and w.node in own_nodes}
    u = usage or {}
    return Score(
        condition=condition,
        sites=len(gold.sites),
        sites_found=found_sites,
        extra_spots=len(flagged - {m for m in match if m is not None}),
        works=len(gold.works),
        works_in_index=sum(1 for w in gold.works.values() if w.node),
        works_found=len(found_works),
        shown=shown,
        shown_author=kinds["author"],
        shown_linked=kinds["linked"],
        shown_co_cited=kinds["co_cited"],
        shown_other=kinds["other"],
        shown_outside_index=outside,
        own_works=len(own),
        own_found=len(own & found_works),
        web_works=len(web),
        web_found=len(web_found),
        pages_shown=pages_shown,
        **{k: u[k] for k in Score.model_fields if k in u},
    )


# -- one run ---------------------------------------------------------------------------


async def run_condition(
    out: Path,
    condition: str,
    settings,
    *,
    max_claims: int,
    estimate_only: bool = False,
    reuse_replies: bool = False,
) -> dict:
    """Scan the test folder `out` under `condition`; write
    `out/.citescout/runs/<condition>/report.json`
    and `usage.json`. With `estimate_only`, plan only (no model call) and return the
    estimate."""
    from citescout import llm
    from citescout.api.sessions import open_run
    from citescout.evaluation.slots_eval import estimate_usd
    from citescout.pipeline.context import build_project_context
    from citescout.pipeline.run import build_deps
    from citescout.scan import (
        TOKENS_PER_CLAIM,
        agent_bound_per_claim,
        plan_scan,
        run_scan,
    )
    from citescout.session import SessionStore

    flags = CONDITIONS[condition]
    run_dir = out / ".citescout" / "runs" / condition
    run_dir.mkdir(parents=True, exist_ok=True)
    s = settings.model_copy(deep=True)
    s.slots.paper_memory = flags["paper_memory"]
    s.slots.session = flags["session"]
    s.slots.auto_cite = flags.get("auto_cite", False)
    s.cache_path = run_dir / "replies.sqlite"  # fresh: every call goes to the model
    if s.cache_path.exists() and not reuse_replies:  # reuse: debugging a crash only
        s.cache_path.unlink()
    files = read_project(out)
    main = find_main_tex(files)
    deps = build_deps(s)
    try:
        plan = await plan_scan(files, deps, s, main=main, audit=False)
        # the same bound as the scan's own safety cap (`scan._check_slots_budget`):
        # every spot charged as if it went to the agent
        tokens = plan.estimate_tokens(0, max_claims, "slots")
        if s.slots.escalate:
            tokens += max_claims * agent_bound_per_claim(s)
        estimate = {
            "sentences": len(plan.sentences),
            "llm_calls_upper_bound": plan.llm_calls_upper_bound(0, max_claims, "slots"),
            "tokens": tokens,
            "usd_upper": round(estimate_usd(tokens, s), 2),
            "within_cap": tokens <= s.max_paid_claims * TOKENS_PER_CLAIM["pipeline"],
        }
        if estimate_only:
            return estimate
        run = None
        if flags["session"]:
            ctx = build_project_context(files, main)
            run = open_run(
                "whole-paper:" + str(out.resolve()),
                ctx,
                s,
                llm=deps.fast_llm,
                store=SessionStore(run_dir / "sessions"),
            )
        start = time.monotonic()
        with llm.count_tokens() as c:
            report = await run_scan(
                plan,
                deps,
                s,
                max_claims=max_claims,
                max_audit=0,
                mode="slots",
                escalate=s.slots.escalate,
                session_run=run,
            )
        usage = {
            "seconds": round(time.monotonic() - start, 1),
            "tokens": c.tokens,
            "cache_hit": c.cache_hit,
            "cache_miss": c.cache_miss,
            "usd": round(estimate_usd(c.tokens, s, c.cache_hit, c.cache_miss), 3),
            "compactions": c.compactions,
            "reused_claims": (run.session.stats.get("reused_claims", 0) if run else 0)
            + (run.session.stats.get("waited_claims", 0) if run else 0),
            "inserted": len(run.inserted_nodes()) if run else 0,
            "estimate": estimate,
        }
        (run_dir / "report.json").write_text(report.model_dump_json(indent=1))
        (run_dir / "usage.json").write_text(json.dumps(usage, indent=1))
        return usage
    finally:
        await deps.aclose()


# -- placement check (free) ------------------------------------------------------------


def _in_comment(text: str, at: int) -> bool:
    line = text[text.rfind("\n", 0, at) + 1 : at]
    return re.search(r"(?<!\\)%", line) is not None


def _in_math(text: str, at: int) -> bool:
    ps = max(text.rfind("\n\n", 0, at), 0)
    return len(re.findall(r"(?<!\\)\$", text[ps:at])) % 2 == 1


def place_check(out: Path) -> dict:
    """For every citation site of the answer key: find its sentence in the draft,
    place the authors' first key with the command line's placer, and check the
    result. Returns counts and the failures (free: no model call)."""
    from citescout.place import (
        DocIndex,
        apply_edits,
        cite_edit,
        insertion_point,
        locate,
    )

    gold = load_gold(out)
    files = read_project(out)
    index: dict[str, DocIndex] = {}
    counts = {"sites": len(gold.sites), "found": 0, "approximate": 0, "placed_ok": 0}
    problems: list[str] = []
    for s in gold.sites:
        text = files.get(s.file)
        where = f"{s.file}:{s.line}"
        if text is None:
            problems.append(f"{where}: file not in the draft")
            continue
        idx = index.setdefault(s.file, DocIndex(text))
        got = locate(idx, s.sentence, s.line)
        if got is None:
            problems.append(f"{where}: sentence not found: {s.sentence[:70]}")
            continue
        span, approx = got
        counts["found"] += 1
        counts["approximate"] += approx
        at = insertion_point(text, span)
        edit = cite_edit(text, at, s.keys[0])
        if edit is None:
            problems.append(f"{where}: no edit")
            continue
        new = apply_edits(text, [edit])
        bad = []
        if not span.start <= edit.start <= span.end:
            bad.append("outside the sentence")
        if _in_comment(text, edit.start):
            bad.append("inside a comment")
        if _in_math(text, edit.start):
            bad.append("inside math")
        if strip_cites(new) != text:
            bad.append("removing the cite does not give the draft back")
        if abs(text.count("\n", 0, span.start) + 1 - s.line) > 3:
            bad.append("far from the expected line")
        if bad:
            problems.append(f"{where}: {', '.join(bad)}: {s.sentence[:60]}")
        else:
            counts["placed_ok"] += 1
    return {**counts, "problems": problems}


# -- scoring what `citescout cite` wrote ----------------------------------------------

# kinds of a citation written at a sentence the authors cite
KINDS = ("author", "author_other_place", "linked", "co_cited", "other")
COLUMNS = (*KINDS, "extra", "unknown")
LABELS = {
    "author": "author",
    "author_other_place": "author, other place",
    "linked": "linked",
    "co_cited": "co cited",
    "other": "other",
    "extra": "extra",
    "unknown": "unknown",
}
OWN_CONTENT = ("roadmap", "list_intro", "contribution", "results")
# words a written bracket may stand after the authors' bracket and still be at it
SLACK = 3


def _map_at(at: int, src: str, dst: str) -> int:
    """The word offset `at` in `src` carried over to `dst`, the same sentence perhaps
    cleaned a little differently."""
    a, b = _words(src), _words(dst)
    if a == b:
        return at
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    best, gap = at, None
    for i, j, n in sm.get_matching_blocks():
        if i <= at <= i + n and n:
            return j + (at - i)
        d = min(abs(at - i), abs(at - i - n))
        if n and (gap is None or d < gap):
            best, gap = (j if at < i else j + n), d
    return best


def _anchor_at(sentence: str, anchor: str) -> int | None:
    """Where a citation put after `anchor` stands (words of the sentence before it),
    at the anchor's first occurrence; None when the anchor is not in the sentence."""
    s, a = _words(sentence), _words(anchor)
    for k in range(len(s) - len(a) + 1) if a else ():
        if s[k : k + len(a)] == a:
            return k + len(a)
    return None


def clause_breaks(sentence: str) -> list[int]:
    """Where a colon or a semicolon ends a clause of the sentence: the words before
    each."""
    return [
        len(WORD.findall(sentence[: m.start()])) for m in _CLAUSE.finditer(sentence)
    ]


_CLAUSE = re.compile(r"[;:](?=\s|$)")


def at_their_bracket(
    at: int,
    brackets: list[GoldBracket],
    keys: set[str],
    breaks: list[int] | None = None,
) -> bool:
    """A bracket written `at` words into the sentence stands at one of the authors'
    brackets that hold `keys`. Each of their brackets covers the words before it,
    back to their previous bracket or the last colon or semicolon (`breaks`), so
    "Recent works~[x] have shown ..." matches their "... compression~[x]." at the
    end, and "them: SPFresh~[s]" is not matched by a bracket on "them". A written
    bracket may also stand up to SLACK words after theirs, unless another of
    theirs stands right at it: "Zstandard and Brotli~[zstd]" is not their
    "Zstandard~[zstd]". With no bracket on record every place counts."""
    if not brackets:
        return True
    offs = sorted({b.at for b in brackets})
    held = {o: {k for b in brackets if b.at == o for k in b.keys} for o in offs}
    nxt = next((o for o in offs if o >= at), None)
    if nxt is not None and held[nxt] & keys:
        lo = max(
            [o for o in offs if o < nxt] + [b for b in breaks or () if b < nxt] + [-1]
        )
        if at > lo or at == nxt:
            return True
    if nxt == at:
        return False
    prev = next((o for o in reversed(offs) if o < at), None)
    return prev is not None and at - prev <= SLACK and bool(held[prev] & keys)


# -- sentences that state the paper's own content (rules, no model) ------------------

# a run-in heading before the sentence ("Similarity Search Baselines. To evaluate")
_RUN_IN = re.compile(
    r"^[A-Z][\w'\u2019()-]*(?:\s+[\w'\u2019()-]+){0,6}[.:]\s+(?=[A-Z])"
)
_ROADMAP = re.compile(
    r"^(?:in )?(?:this|the following|the next) (?:section|subsection|chapter)\b"
    r"|^(?:the )?(?:rest|remainder) of (?:this|the) (?:paper|section|article)\b"
    r"|^(?:section|sections|§)\s*\d+(?:\s*(?:and|-)\s*\d+)?\s+(?:describes?|presents?"
    r"|discuss(?:es)?|reviews?|introduces?|covers?|details?|evaluates?|concludes?)\b"
    r"|^we (?:first|next|then|now|finally) (?:describe|present|discuss|review"
    r"|introduce|detail|explain|outline|give an overview)\b",
    re.IGNORECASE,
)
_CONTRIBUTION = re.compile(
    r"\bto (?:the best of )?our knowledge\b|\bfirst-of-its-kind\b"
    r"|\b(?:the|our) first (?:work|system|study|paper|approach|design|framework)\b"
    r"|\bwe are the first\b|\bour (?:key |main |primary )?contributions?\b"
    r"|^(?:in )?this paper\b",
    re.IGNORECASE,
)
# a measured quantity: 70.5%, 3.9x, 22.9 GB/s, 25,000 QPS, "500 faster" (the
# scanner blanks math, so "3.86$\times$ faster" reads "3.86 faster")
_MEASURE = re.compile(
    r"\d(?:[\d,.]*\d)?\s*(?:%|x\b|times\b|[kmgt]b/s\b|[kmgt]bps\b|qps\b|ops/s\b|ms\b"
    r"|seconds?\b|minutes?\b|hours?\b)"
    r"|\d\s*(?:--?|to)?\s*\d*\s+(?:faster|slower|higher|lower|smaller|larger|fewer)\b",
    re.IGNORECASE,
)
_COMPARE = re.compile(
    r"\b(?:achiev\w*|outperform\w*|reduc\w*|improv\w*|speedups?|faster|slower|higher"
    r"|lower|better|worse|exceed\w*|sustain\w*|deliver\w*|saves?|drops?|grows?"
    r"|increas\w*|decreas\w*|compared (?:to|with)|up to)\b",
    re.IGNORECASE,
)
_EVAL_TOP = re.compile(r"evaluat|experiment|result|measurement", re.IGNORECASE)


def own_content(sentence: str, top: str, list_lead: str = "") -> str:
    """The kind of the paper's own content a sentence states, when its words and its
    top-level section `top` show it (a citation never belongs there):

    - "roadmap": "This section reviews ...", "The rest of this paper ...";
    - "list_intro": a sentence that ends with a colon, before a list;
    - "contribution": in the introduction, a claim to be first, "In this paper ...",
      or an item of a list whose lead-in `list_lead` names the contributions;
    - "results": in an evaluation section, a measured number with a comparison.

    "" for any other sentence. Rules only: an own claim, insight or verdict on prior
    work worded like prose (the larger part) is not told and stays "" here."""
    s = sentence.strip()
    body = _RUN_IN.sub("", s, count=1)
    if _ROADMAP.search(s) or _ROADMAP.search(body):
        return "roadmap"
    if s.endswith(":"):
        return "list_intro"
    if "introduction" in top.lower() and (
        _CONTRIBUTION.search(body)
        or re.search(r"contribution", list_lead, re.IGNORECASE)
    ):
        return "contribution"
    if _EVAL_TOP.search(top) and _MEASURE.search(s) and _COMPARE.search(s):
        return "results"
    return ""


_LIST_ENV = re.compile(r"\\(begin|end)\s*\{(?:itemize|enumerate|description)\*?\}")


def _list_lead(text: str, line: int) -> str:
    """The lead-in of the list that holds `line` of `text` (the last paragraph before
    its \\begin, comments removed); "" when the line is in no list."""
    t = _strip_comments(text)
    pos = sum(len(x) + 1 for x in t.split("\n")[: max(line - 1, 0)])
    stack: list[int] = []
    for m in _LIST_ENV.finditer(t, 0, pos):
        if m.group(1) == "begin":
            stack.append(m.start())
        elif stack:
            stack.pop()
    if not stack:
        return ""
    lead = t[max(0, stack[-1] - 400) : stack[-1]]
    return re.split(r"\n[ \t\f]*\n", lead)[-1].strip()


def _written_sites(written: dict[str, str] | None) -> dict[str, list[GoldSite]]:
    """The cited sentences of the written copy, by file, with CiteScout's brackets."""
    tex = {k: v for k, v in (written or {}).items() if k.endswith(".tex")}
    if find_main_tex(tex) is None:
        return {}
    out: dict[str, list[GoldSite]] = {}
    for s in gold_sites(tex)[0]:
        out.setdefault(s.file, []).append(s)
    return out


def _written_at(
    i: dict, wsites: dict[str, list[GoldSite]], used: dict[tuple, int]
) -> tuple[int | None, GoldSite | None]:
    """Where the bracket CiteScout wrote for the insert `i` stands in the written copy
    (words of i's sentence before it), and the written sentence; a key written twice
    in one sentence is taken in order."""
    best, score = None, MIN_SIMILAR
    for s in wsites.get(i["file"], []):
        if i["key"] not in s.keys or abs(s.line - int(i["line"])) > 3:
            continue
        sc = _similar(s.sentence, i["sentence"])
        if sc > score:
            best, score = s, sc
    if best is None:
        return None, None
    ats = [b.at for b in best.brackets if i["key"] in b.keys]
    k = (best.file, best.line, best.sentence, i["key"])
    n = used.get(k, 0)
    used[k] = n + 1
    if not ats:
        return None, best
    return _map_at(ats[min(n, len(ats) - 1)], best.sentence, i["sentence"]), best


def site_pairs(gold: Gold) -> list[tuple[int, str]]:
    """The authors' (sentence, work) pairs: each cited sentence with each work it cites
    (once), the unit of recall."""
    return [
        (n, k)
        for n, site in enumerate(gold.sites)
        for k in dict.fromkeys(site.keys)
        if k in gold.works
    ]


SIZES = ("1", "2-4", "5+")


def _size(n: int) -> str:
    return "1" if n == 1 else ("2-4" if n <= 4 else "5+")


def pair_recall(gold: Gold, pair_hits: set[tuple[int, str]]) -> dict:
    """Recall over the authors' pairs: how many were written at their sentence, in
    all and by how many works the sentence cites (1, 2-4, 5 or more)."""
    pairs = site_pairs(gold)
    per_site: dict[int, list[str]] = {}
    for n, k in pairs:
        per_site.setdefault(n, []).append(k)
    by_size = {b: {"sentences": 0, "pairs": 0, "written": 0} for b in SIZES}
    for n, ks in per_site.items():
        row = by_size[_size(len(ks))]
        row["sentences"] += 1
        row["pairs"] += len(ks)
        row["written"] += sum((n, k) in pair_hits for k in ks)
    return {
        "pairs": len(pairs),
        "pairs_written_at_their_sentence": sum(p in pair_hits for p in pairs),
        "pairs_by_size": by_size,
    }


STAGES = (
    "no_spot",
    "not_found",
    "found_elsewhere",
    "not_supporting",
    "supporting_not_chosen",
    "chosen_not_written",
    "written",
)
STAGE_LABELS = {
    "no_spot": "no citation spot at the sentence",
    "not_found": "spot searched, work not found anywhere in the run",
    "found_elsewhere": "found only for another sentence",
    "not_supporting": "found there, not rated supporting",
    "supporting_not_chosen": "rated supporting (or its page found), not chosen",
    "chosen_not_written": "chosen, not written there",
    "written": "written at the sentence",
}


def _spot_work(c: dict) -> _Work:
    return _Work(
        node=f"p:{c['index_id']}" if c.get("index_id") is not None else None,
        titles=[c.get("title") or ""],
        doi=norm_doi(c.get("doi") or ""),
        arxiv=c.get("arxiv") or "",
        authors=surnames(c.get("authors") or []),
        year=c.get("year"),
    )


def _page_work(p: dict) -> _Work:
    return _Work(url=p.get("url") or "", titles=[p.get("title") or ""])


def lost_stages(
    gold: Gold,
    spots: list[dict],
    pair_hits: set[tuple[int, str]],
    gw: dict[str, _Work],
) -> dict:
    """Where each of the authors' pairs ended (`STAGES`), from the run's spots
    (`.citescout/spots.json`, `apply.spots_json`): no spot at the sentence; a spot,
    but the work was found nowhere in the run, or only for another sentence; found
    there but not rated supporting; supporting (or its page found) but not chosen;
    chosen but not written; written. Also the lost pairs one by one."""
    items = [
        {"file": x["file"], "line": x["line"], "sentence": x["sentence"]} for x in spots
    ]
    match = align(gold.sites, items)
    every = [
        w
        for x in spots
        for sp in x["spots"]
        for w in [_spot_work(c) for c in sp["candidates"]]
        + [_page_work(p) for p in sp["pages"]]
    ]
    counts = {st: 0 for st in STAGES}
    lost: list[dict] = []
    for n, k in site_pairs(gold):
        site, g = gold.sites[n], gw[k]
        m = match[n]
        sp = spots[m]["spots"] if m is not None else []
        if (n, k) in pair_hits:
            st = "written"
        elif not sp:
            st = "no_spot"
        else:
            here = [
                (s, c)
                for s in sp
                for c in s["candidates"]
                if same_work(_spot_work(c), g)
            ]
            pages = [
                (s, p) for s in sp for p in s["pages"] if same_work(_page_work(p), g)
            ]
            if not here and not pages:
                found = any(same_work(w, g) for w in every)
                st = "found_elsewhere" if found else "not_found"
            elif any(c["key"] in s["auto_keys"] for s, c in here) or any(
                p.get("key") and p["key"] in s["auto_keys"] for s, p in pages
            ):
                st = "chosen_not_written"
            elif pages or any(
                c.get("verdict") == "supports" or c.get("origin") is True
                for _s, c in here
            ):
                st = "supporting_not_chosen"
            else:
                st = "not_supporting"
        counts[st] += 1
        if st != "written":
            w = gold.works[k]
            lost.append(
                {
                    "file": site.file,
                    "line": site.line,
                    "key": k,
                    "title": w.title,
                    "page": bool(w.url and not w.node),
                    "stage": st,
                    "spots": [
                        {
                            "reason": s["reason"],
                            "anchor": s["anchor"],
                            "status": s["status"],
                        }
                        for s in sp
                    ],
                }
            )
    return {"counts": counts, "lost": lost}


def score_written(
    gold: Gold,
    result: dict,
    db: sqlite3.Connection | None,
    written: dict[str, str] | None = None,
    spots: list[dict] | None = None,
) -> dict:
    """Judge every citation `citescout cite` inserted (`.citescout/result.json`)
    against the authors' citations of the same sentence. `written`: the test copy's
    files after the run (`read_project`): where each bracket stands and the written
    .bib entries; without it the anchor gives the place.

    At a sentence the authors cite, a citation is:
    - "author": one of their works there (the same index id, DOI, arXiv id, page
      (`same_page`), title, or another version: `same_work`) at their bracket
      (`at_their_bracket`);
    - "author_other_place": one of their works there, on another clause or name;
    - "linked" / "co_cited": cites or is cited by one of their works there / often
      cited together with one (`alternatives.classify`); "other": no such evidence;
    - "unknown": nothing to judge by (no index id, no page, no match).
    At a sentence they left uncited it is "extra", with two counts apart: one of
    their works (cited elsewhere in the paper), and a sentence of the paper's own
    content (`own_content`). An extra is not link-tested: against the whole
    reference list nearly every paper of the field is "linked".
    Also: the authors' works written at their sentence, and at their bracket; the
    authors' (sentence, work) pairs written at their sentence, in all and by how many
    works the sentence cites (`pair_recall`); with the run's `spots`
    (`.citescout/spots.json`), where each lost pair was lost (`lost_stages`)."""
    from citescout.evaluation.alternatives import classify

    inserted = result.get("inserted") or []
    sentences: list[dict] = []
    where: dict[tuple, int] = {}
    for i in inserted:
        k = (i["file"], i["line"], i["sentence"])
        if k not in where:
            where[k] = len(sentences)
            sentences.append(
                {"file": i["file"], "line": i["line"], "sentence": i["sentence"]}
            )
    match = align(gold.sites, sentences)
    site_of = {m: n for n, m in enumerate(match) if m is not None}
    all_nodes = {w.node for w in gold.works.values() if w.node}
    # under a publication cutoff, works dated on or after it (or of that year with no
    # date on record) could not be suggested: the reachable part of the index works
    before = result.get("before") or ""
    reachable = set(all_nodes)
    if before and db is not None:
        year = int(before[:4])
        for node in all_nodes:
            if not node.startswith("p:"):
                continue
            row = db.execute(
                "SELECT pub_date, year FROM papers WHERE id = ?", (int(node[2:]),)
            ).fetchone()
            if row is None:
                continue
            ok = row[0] < before if row[0] else (row[1] is not None and row[1] < year)
            if not ok:
                reachable.discard(node)
    memo: dict = {}
    gw = {k: _gold_work(w, db, memo) for k, w in gold.works.items()}
    bib: dict[str, dict] = {}
    for name, text in sorted((written or {}).items()):
        if name.endswith(".bib"):
            bib.update(parse_bib(text))
    wsites = _written_sites(written)
    used: dict[tuple, int] = {}
    groups: dict[str, dict[str, int]] = {}
    pages = {"same_page": 0, "other_page": 0, "no_page_cited_there": 0}
    split = {"authors_work": 0, "own_content": 0, **{k: 0 for k in OWN_CONTENT}}
    at_sentence: set[str] = set()
    at_bracket: set[str] = set()
    pair_hits: set[tuple[int, str]] = set()  # (site, key) written at that sentence
    place_unknown = 0
    examples: list[str] = []
    citations: list[dict] = []
    for i in inserted:
        n = site_of.get(where[(i["file"], i["line"], i["sentence"])])
        site = gold.sites[n] if n is not None else None
        g = groups.setdefault(i["reason"], {k: 0 for k in COLUMNS})
        work = _written_work(i, bib, db, memo)
        at, wsite = _written_at(i, wsites, used)
        if at is None:
            at = _anchor_at(i["sentence"], i.get("anchor", ""))
        rec = {
            "file": i["file"],
            "line": i["line"],
            "key": i["key"],
            "anchor": i.get("anchor", ""),
            "reason": i["reason"],
            "title": i.get("title", ""),
            "node": i.get("node"),
            "url": i.get("url") or "",
            "kind": "unknown",
            "match": "",  # how it is the authors' work (`same_work`)
            "at": at,  # words of the sentence before the written bracket
            "theirs": [],  # where the authors' brackets for that work stand
            "extra_author": False,
            "own": "",
        }
        if site is not None:
            hits = {k: m for k in site.keys if (m := same_work(work, gw[k]))}
            pair_hits |= {(n, k) for k in hits}
            if hits:
                rec["match"] = next(iter(hits.values()))
                rec["theirs"] = [b.at for b in site.brackets if set(b.keys) & set(hits)]
                spot = (
                    _map_at(at, i["sentence"], site.sentence)
                    if at is not None
                    else None
                )
                if spot is None or not site.brackets:
                    place_unknown += 1
                ok = spot is None or at_their_bracket(
                    spot, site.brackets, set(hits), clause_breaks(site.sentence)
                )
                rec["kind"] = "author" if ok else "author_other_place"
                at_sentence |= set(hits)
                if ok:
                    at_bracket |= set(hits)
            elif i.get("url"):
                rec["kind"] = "other"
            elif i.get("node"):
                want = gold.nodes(site.keys)
                rec["kind"] = (
                    classify(i["node"], [want], db) if db is not None else "other"
                )
            if i.get("url"):
                theirs = [gold.works[k].url for k in site.keys if gold.works[k].url]
                if hits:
                    pages["same_page"] += 1
                elif theirs:
                    pages["other_page"] += 1
                else:
                    pages["no_page_cited_there"] += 1
        else:
            rec["kind"] = "extra"
            rec["extra_author"] = any(same_work(work, w) for w in gw.values())
            text = (written or {}).get(i["file"])
            lead = _list_lead(text, int(i["line"])) if text else ""
            rec["own"] = own_content(i["sentence"], wsite.top if wsite else "", lead)
            split["authors_work"] += rec["extra_author"]
            if rec["own"]:
                split["own_content"] += 1
                split[rec["own"]] += 1
            if i.get("url"):
                pages["no_page_cited_there"] += 1
        kind = rec["kind"]
        g[kind] += 1
        citations.append(rec)
        if len(examples) < 40 and kind in ("author_other_place", "other", "co_cited"):
            examples.append(
                f"{LABELS[kind]} | {rec['anchor'][:40]} | {rec['title'][:70]}"
            )
        elif len(examples) < 40 and kind == "extra":
            tags = ["the authors' work"] * rec["extra_author"] + [rec["own"]] * bool(
                rec["own"]
            )
            examples.append(
                f"extra{' (' + ', '.join(tags) + ')' if tags else ''} | "
                f"{rec['anchor'][:40]} | {rec['title'][:70]}"
            )
    total = {k: sum(g[k] for g in groups.values()) for k in COLUMNS}
    # the rule's own check: how many of the authors' cited sentences it would call
    # the paper's own content (each one is a sentence of a kind they do cite)
    flagged = None
    if written:
        tops = {(s.file, s.line): s.top for s in gold.sites}
        flagged = 0
        for s in gold.sites:
            text = written.get(s.file)
            lead = _list_lead(text, s.line) if text else ""
            flagged += bool(own_content(s.sentence, tops[(s.file, s.line)], lead))
    return {
        "inserted": len(inserted),
        "groups": groups,
        "pages": pages,
        "total": total,
        "extra_split": split,
        "authors_sentences_called_own_content": flagged,
        "sites": len(gold.sites),
        "sites_not_prose": sum(1 for x in gold.sites if x.part),
        "sites_with_an_insert": len(site_of),
        "sites_with_brackets": sum(1 for x in gold.sites if x.brackets),
        "works": len(gold.works),
        "works_in_index": len(all_nodes),
        "works_reachable": len(reachable),
        "before": before,
        "works_with_a_web_address": sum(
            1 for w in gold.works.values() if not w.node and w.url
        ),
        "works_written_at_their_sentence": len(at_sentence),
        **pair_recall(gold, pair_hits),
        "stages": lost_stages(gold, spots, pair_hits, gw)
        if spots is not None
        else None,
        "works_written_at_their_bracket": len(at_bracket),
        "author_place_unknown": place_unknown,
        "left_for_the_author": len(result.get("skipped") or []),
        "not_placed": len(result.get("unplaced") or []),
        "cost": result.get("cost", ""),
        "examples": examples,
        "citations": citations,
    }


_NO_CITE_ARG = re.compile(
    r"^(?:ref|eqref|cref|Cref|autoref|pageref|nameref|label|cite[a-z]*|autocite"
    r"|includegraphics|url|href|input|include|begin|end|bibliography)$"
)


def _enclosing_command(text: str, at: int) -> str:
    """The command whose {...} argument encloses `at` (nearest one), or ""."""
    depth = 0
    i = at - 1
    lo = max(0, at - 2000)
    while i >= lo:
        c = text[i]
        if c == "}" and (i == 0 or text[i - 1] != "\\"):
            depth += 1
        elif c == "{" and (i == 0 or text[i - 1] != "\\"):
            if depth == 0:
                m = re.search(r"\\([A-Za-z]+)\*?(?:\[[^\]]*\])*\s*$", text[lo:i])
                return m.group(1) if m else ""
            depth -= 1
        i -= 1
    return ""


def spot_check(out: Path) -> dict:
    """Place a made-up key at several spots (start, middle, end, whole sentence) of
    every sentence a run would analyse, the way `citescout cite` does, and check
    each position. Free: no model call. Returns counts and the failures."""
    from citescout.place import (
        DocIndex,
        apply_edits,
        cite_edit,
        locate,
        mask_dead_text,
        spot_point,
        tokenize,
    )
    from citescout.scan import MIN_WORDS, is_closing_section

    files = read_project(out)
    main = find_main_tex(files)
    flat, lmap = flatten_map(files, main)
    raw: dict[str, str] = {}
    index: dict[str, DocIndex] = {}
    counts = {"sentences": 0, "found": 0, "approximate": 0, "spots": 0, "spots_ok": 0}
    problems: list[str] = []
    for s in all_sentences(flat):
        if s.abstract or s.part or is_closing_section(s.top) or s.keys:
            continue
        if len(s.text.split()) < MIN_WORDS:
            continue
        f, ln = lmap[s.line - 1] if 0 < s.line <= len(lmap) else (main, s.line)
        if f not in raw:
            raw[f] = (out / f).read_bytes().decode("utf-8")
            index[f] = DocIndex(mask_dead_text(raw[f]))
        text, idx = raw[f], index[f]
        counts["sentences"] += 1
        got = locate(idx, s.text, ln)
        where = f"{f}:{ln}"
        if got is None:
            problems.append(f"{where}: sentence not found: {s.text[:70]}")
            continue
        span, approx = got
        counts["found"] += 1
        counts["approximate"] += approx
        if abs(text.count("\n", 0, span.start) + 1 - ln) > 3:
            problems.append(f"{where}: found far from its line: {s.text[:60]}")
            continue
        toks = tokenize(s.text, comments=False)
        if not toks:
            continue
        mid = len(toks) // 2
        spots = {
            "start": (toks[0].start, toks[min(1, len(toks) - 1)].end),
            "middle": (toks[max(mid - 1, 0)].start, toks[mid].end),
            "end": (toks[-1].start, toks[-1].end),
            "whole": (0, len(s.text)),
        }
        for name, spot in spots.items():
            counts["spots"] += 1
            at = spot_point(idx.text, span, s.text, spot)
            edit = cite_edit(text, at, "KEY")
            bad = []
            if edit is None:
                bad.append("no edit")
            else:
                p = edit.start
                if not span.start <= p <= span.end:
                    bad.append("outside the sentence")
                if p > 0 and idx.text[p - 1] != text[p - 1]:
                    bad.append("inside a comment or a disabled block")
                if _in_comment(text, p):
                    bad.append("inside a comment")
                if _in_math(idx.text, p):
                    bad.append("inside math")
                cmd = _enclosing_command(idx.text, p)
                if cmd and _NO_CITE_ARG.match(cmd):
                    bad.append(f"inside the argument of \\{cmd}")
                if strip_cites(apply_edits(text, [edit])) != text:
                    bad.append("removing the cite does not give the file back")
            if bad:
                problems.append(f"{where} [{name}]: {', '.join(bad)}: {s.text[:60]}")
            else:
                counts["spots_ok"] += 1
    return {**counts, "problems": problems}
