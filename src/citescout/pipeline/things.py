"""Thing resolver and document choice for named slots.

`resolve_thing` identifies what a sentence names (a system, a term, "Smith et al.")
in the local index; `choose_document` then picks which document of it to cite.
Every paper returned has passed the Toolbox's exclusion, scope and filter checks
(`lookup_name`, `fetch_nodes`, `search_index`); the optional `before` cutoff is
applied again here. Nothing from an LLM is returned except as a search key.
"""

from __future__ import annotations

import asyncio
import math
import re
import sqlite3
import unicodedata
from datetime import date
from typing import TYPE_CHECKING, NamedTuple, Protocol

from pydantic import BaseModel

from citescout.index.authors import surname_key
from citescout.index.match import is_preprint
from citescout.llm import LLM, is_fatal_llm_error
from citescout.models import Paper
from citescout.names import compact, compact_run
from citescout.pipeline.bibtex import (
    clean_page_url,
    not_an_origin,
    page_bibtex,
    page_title,
    url_names,
    valid_page_url,
    versions_of_one_work,
)
from citescout.pipeline.local import same_work
from citescout.slot_models import CiteSlot, PageSuggestion, unnamed_role_slot

if TYPE_CHECKING:
    from citescout.agent.tools import Candidate, Toolbox

_STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "the",
        "to",
        "with",
        "we",
        "our",
        "that",
        "this",
        "its",
        "their",
        "via",
        "using",
        "use",
        "supports",
        "support",
    ]
)
AUTHOR_K = 20  # papers taken from the author-surname table
_WORD = re.compile(r"[^\W_]+")
MAX_AUTHOR_GROUPS = 3

# Ranking of candidate works for a name (what INTRODUCES or DEFINES it).
W_TITLE_HEAD = 3.0  # strong: the name is the title's head ("Ceph: ...")
W_TITLE_CONTAINS = 1.5  # medium: the name elsewhere in the title
W_ABSTRACT_INTRO = 3.0  # strong: "we present X", "X, a ...", "called X"
W_ABSTRACT_MENTION = 0.5  # weak, never enough alone
W_CITED_BY_STRONG = 3.0  # strong: >= CITED_BY_MIN other candidates cite it
W_CITED_BY_EACH = 0.5  # below that, per citing candidate
W_CONTEXT_SHARE = 6.0  # times the share of context-index citations (strongest)
W_CONTEXT_WEAK = 1.0  # times the share of fallback-key context rows (never strong)
W_INFIELD = 1.0  # times log10(1 + in-field citations): a soft preference
W_LLM = 2.5  # medium-strong: a verified LLM proposal
CITED_BY_MIN = 2
CITED_SHARE_TIER = 0.3  # cited by this share of the other candidates (and >= 3)
W_CITED_SHARE = 3.0
ACRONYM_CITED_BY = 3  # a title acronym counts as a title head with this many
GRAPH_MIN_CITING = 3  # graph originator: cited by this many name-hit papers ...
GRAPH_MIN_SHARE = 0.3  # ... and by this share of them
SAME_HEAD_RELATED = 0.12  # word overlap (Jaccard) of two same-head works
SANITY_MIN_WORDS = 3  # content words of the sentence for the "different thing" note
CONTEXT_STRONG_SHARE = 0.3
MAX_ASPECT_DOCS = 10  # aspect documents examined (one neighbours query each)
ASPECT_RATIO = 2.0  # sentence overlap with the aspect document vs the introducer
ASPECT_MIN_WORDS = 3  # content words the aspect document must share
CLEAR_LEAD = 1.5  # top score / second score for a clear winner
OVERLAP_RATIO = 1.5  # property+sentence word overlap needed to break a clash
OVERLAP_MIN_WORDS = 2
LOOKUP_K = 30  # name-matching candidates examined
MAX_GRAPH_CANDIDATES = 5
REFS_K = 500  # references read per candidate for the cited-by count


class CitedFor(NamedTuple):
    """One work the citation-context index says is cited for a name."""

    node: str | None  # index node ("p:123", "x:W...") when resolved
    raw_reference: str
    url: str | None
    is_page: bool
    count: int
    # reached only through a fallback key (a longer stored name's last token, or a
    # truncated query): weak evidence, never strong and never identity by itself
    fallback: bool = False


CITED_LIKE_K = 20  # works taken from the context search
CITED_LIKE_CONTEXTS = 200  # contexts read per query


class CitedLike(NamedTuple):
    """One work cited in contexts that read like a query sentence."""

    node: str  # index node ("p:123")
    contexts: int  # distinct citing papers
    score: float  # sum of -bm25 over the best context of each citing paper
    example: str  # the best-matching anchor


class ContextIndex(Protocol):
    def works_cited_for(
        self,
        name: str,
        *,
        before: date | None = None,
        exclude: frozenset[str] = frozenset(),
        exclude_keys: frozenset[str] = frozenset(),
    ) -> list[CitedFor]: ...

    def names_for(
        self,
        node: str,
        *,
        before: date | None = None,
        exclude: frozenset[str] = frozenset(),
        exclude_keys: frozenset[str] = frozenset(),
    ) -> list[str]: ...

    def works_cited_like(
        self,
        text: str,
        *,
        before: date | None = None,
        exclude: frozenset[str] = frozenset(),
        exclude_keys: frozenset[str] = frozenset(),
        k: int = CITED_LIKE_K,
    ) -> list[CitedLike]: ...


class EmptyContextIndex:
    def works_cited_for(
        self,
        name: str,
        *,
        before: date | None = None,
        exclude: frozenset[str] = frozenset(),
        exclude_keys: frozenset[str] = frozenset(),
    ) -> list[CitedFor]:
        return []

    def works_cited_like(
        self,
        text: str,
        *,
        before: date | None = None,
        exclude: frozenset[str] = frozenset(),
        exclude_keys: frozenset[str] = frozenset(),
        k: int = CITED_LIKE_K,
    ) -> list[CitedLike]:
        return []

    def names_for(
        self,
        node: str,
        *,
        before: date | None = None,
        exclude: frozenset[str] = frozenset(),
        exclude_keys: frozenset[str] = frozenset(),
    ) -> list[str]:
        return []


class ThingGroup(BaseModel):
    papers: list[Paper]  # versions of one work, earliest peer-reviewed first
    nodes: list[str] = []  # index node of each paper (parallel to `papers`)
    pages: list[PageSuggestion] = []
    agreement: int  # number of sources that proposed it
    sources: list[str]
    # times the context index saw each node cited for the thing
    cited_counts: dict[str, int] = {}
    # the winning group only: later papers ABOUT the thing (name in the title, citing
    # this group), for `choose_document`; the thing's name as the slot gives it
    aspects: list[ThingGroup] = []
    thing: str = ""


class ThingResolution(BaseModel):
    groups: list[ThingGroup]  # best first; two when ambiguous
    notes: list[str] = []


class DocChoice(BaseModel):
    papers: list[Paper]  # first = recommended
    pages: list[PageSuggestion]
    prefer_page: bool
    note: str = ""


class _Title(BaseModel):
    title: str
    year: int | None = None


class _Titles(BaseModel):
    titles: list[_Title] = []


_PROPOSE_SYSTEM = (
    "You name published works. Return JSON {titles: [{title, year}]}. "
    "Only real works; never invent a title."
)


# --- helpers -----------------------------------------------------------------


def _tokens(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def _fold(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)
    )


def _slot_surnames(thing: str) -> list[str]:
    """Surnames named by "Gray et al.", "Gray and Reuter", "Gray, Reuter"."""
    text = re.sub(r"\bet\.?\s*al\.?", " ", thing, flags=re.IGNORECASE)
    out: list[str] = []
    for part in re.split(r",|&|\band\b", text):
        toks = [t for t in _WORD.findall(_fold(part)) if len(t) >= 2]
        if toks:
            out.append(toks[-1].lower())
    return list(dict.fromkeys(out))


def _author_surname(author: str) -> str:
    return surname_key(author)  # one normalisation, shared with the author index


def _has_surnames(p: Paper, surnames: list[str]) -> bool:
    have = {_author_surname(a) for a in p.authors}
    return bool(surnames) and all(s in have for s in surnames)


def _before_ok(p: Paper, before: date | None) -> bool:
    if before is None:
        return True
    if p.publication_date is not None:
        return p.publication_date < before
    return p.year is not None and p.year < before.year


def _stem(t: str) -> str:
    return t[:6]


def _prop_score(p: Paper, prop: str) -> float:
    want = {_stem(t) for t in _tokens(prop) if t not in _STOP and len(t) > 2}
    if not want:
        return 0.0
    have = {_stem(t) for t in _tokens(f"{p.title} {p.abstract or ''}")}
    return len(want & have) / len(want)


def _peer_rank(p: Paper) -> int:
    if is_preprint(p):
        return 2
    return 0 if p.venue_kind in ("conference", "journal") else 1


def _version_order(p: Paper) -> tuple:
    return (_peer_rank(p), p.year if p.year is not None else 9999, p.title)


def _contains_run(hay: list[str], needle: list[str]) -> bool:
    n = len(needle)
    return n > 0 and any(hay[i : i + n] == needle for i in range(len(hay) - n + 1))


def _name_rx(thing: str) -> re.Pattern:
    """The name as a whole word (not part of a hyphenated compound like Kafka-Thor)."""
    words = r"[\W_]+".join(map(re.escape, _tokens(thing))) or r"(?!)"
    return re.compile(rf"(?<![\w-]){words}(?![\w-])", re.IGNORECASE)


def _plural_forms(tok: str) -> set[str]:
    """`tok` and its variants by one trailing "s" / "es" (added or removed)."""
    forms = {tok, tok + "s", tok + "es"}
    if tok.endswith("es") and len(tok) > 3:
        forms.add(tok[:-2])
    if tok.endswith("s") and len(tok) > 2:
        forms.add(tok[:-1])
    return forms


def _same_tokens(a: list[str], b: list[str]) -> bool:
    """Equal token lists; the last token may differ by a trailing s/es only."""
    return (
        bool(a)
        and len(a) == len(b)
        and a[:-1] == b[:-1]
        and b[-1] in _plural_forms(a[-1])
    )


def _title_rx(thing: str) -> re.Pattern:
    """`_name_rx` with the last token tolerant of a trailing s/es (titles only)."""
    toks = _tokens(thing)
    if not toks:
        return _name_rx(thing)
    last = "|".join(sorted(map(re.escape, _plural_forms(toks[-1])), key=len))
    words = r"[\W_]+".join([*map(re.escape, toks[:-1]), f"(?:{last})"])
    return re.compile(rf"(?<![\w-]){words}(?![\w-])", re.IGNORECASE)


def _in_title(thing: str, p: Paper) -> bool:
    return bool(_title_rx(thing).search(p.title)) or compact_run(thing, p.title)


_ACRONYM_SKIP = frozenset(["of", "the", "a", "an", "for", "and", "in", "on"])


def title_acronym_matches(name: str, title: str) -> bool:
    """The initials of the title's content words (before any ":"), or of a prefix
    of them, spell `name` (at least 3 letters, any case): PBFT <- "Practical
    Byzantine Fault Tolerance" and "Practical Byzantine Fault Tolerance and
    Proactive Recovery"; of/the/a/an/for/and/in/on skipped. Never a subsequence."""
    want = "".join(_tokens(name))
    if len(want) < 3:
        return False
    head = _HEAD_SPLIT.split(title, 1)[0]
    initials = "".join(t[0] for t in _tokens(head) if t not in _ACRONYM_SKIP)
    return initials.startswith(want)


_HEAD_SPLIT = re.compile(r":| - | \u2014 ")


def _title_head(thing: str, p: Paper) -> bool:
    """The text before the first colon or dash equals the name (a trailing s/es
    on its last token is tolerated, both ways)."""
    name = _tokens(thing)
    head = _HEAD_SPLIT.split(p.title, 1)[0]
    return bool(name) and (
        _same_tokens(name, _tokens(head)) or (compact(head) == compact(thing) != "")
    )


def _intro_patterns(thing: str) -> list[re.Pattern]:
    n = _name_rx(thing).pattern
    verbs = r"(?:present|introduce|propose|describe|design|develop)s?"
    start = r"(?:^|[.!?]\s+)"
    return [
        re.compile(
            rf"\b(?:we|this\s+(?:paper|work))\s+{verbs}\b(?:\s+\w+){{0,2}}\s+{n}",
            re.IGNORECASE,
        ),
        re.compile(rf"{start}{n}\s+is\s+an?\b", re.IGNORECASE),
        re.compile(rf"{start}{n},\s+an?\b[^.]*?,\s+is\b", re.IGNORECASE),
    ]


def _abstract_signal(thing: str, p: Paper) -> str:
    """ "intro" (subject-position introduction), "mention" (other occurrence) or ""."""
    ab = p.abstract or ""
    if not ab or not _tokens(thing):
        return ""
    if any(rx.search(ab) for rx in _intro_patterns(thing)):
        return "intro"
    return "mention" if _name_rx(thing).search(ab) else ""


class _Entry:
    def __init__(
        self, node: str, paper: Paper, source: str, count: int = 0, weak: int = 0
    ) -> None:
        self.node = node
        self.paper = paper
        self.sources = [source]
        self.count = count  # context rows under the name's own key
        self.weak = weak  # context rows reached only through a fallback key


class _Cluster:
    """Entries of one work (its versions) with the evidence that it defines the name."""

    def __init__(self, entries: list[_Entry]) -> None:
        self.entries = sorted(entries, key=lambda e: _version_order(e.paper))
        self.cited_by = 0
        self.cited_share = 0.0
        self.share = 0.0
        self.weak_share = 0.0
        self.infield = 0
        self.score = 0.0
        self.strong = False
        self.tier = 9
        self.cites: set[int] = set()  # indexes of the clusters this one cites

    @property
    def nodes(self) -> list[str]:
        return [e.node for e in self.entries]

    @property
    def papers(self) -> list[Paper]:
        return [e.paper for e in self.entries]

    @property
    def sources(self) -> list[str]:
        order = {"context": 0, "name": 1, "authors": 2, "graph": 3, "llm": 4}
        return sorted(  # an unknown label sorts last instead of failing
            {s for e in self.entries for s in e.sources},
            key=lambda s: (order.get(s, len(order)), s),
        )

    @property
    def first_year(self) -> int:
        return min((p.year for p in self.papers if p.year is not None), default=9999)

    def group(self) -> ThingGroup:
        return ThingGroup(
            papers=self.papers,
            nodes=self.nodes,
            agreement=len(self.sources),
            sources=self.sources,
            cited_counts={e.node: e.count for e in self.entries if e.count},
        )

    def text(self) -> str:
        return " ".join(f"{p.title} {p.abstract or ''}" for p in self.papers)


def _score(c: _Cluster, thing: str) -> None:
    score = 0.0
    strong = False
    head = any(_title_head(thing, p) for p in c.papers)
    acro = any(title_acronym_matches(thing, p.title) for p in c.papers)
    contains = any(_in_title(thing, p) for p in c.papers)
    sigs = {_abstract_signal(thing, p) for p in c.papers}
    if acro and c.cited_by >= ACRONYM_CITED_BY:
        head = True  # acronym of the title, backed by the other candidates' citations
    if head:
        score += W_TITLE_HEAD
        strong = True
    elif contains or acro:
        score += W_TITLE_CONTAINS
    if "intro" in sigs:
        score += W_ABSTRACT_INTRO
        strong = True
    elif "mention" in sigs:
        score += W_ABSTRACT_MENTION
    # a bare abstract mention is not evidence that the work defines the name
    name_evidence = head or contains or acro or "intro" in sigs
    # citations from other candidates find an originator whose title lacks the name,
    # but only count as strong with some evidence of the name in its title/abstract
    if c.cited_by >= CITED_BY_MIN and name_evidence:
        score += W_CITED_BY_STRONG
        strong = True
    else:
        score += W_CITED_BY_EACH * c.cited_by
    big_share = (
        name_evidence
        and c.cited_by >= ACRONYM_CITED_BY
        and c.cited_share >= CITED_SHARE_TIER
    )
    if big_share:
        score += W_CITED_SHARE
    score += W_INFIELD * math.log10(1 + c.infield)
    score += W_CONTEXT_SHARE * c.share
    score += W_CONTEXT_WEAK * c.weak_share  # fallback rows: never strong
    strong = strong or c.share >= CONTEXT_STRONG_SHARE
    if "llm" in c.sources:
        score += W_LLM
        strong = True
    c.score, c.strong = score, strong
    # evidence tier: context/LLM, then a title head, then an abstract intro, then
    # citations from other candidates alone
    if c.share >= CONTEXT_STRONG_SHARE or "llm" in c.sources:
        c.tier = 0
    elif head or big_share:
        c.tier = 1
    elif "intro" in sigs:
        c.tier = 2
    else:
        c.tier = 3


def _content_stems(text: str, exclude: set[str]) -> set[str]:
    return {
        _stem(t)
        for t in _tokens(text)
        if t not in _STOP and t not in exclude and len(t) > 2
    }


def _overlap(c: _Cluster, want: set[str]) -> int:
    return len(want & _content_stems(c.text(), set()))


def _page(row: CitedFor, thing: str) -> PageSuggestion | None:
    """The page an earlier paper's reference list cites for the thing: its address
    cleaned (`clean_page_url`), its title taken from the reference string
    (`page_title`). None for an invalid address and for an encyclopedia (Wikipedia
    is where a technique is described, not where it comes from)."""
    url = clean_page_url(row.url or "")
    if not valid_page_url(url) or not_an_origin(url):
        return None
    title = page_title((row.raw_reference or "").strip().split("\n")[0], thing) or url
    slug = "".join(_tokens(thing))[:20] or "page"
    return PageSuggestion(
        title=title,
        url=url,
        raw_reference=row.raw_reference,
        times_cited=row.count,
        bibtex=page_bibtex(title, url, f"{slug}page"),
        # taken from other papers' reference lists: written without the author
        # looking only when the address itself names the thing
        verified=url_names(thing, url),
    )


# --- resolver -----------------------------------------------------------------


async def _author_table_hits(surnames: list[str], tools: Toolbox) -> list[Candidate]:
    """Papers having all `surnames` per the author-surname table (none without it);
    fetched like any proposed node, so exclusions, scope and filters apply."""
    idx = tools.index
    assert idx is not None
    try:
        hits = await asyncio.to_thread(
            idx.by_authors,
            surnames,
            AUTHOR_K,
            tools.extra_tiers,
            tools.filters,
            exclude=tools.exclude,
        )
        if not hits:
            return []
        return (await tools.fetch_nodes([h.node for h in hits], via="name")).candidates
    except sqlite3.Error:
        return []


async def resolve_thing(
    slot: CiteSlot,
    sentence: str,
    tools: Toolbox,
    llm: LLM | None,
    ctxindex: ContextIndex,
    *,
    before: date | None = None,
) -> ThingResolution:
    if slot.attaches_to == "described_work":
        return ThingResolution(
            groups=[], notes=["described work: not a name, use the open search"]
        )
    thing = (slot.thing or slot.anchor_text).strip()
    if not thing or unnamed_role_slot(slot, sentence):
        return ThingResolution(groups=[], notes=["slot names no thing"])
    authors = slot.attaches_to == "authors"
    surnames = _slot_surnames(thing) if authors else []
    notes: list[str] = []
    entries: dict[str, _Entry] = {}
    pages: dict[str, PageSuggestion] = {}

    def keep(
        cands: list[Candidate],
        source: str,
        counts: dict[str, int] | None = None,
        weak: dict[str, int] | None = None,
    ):
        for c in cands:
            if c.node in tools.exclude or not _before_ok(c.paper, before):
                continue
            if authors and not _has_surnames(c.paper, surnames):
                continue
            n, w = (counts or {}).get(c.node, 0), (weak or {}).get(c.node, 0)
            e = entries.get(c.node)
            if e is None:
                entries[c.node] = _Entry(c.node, c.paper, source, n, w)
            else:
                if source not in e.sources:
                    e.sources.append(source)
                e.count += n
                e.weak += w

    # 1. context index
    try:
        rows = await asyncio.to_thread(
            lambda: ctxindex.works_cited_for(
                thing,
                before=before,
                exclude=tools.exclude,
                exclude_keys=tools.exclude_keys,
            )
        )
    except Exception as e:  # noqa: BLE001 - the context index is optional
        rows = []
        notes.append(f"context index failed: {e!r}")
    counts: dict[str, int] = {}  # rows under the name's own key
    weak: dict[str, int] = {}  # rows reached only through a fallback key
    for row in rows:
        if row.fallback:
            if row.node and not row.is_page:  # a candidate, never strong evidence
                weak[row.node] = weak.get(row.node, 0) + row.count
            continue
        if row.is_page:
            pg = _page(row, thing)
            if pg is not None:
                old = pages.get(pg.url)
                if old is None:
                    pages[pg.url] = pg
                else:
                    old.times_cited += pg.times_cited
        elif row.node:
            counts[row.node] = counts.get(row.node, 0) + row.count
    if counts or weak:
        nodes = list(dict.fromkeys([*counts, *weak]))
        got = (await tools.fetch_nodes(nodes, via="context")).candidates
        keep(got, "context", counts, weak)

    # 2. the index itself
    refs: dict[str, set[str]] = {}
    if not authors:
        found = await tools.lookup_name(thing, k=LOOKUP_K, cites_before=before)
        keep(found.candidates, "name")
        # 2b. an originator whose title and abstract lack the name is cited by many
        # of the papers that carry it
        hit_nodes = [n for n, e in entries.items() if "name" in e.sources]
        found = await _graph_originators(hit_nodes, entries, tools, refs)
        if found:
            keep((await tools.fetch_nodes(found, via="graph")).candidates, "graph")
    else:
        if surnames and tools.index is not None:
            keep(await _author_table_hits(surnames, tools), "authors")
        if slot.property.strip():
            keep((await tools.search_index(slot.property, k=40)).candidates, "name")

    # 3. one LLM proposal (at most one per slot) when the context index has no row
    # under the name's own key (fallback rows do not count)
    if llm is not None and tools.index is not None and not counts:
        keep(await _llm_candidates(thing, sentence, tools, llm, notes), "llm")

    clusters = _cluster(list(entries.values()))
    page_list = list(pages.values())
    if authors:
        if before is not None:  # citation counts as of the cutoff
            await _infield_before(clusters, tools, before)
        return _finish_authors(clusters, page_list, slot, notes, before)

    await _annotate(clusters, tools, refs, before)
    for c in clusters:
        _score(c, thing)
    chosen = _pick(clusters, thing, slot, sentence, notes)
    groups = [c.group() for c in chosen]
    if chosen and slot.role != "credit":
        aspects = await _aspect_documents(chosen[0], clusters, thing, tools, refs)
        groups[0] = groups[0].model_copy(
            update={"aspects": [c.group() for c in aspects], "thing": thing}
        )
    if page_list:
        if groups:
            groups = [g.model_copy(update={"pages": page_list}) for g in groups]
        else:
            groups = [
                ThingGroup(papers=[], pages=page_list, agreement=1, sources=["context"])
            ]
    return ThingResolution(groups=groups, notes=notes)


async def _aspect_documents(
    winner: _Cluster,
    clusters: list[_Cluster],
    thing: str,
    tools: Toolbox,
    refs: dict[str, set[str]],
) -> list[_Cluster]:
    """Other name-hit papers (already vetted by the toolbox, so exclusion, scope and
    the cutoff hold) with the name in the title that cite the winning work and are
    not earlier than it: later papers ABOUT the thing. At most MAX_ASPECT_DOCS are
    examined, each with at most one neighbours query (`refs` caches reads)."""
    if tools.index is None:
        return []
    cands = [
        c
        for c in clusters
        if c is not winner
        and any("name" in e.sources for e in c.entries)
        and any(_in_title(thing, p) for p in c.papers)
        and c.first_year >= winner.first_year
    ]
    cands.sort(key=lambda c: (-c.infield, c.first_year, c.papers[0].title))
    cands = cands[:MAX_ASPECT_DOCS]
    target = set(winner.nodes)

    def read() -> list[_Cluster]:
        out = []
        for c in cands:
            first = next((n for n in c.nodes if n.startswith("p:")), None)
            if first is None:
                continue
            _read_refs(tools, [first], refs)  # one query, cached
            if refs.get(first, set()) & target:
                out.append(c)
        return out

    return await asyncio.to_thread(read)


async def _llm_candidates(
    thing: str, sentence: str, tools: Toolbox, llm: LLM, notes: list[str]
) -> list[Candidate]:
    idx = tools.index
    assert idx is not None
    user = (
        f"Which published work or project page introduced or defines {thing} as used "
        f"in: {sentence}? Give up to 3 titles with year."
    )
    try:
        out = await llm.complete_json(_PROPOSE_SYSTEM, user, _Titles)
    except Exception as e:  # transient LLM failures never raise
        if is_fatal_llm_error(e):  # bad key, no balance...: the caller must see it
            raise
        notes.append(f"proposal failed: {e!r}")
        return []
    nodes: list[str] = []
    for t in out.titles[:3]:
        m = await asyncio.to_thread(
            idx.match_searchable, t.title, t.year, [], tools.extra_tiers
        )
        if m != "unverified" and m is not None and m.node and m.node not in nodes:
            nodes.append(m.node)
    if not nodes:
        return []
    return (await tools.fetch_nodes(nodes, via="suggest")).candidates


def _same_work(a: Paper, b: Paper) -> bool:
    """Two records of one work: the same title within a year (`same_work`), or two
    versions (`versions_of_one_work`: "Neural Network" at NeurIPS and "Neural
    Networks" on arXiv, a conference paper and its journal version)."""
    return same_work(a, b) or versions_of_one_work(a, b)


def _cluster(entries: list[_Entry]) -> list[_Cluster]:
    groups: list[list[_Entry]] = []
    for e in entries:
        for g in groups:
            if any(_same_work(e.paper, o.paper) for o in g):
                g.append(e)
                break
        else:
            groups.append([e])
    return [_Cluster(g) for g in groups]


def _read_refs(tools: Toolbox, nodes: list[str], refs: dict[str, set[str]]) -> None:
    """Fill `refs` with the references (index nodes) of each p: node (cached)."""
    idx = tools.index
    assert idx is not None
    for n in nodes:
        if n not in refs and n.startswith("p:"):
            refs[n] = set(
                idx.neighbors(n, "refs", REFS_K, extra_tiers=tools.extra_tiers)
            )


async def _graph_originators(
    hit_nodes: list[str],
    entries: dict[str, _Entry],
    tools: Toolbox,
    refs: dict[str, set[str]],
) -> list[str]:
    """Works cited by at least GRAPH_MIN_CITING and GRAPH_MIN_SHARE of the name-hit
    papers that are not name hits themselves (to be fetched through the toolbox)."""
    hits = [n for n in hit_nodes if n.startswith("p:")]
    if tools.index is None or len(hits) < GRAPH_MIN_CITING:
        return []
    await asyncio.to_thread(_read_refs, tools, hits, refs)
    tally: dict[str, int] = {}
    for n in hits:
        for r in refs.get(n, ()):
            tally[r] = tally.get(r, 0) + 1
    with_refs = sum(1 for n in hits if refs.get(n))  # hits whose references we know
    need = max(GRAPH_MIN_CITING, GRAPH_MIN_SHARE * with_refs)
    ranked = sorted(
        (r for r, t in tally.items() if t >= need and r not in entries),
        key=lambda r: (-tally[r], r),
    )
    return ranked[:MAX_GRAPH_CANDIDATES]


async def _infield_before(
    clusters: list[_Cluster], tools: Toolbox, before: date
) -> None:
    """`c.infield` as of `before`: distinct index papers published before the
    cutoff that cite the cluster (`LocalIndex.in_field_before`), the excluded
    nodes never counted — the evaluation rule of the existing pipeline."""
    idx = tools.index
    if idx is None:
        return
    nodes = [n for c in clusters for n in c.nodes]
    counts = await asyncio.to_thread(idx.in_field_before, nodes, before, tools.exclude)
    for c in clusters:
        c.infield = max((counts.get(n, 0) for n in c.nodes), default=0)


async def _annotate(
    clusters: list[_Cluster],
    tools: Toolbox,
    refs: dict[str, set[str]],
    before: date | None = None,
) -> None:
    """Context share, in-field citations, and how many OTHER candidates cite each
    cluster (reading the citation graph; candidates are already vetted). With
    `before`, the in-field citations are counted as of that date (no later paper
    informs the ranking, the score bonus or the tie-break)."""
    total = sum(e.count + e.weak for c in clusters for e in c.entries)
    for c in clusters:
        c.share = sum(e.count for e in c.entries) / total if total else 0.0
        c.weak_share = sum(e.weak for e in c.entries) / total if total else 0.0
    idx = tools.index
    if idx is None:
        return
    top = clusters[: LOOKUP_K + MAX_GRAPH_CANDIDATES]

    def read() -> None:
        assert idx is not None
        for c in top:
            if len(clusters) > 1:
                _read_refs(tools, c.nodes, refs)
            if before is None:
                c.infield = max((idx.scores(n)[0] for n in c.nodes), default=0)
        for j, cj in enumerate(top):
            nodes = set(cj.nodes)
            for i, ci in enumerate(top):
                if i != j and any(refs.get(n, set()) & nodes for n in ci.nodes):
                    cj.cited_by += 1
                    ci.cites.add(j)
        for cj in top:
            cj.cited_share = cj.cited_by / max(1, len(top) - 1)

    await asyncio.to_thread(read)
    if before is not None:
        await _infield_before(top, tools, before)


def _related(a: _Cluster, b: _Cluster, thing: str) -> bool:
    """Do two works read as one project (shared vocabulary beyond the name)?"""
    name = set(_tokens(thing))
    sa, sb = _content_stems(a.text(), name), _content_stems(b.text(), name)
    return bool(sa and sb) and len(sa & sb) / len(sa | sb) >= SAME_HEAD_RELATED


def _merge(a: _Cluster, b: _Cluster) -> _Cluster:
    return _Cluster(a.entries + b.entries)


def _pick(
    clusters: list[_Cluster],
    thing: str,
    slot: CiteSlot,
    sentence: str,
    notes: list[str],
) -> list[_Cluster]:
    strong = [c for c in clusters if c.strong]
    if not strong:
        notes.append(
            f"no work introducing {thing!r} found in the index; "
            "it may be software or outside the index"
        )
        return []
    strong.sort(key=lambda c: (c.tier, -c.score, c.first_year, -c.infield))
    want = _content_stems(f"{slot.property} {sentence}", set(_tokens(thing)))
    chosen = _decide(strong, clusters, thing, want, notes)
    if (
        len(chosen) == 1
        and len(want) >= SANITY_MIN_WORDS
        and _overlap(chosen[0], want) == 0
    ):
        notes.append(f"check: the sentence may mean a different {thing!r}")
    return chosen


def _decide(
    strong: list[_Cluster],
    clusters: list[_Cluster],
    thing: str,
    want: set[str],
    notes: list[str],
) -> list[_Cluster]:
    if len(strong) == 1:
        return strong[:1]
    # the sentence's own words point at some of the top-tier candidates
    pool = [c for c in strong[:10] if c.tier == strong[0].tier]
    ov = [_overlap(c, want) for c in pool]
    best = max(ov)
    if best >= OVERLAP_MIN_WORDS:
        keep = [
            c
            for c, o in zip(pool, ov, strict=True)
            if o >= max(OVERLAP_MIN_WORDS, best / OVERLAP_RATIO)
        ]
        if len(keep) < len(pool):
            strong = keep + [c for c in strong if c not in pool]
            if len(keep) == 1:
                return keep
            if len(keep) > 1:
                strong = keep
    top, nxt = strong[0], strong[1]
    ti, ni = clusters.index(top), clusters.index(nxt)
    if ni in top.cites:  # the top work cites the second: the cited one defines
        return [nxt]
    if ti in nxt.cites:
        return [top]
    heads = [_title_head(thing, c.papers[0]) for c in (top, nxt)]
    if all(heads) and _related(top, nxt, thing):  # one project's papers
        early, late = sorted((top, nxt), key=lambda c: _version_order(c.papers[0]))
        return [_merge(early, late)]
    if top.tier < nxt.tier or top.score >= CLEAR_LEAD * nxt.score:
        return [top]
    notes.append(f"ambiguous: {thing!r} names two different works; both are listed")
    return [top, nxt]


def _finish_authors(
    clusters: list[_Cluster],
    pages: list[PageSuggestion],
    slot: CiteSlot,
    notes: list[str],
    before: date | None = None,
) -> ThingResolution:
    """Up to MAX_AUTHOR_GROUPS works by the named authors. With `before`, the
    record's whole-time citation count is not used: in-field citations as of the
    cutoff (`c.infield`), then the earliest work, break ties."""
    prop = slot.property

    def rank(c: _Cluster) -> tuple:
        cites = (
            -c.infield
            if before is not None
            else -max((p.citation_count or 0 for p in c.papers), default=0)
        )
        return (
            -len(c.sources),
            -max((_prop_score(p, prop) for p in c.papers), default=0.0),
            -sum(e.count for e in c.entries),
            cites,
            *((c.first_year,) if before is not None else ()),
        )

    clusters = sorted(clusters, key=rank)[:MAX_AUTHOR_GROUPS]
    if prop.strip() and len(clusters) > 1:
        scores = [
            max((_prop_score(p, prop) for p in c.papers), default=0.0) for c in clusters
        ]
        if scores[0] == 0:  # the best one shares no content word with the sentence
            notes.append(
                "check: several works by these authors; none matches what the sentence says"
            )
        elif (best := sorted(scores, reverse=True))[0] == best[1]:
            notes.append(
                "check: several works by these authors match the sentence equally"
            )
    if not prop.strip():
        notes.append(
            "only author names given: up to three candidate works, the author must pick"
        )
    groups = [c.group() for c in clusters]
    if pages:
        groups = [g.model_copy(update={"pages": pages}) for g in groups] or [
            ThingGroup(papers=[], pages=pages, agreement=1, sources=["context"])
        ]
    return ThingResolution(groups=groups, notes=notes)


# --- document choice --------------------------------------------------------


def _group_stems(group: ThingGroup) -> set[str]:
    text = " ".join(f"{p.title} {p.abstract or ''}" for p in group.papers)
    return _content_stems(text, set())


def _aspect_choice(
    group: ThingGroup, slot: CiteSlot, sentence: str
) -> ThingGroup | None:
    """The aspect document the sentence is clearly about, if any: it shares at least
    ASPECT_MIN_WORDS content words of the slot's property + sentence and at least
    ASPECT_RATIO times as many as the introducer. Never for role credit or background."""
    # credit and background mentions ("X is the classic protocol for ...") cite the work
    # that introduced X; only a use / compare / support of one aspect may prefer a later paper
    if not group.aspects or slot.role in ("credit", "background"):
        return None
    want = _content_stems(
        f"{slot.property} {sentence}", set(_tokens(group.thing or slot.thing))
    )
    base = len(want & _group_stems(group))
    scored = [(len(want & _group_stems(a)), a) for a in group.aspects]
    best_n, best = max(scored, key=lambda x: x[0], default=(0, None))
    if (
        best is not None
        and best_n >= ASPECT_MIN_WORDS
        and best_n >= ASPECT_RATIO * base
    ):
        return best
    return None


def choose_document(group: ThingGroup, slot: CiteSlot, sentence: str = "") -> DocChoice:
    """Which document of the thing to cite.

    use / baseline: the version most cited for the name in the context index
    (fallback: earliest peer-reviewed), and the page when it is cited more than every
    version. Other roles: the earliest peer-reviewed version, unless the slot's
    property is better matched by a later version's abstract. In every role a
    published version goes before an arXiv preprint of the same work, however often
    the preprint is cited or however well its abstract reads: the preprint is the
    same text, and a bibliography cites where the work was published.

    With `sentence` and a group that has aspect documents (later papers about the
    thing that cite it), such a paper goes first when the slot's property + sentence
    clearly match it better than the introducer (`_aspect_choice`); the introducer's
    versions follow it and a note says so.
    """
    nodes = (
        group.nodes
        if len(group.nodes) == len(group.papers)
        else [""] * len(group.papers)
    )
    pairs = sorted(
        zip(nodes, group.papers, strict=True), key=lambda np: _version_order(np[1])
    )
    counts = group.cited_counts
    note = ""
    page_best = max((pg.times_cited for pg in group.pages), default=0)
    prefer_page = False
    published = any(not is_preprint(p) for _, p in pairs)

    def held_back(p: Paper) -> bool:  # a preprint while a published version exists
        return published and is_preprint(p)

    if slot.role in ("use", "baseline"):
        if any(counts.get(n, 0) for n, _ in pairs):
            # stable: keeps the version order among equals
            pairs.sort(key=lambda np: (held_back(np[1]), -counts.get(np[0], 0)))
        best = max((counts.get(n, 0) for n, _ in pairs), default=0)
        prefer_page = bool(group.pages) and (not pairs or page_best > best)
    else:
        prop = slot.property.strip()
        if prop and len(pairs) > 1:
            scores = [-1.0 if held_back(p) else _prop_score(p, prop) for _, p in pairs]
            top = max(range(len(pairs)), key=lambda i: (scores[i], -i))
            if scores[top] > scores[0]:
                pairs.insert(0, pairs.pop(top))
                note = "a later version matches the property; recommended first"
        prefer_page = bool(group.pages) and not pairs
    papers = [p for _, p in pairs]
    aspect = _aspect_choice(group, slot, sentence)
    if aspect is not None:
        name = group.thing or slot.thing or "it"
        papers = sorted(aspect.papers, key=_version_order) + papers
        swap = (
            f"cites a later paper about {name} that matches the sentence; "
            "the original is listed second"
        )
        note = f"{note}; {swap}" if note else swap
    return DocChoice(
        papers=papers,
        pages=list(group.pages),
        prefer_page=prefer_page,
        note=note,
    )
