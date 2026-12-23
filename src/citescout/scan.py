"""Whole-paper scan: audit every existing \\cite{} and suggest missing references.

Heavy imports (numpy/faiss via the index, the agent) stay lazy: importing this
module needs neither.
"""

from __future__ import annotations

import asyncio
import posixpath
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, model_serializer

from citescout.config import Settings
from citescout.evaluation.latex import (
    CiteSentence,
    all_sentences,
    bib_resources,
    document_title,
    find_main_tex,
    flatten,
    flatten_map,
    parse_bbl,
    parse_bib,
)
from citescout.index.db import title_key
from citescout.index.match import match_titles
from citescout.llm import count_tokens
from citescout.models import Claim, ClaimKind, Paper, Recommendation
from citescout.pipeline.claims import detect_claims
from citescout.pipeline.relevance import judge
from citescout.pipeline.run import Deps, PaidClaimsCapError, _CiteKeys
from citescout.resolve import resolve_reference
from citescout.slot_models import SlotResult

if TYPE_CHECKING:
    from citescout.models import ClaimResult
    from citescout.pipeline.memory import SlotMemory

CLAIM_CONCURRENCY = 4
MAP_RATIO = 0.8
ABSTRACT_NOTE = "The abstract was not checked for missing citations (abstracts normally carry none)."
CLOSING_NOTE = (
    "The conclusion and acknowledgments were not checked for missing citations "
    "(they normally carry none)."
)
NONPROSE_NOTE = (
    "Drawings, pseudo-code and boxed takeaways were not checked for missing citations; "
    "captions and tables only for the names of what they show."
)
# parts outside running prose that are checked, for names only
_NAMED_PARTS = frozenset({"caption", "table"})
# top-level sections that are never asked for a citation: "Conclusion(s)",
# "Concluding remarks", "Conclusion and future work", "Acknowledg(e)ments"
_CLOSING_SECTION = re.compile(r"^(?:conclu|acknowledg)")


def is_closing_section(top: str) -> bool:
    """`top` (a top-level section title, any case) is a conclusion or the
    acknowledgments: authors do not cite there."""
    return bool(_CLOSING_SECTION.match(top.strip().lower()))


MIN_WORDS = 4  # shorter "sentences" (titles, captions) are not claim candidates
CHUNK_CHARS = 1500
DOI_MISMATCH = "title (DOI points to a different paper: '{}')"
DEFAULT_MAX_CLAIMS = 20
DEFAULT_MAX_AUDIT = 50
# rough tokens per unit of work, for the plan's cost estimate
TOKENS_PER_CLAIM = {"pipeline": 25_000, "agent": 35_000, "slots": 25_000}
# expected extra cost per claim when unanswered spots go to the search agent: 40% of
# the claims escalate, an agent run being about 4 turns (8,000 tokens in all)
AGENT_TOKENS_PER_CLAIM = int(0.4 * 8_000)
# slots mode analyses at most this many uncited sentences per claim it may search
ANALYSES_PER_CLAIM = 5
# model calls one filled slot may make: the search/judge call and one proposal call
CALLS_PER_SLOT = 2
TOKENS_PER_AUDIT = 1_500
TOKENS_PER_DETECTION = 2_000
INPUT_SHARE = 0.85  # of the tokens; the rest is output

Status = Literal[
    "exists",
    "not_found",
    "unresolved_key",
    "metadata_mismatch",
    "unverified",
    "not_a_paper",
]
Support = Literal["supports", "partial", "no", "no_abstract", "skipped"]


class AuditResult(BaseModel):
    key: str
    title: str = ""
    status: Status
    mismatches: list[str] = []
    notes: list[str] = []
    support: Support = "skipped"
    matched: Paper | None = None


class ScanItem(BaseModel):
    """`file`/`line` locate the sentence in the user's .tex source (`file` is empty
    when unknown, then `line` is a line of the flattened document)."""

    file: str = ""
    line: int
    section: str
    sentence: str
    cites: list[AuditResult] = []
    suggestions: list[Recommendation] = []
    # suggested cite_key -> the existing .bib key of the same paper (slots mode:
    # only for `found` / `reuse_existing` slots)
    bib_keys: dict[str, str] = {}
    needs_citation: bool = False
    # not running prose: "caption" or "table" (`CiteSentence.part`); "" for prose
    part: str = ""
    # slots mode: the outcome of every searched slot of the sentence (status, notes,
    # candidates, pages); empty, and left out of dumps, in the other modes
    slot_results: list[SlotResult] = []

    @model_serializer(mode="wrap")
    def _drop_empty_slots(self, handler):
        out = handler(self)
        if not self.slot_results:
            out.pop("slot_results", None)
        if not self.part:
            out.pop("part", None)
        return out


class ScanReport(BaseModel):
    items: list[ScanItem]
    planned_claims: int = 0
    skipped_claims: int = 0
    skipped_audits: int = 0
    unmapped_claims: int = 0
    detection_chunks_skipped: int = 0
    # slots mode: candidate sentences the scan never read because it reached its
    # limit of citation spots, and how many candidate sentences there were
    unread_sentences: int = 0
    candidate_sentences: int = 0
    tokens: int = 0
    author_supply_slots: int = 0  # slots only the authors can fill (slots mode)


# --- bibliography entries --------------------------------------------------


_EXTRA = "__extra__/"


def _find_bib(files: dict[str, str], main: str, name: str) -> str | None:
    """A named .bib: relative to the main file's directory, then as a project path,
    then by unique basename anywhere in the project (`--bib` files excluded)."""
    own = {p for p in files if p.endswith(".bib") and not p.startswith(_EXTRA)}
    main_dir = posixpath.dirname(main)
    for cand in (posixpath.normpath(posixpath.join(main_dir, name)), name):
        if cand in own:
            return cand
    same = [p for p in own if posixpath.basename(p) == posixpath.basename(name)]
    return same[0] if len(same) == 1 else None


def _entries(
    files: dict[str, str],
    main: str,
    notes: list[str],
    flat: str | None = None,
    scope: str | None = None,
) -> dict[str, dict]:
    """key -> {title, doi, year, author, venue}: .bib entries win over .bbl items.

    Uses the .bib files the paper names (plus the .bbl next to the main file); all
    of them when none is named or none is found. `--bib` files (`__extra__/`) are
    applied last, so their keys win."""
    named = bib_resources(flatten(files, main) if flat is None else flat)
    found: list[str] = []
    for name in named:
        path = _find_bib(files, main, name)
        if path is None:
            notes.append(f"bibliography {name} not found")
        elif path not in found:
            found.append(path)
    paths = sorted(p for p in files if p.endswith(".bib"))
    if not named:
        under = [p for p in paths if scope and p.startswith(scope)]
        if under:
            paths = under
            notes.append(f"no \\bibliography found; using the .bib files under {scope}")
        else:
            notes.append("no \\bibliography found; using all .bib files")
    bbls = sorted(p for p in files if p.endswith(".bbl"))
    if found:
        paths = sorted(found)
        bbls = [p for p in bbls if p == posixpath.splitext(main)[0] + ".bbl"]
    paths = [p for p in paths if not p.startswith(_EXTRA)]
    paths += sorted(p for p in files if p.startswith(_EXTRA) and p.endswith(".bib"))
    out: dict[str, dict] = {}
    for path in bbls:
        for k, v in parse_bbl(files[path]).items():
            out.setdefault(k, v)
    for path in paths:
        out.update(parse_bib(files[path]))
    return out


_PARTICLES = frozenset(
    {"van", "von", "de", "der", "den", "del", "da", "di", "le", "la"}
)
_PREPRINT = re.compile(r"arxiv|corr\b|preprint", re.IGNORECASE)


def _fold(s: str) -> str:
    s = re.sub(r"\\[`'^\"~=.]\s*", "", s)
    s = re.sub(r"\\[A-Za-z]+\s*", "", s)
    s = unicodedata.normalize("NFKD", s.replace("{", "").replace("}", ""))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def _surname_forms(author: str) -> set[str]:
    """Comparable forms of an author's surname: the last token and the joined form
    including particles ("van der Berg" -> {"berg", "vanderberg"})."""
    name = _fold(author).strip()
    if "," in name:
        sur = name.split(",")[0]
        toks = re.findall(r"[a-z0-9]+", sur)
    else:
        toks = re.findall(r"[a-z0-9]+", name)
        while len(toks) > 1 and len(toks[-1]) == 1:  # trailing initials: "smith j"
            toks.pop()
        start = next((i for i, t in enumerate(toks) if i and t in _PARTICLES), None)
        toks = toks[start:] if start is not None else toks[-1:]
    if not toks:
        return set()
    return {toks[-1], "".join(toks)}


def _first_author(author: str) -> str:
    first = re.split(r"\s+and\s+", author.strip())[0].strip()
    return "" if first.lower() == "others" else first


def _venue_key(v: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _fold(v))


def _mismatches(entry: dict, paper: Paper) -> tuple[list[str], list[str]]:
    """(mismatches that fail the audit, notes that do not).

    Only a year more than one apart (neither side a preprint) and a different
    first-author surname fail; venue and title differences are notes."""
    out: list[str] = []
    notes: list[str] = []
    title = entry.get("title", "")
    if title and match_titles(title, paper.title) != "exact":
        kind = "subtitle" if match_titles(title, paper.title) else "different"
        notes.append(f"title differs ({kind})")
    bv, pv = entry.get("venue", "") or "", paper.venue or ""
    preprint = bool(entry.get("eprint")) or bool(
        _PREPRINT.search(bv) or _PREPRINT.search(pv)
    )
    year = str(entry.get("year", "")).strip()
    if (
        year.isdigit()
        and paper.year is not None
        and abs(int(year) - paper.year) > 1
        and not preprint
    ):
        out.append("year")
    mine = _surname_forms(_first_author(entry.get("author", "")))
    theirs = _surname_forms(paper.authors[0]) if paper.authors else set()
    if mine and theirs and not (mine & theirs):
        out.append("author")
    k1, k2 = _venue_key(bv), _venue_key(pv)
    if k1 and k2 and k1 not in k2 and k2 not in k1:
        notes.append(f"venue differs: bib {bv!r} vs record {pv!r}")
    return out, notes


# --- resolving ---------------------------------------------------------------


_VERDICT: dict[str, Support] = {
    "supports": "supports",
    "partial": "partial",
    "no": "no",
}


async def _support(
    sentence: str,
    paper: Paper,
    deps: Deps,
    settings: Settings,
    kind: ClaimKind = "topic",
):
    """The judge's verdict on one cited record (`kind`: the judging rule; the
    pipeline scan judges every sentence as a topic, slots mode a fact as a fact)."""
    claim = Claim(id="audit", text=sentence, kind=kind)
    with count_tokens():
        judgments, _skipped = await judge(
            claim, [paper], deps.judge_llm, settings.budget.judge_batch
        )
    return _VERDICT[judgments[0].verdict] if judgments else "skipped"


_NON_PAPER_TYPES = {
    "misc",
    "online",
    "software",
    "manual",
    "electronic",
    "www",
    "webpage",
}


_PAPER_SITES = (
    "arxiv.org",
    "arxiv",
    "openreview.net",
    "aclanthology.org",
    "doi.org",
    "dl.acm.org",
    "ieeexplore.ieee.org",
    "usenix.org",
)


def is_non_paper(entry: dict) -> bool:
    """A website/software .bib entry: a non-paper type with no doi, eprint, venue
    or arXiv link. Entries without a type (from .bbl) are never non-paper."""
    if entry.get("type", "").lower() not in _NON_PAPER_TYPES:
        return False
    if entry.get("doi") or entry.get("eprint") or entry.get("venue"):
        return False
    if "arxiv" in (entry.get("note") or "").lower():
        return False
    loc = " ".join(entry.get(f) or "" for f in ("url", "howpublished", "note")).lower()
    return not any(site in loc for site in _PAPER_SITES)


async def _audit_key(key: str, entries: dict[str, dict], deps: Deps) -> AuditResult:
    entry = entries.get(key)
    if entry is None:
        return AuditResult(key=key, status="unresolved_key")
    title = entry.get("title", "")
    if is_non_paper(entry):
        return AuditResult(key=key, title=title, status="not_a_paper")
    year = int(entry["year"]) if str(entry.get("year", "")).isdigit() else None
    authors = [a.strip() for a in re.split(r"\s+and\s+", entry.get("author", "")) if a]
    res = await resolve_reference(title, entry.get("doi", ""), year, authors, deps)
    paper = res.paper
    if res.status == "doi_mismatch":
        return AuditResult(
            key=key,
            title=title,
            status="metadata_mismatch",
            mismatches=[DOI_MISMATCH.format(paper.title)],
            matched=paper,
        )
    if paper is None:
        if res.status == "not_found":
            return AuditResult(key=key, title=title, status="not_found")
        return AuditResult(key=key, title=title, status="unverified", notes=res.notes)
    by_doi = res.via in ("index_doi", "crossref_doi")
    if res.exact_title or by_doi:
        mism, notes = _mismatches(entry, paper) if "year" in entry else ([], [])
    else:  # a corroborated, but not exact, title: a subtitle, not a bad reference
        mism, notes = [], ["title differs (subtitle)"]
    return AuditResult(
        key=key,
        title=title,
        status="metadata_mismatch" if mism else "exists",
        mismatches=mism,
        notes=notes,
        matched=paper,
    )


# --- planning ----------------------------------------------------------------


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def _chunks(idx: list[int], sents: list[CiteSentence]) -> list[list[int]]:
    """Consecutive candidate sentences of one section, up to CHUNK_CHARS."""
    out: list[list[int]] = []
    size = 0
    for i in idx:
        new = not out or sents[out[-1][-1]].section != sents[i].section
        if new or size + len(sents[i].text) > CHUNK_CHARS:
            out.append([])
            size = 0
        out[-1].append(i)
        size += len(sents[i].text) + 1
    return out


@dataclass
class ScanPlan:
    """What a scan will do, computed without any LLM call."""

    sentences: list[CiteSentence]
    entries: dict[str, dict]
    chunks: list[list[int]]  # sentence indices sent to claim detection together
    occurrences: list[tuple[int, str]]  # (sentence index, key) to audit
    audit: bool = True
    notes: list[str] = field(default_factory=list)
    suggestions_skipped: bool = False
    self_title: str | None = None
    exclude: frozenset[str] = frozenset()  # index nodes never suggested
    exclude_keys: frozenset[str] = frozenset()  # DOIs / title keys never suggested
    # per sentence (parallel to `sentences`): (source file, source line)
    positions: list[tuple[str, int]] = field(default_factory=list)
    # the project files and main file, for the project context of slots mode
    files: dict[str, str] | None = None
    main: str | None = None
    # experiments: only papers published before this date are suggested (slots mode)
    before: date | None = None

    @property
    def audit_sentences(self) -> int:
        """Cited sentences with an occurrence to audit (slots mode audits sentences)."""
        return len({i for i, _ in self.occurrences}) if self.audit else 0

    @property
    def detection_chunks(self) -> int:
        return len(self.chunks)

    @property
    def audit_judgements(self) -> int:
        return len(self.occurrences) if self.audit else 0

    def llm_calls_upper_bound(
        self,
        max_audit: int = DEFAULT_MAX_AUDIT,
        max_claims: int = DEFAULT_MAX_CLAIMS,
        mode: Literal["pipeline", "agent", "slots"] = "pipeline",
    ) -> int:
        """Detection chunks (none when max_claims is 0) + capped audit judgements +
        capped claims. Each claim costs at least one call, so this is a lower bound
        on the calls a full scan makes; it is the cap the paid-endpoint guard uses.
        Slots mode is a true upper bound: one analysis per audited sentence
        (`max_audit` counts cited sentences) + one judge call per cited record in
        them + the capped analyses of uncited sentences + CALLS_PER_SLOT per
        searched slot."""
        if mode == "slots":
            return (
                min(self.audit_sentences, max_audit)
                + self.audit_records(max_audit)
                + self.slot_analyses(max_claims)
                + CALLS_PER_SLOT * max_claims
            )
        detection = self.detection_chunks if max_claims > 0 else 0
        return detection + min(self.audit_judgements, max_audit) + max_claims

    def audit_records(self, max_audit: int) -> int:
        """Cited records (occurrences) in the first `max_audit` cited sentences."""
        if not self.audit:
            return 0
        first = sorted({i for i, _ in self.occurrences})[: max(max_audit, 0)]
        return sum(1 for i, _ in self.occurrences if i in first)

    def slot_analyses(self, max_claims: int) -> int:
        """Uncited-sentence analyses slots mode may make (none when max_claims is 0)."""
        n = sum(len(c) for c in self.chunks)
        return min(n, ANALYSES_PER_CLAIM * max_claims) if max_claims > 0 else 0

    def estimate_tokens(
        self,
        max_audit: int = DEFAULT_MAX_AUDIT,
        max_claims: int = DEFAULT_MAX_CLAIMS,
        mode: Literal["pipeline", "agent", "slots"] = "pipeline",
        escalate: bool = False,
    ) -> int:
        """Rough tokens: claims x 25k (35k agent) + audits x 1.5k + detection
        chunks x 2k. Slots mode: claims x 25k + one analysis per cited sentence and
        per uncited sentence analysed (2k each) + one judge call per cited record
        (1.5k). `escalate` (slots mode): plus the expected agent share per claim."""
        if mode == "slots":
            analyses = min(self.audit_sentences, max_audit) + self.slot_analyses(
                max_claims
            )
            return (
                max_claims
                * (TOKENS_PER_CLAIM[mode] + (AGENT_TOKENS_PER_CLAIM if escalate else 0))
                + analyses * TOKENS_PER_DETECTION
                + self.audit_records(max_audit) * TOKENS_PER_AUDIT
            )
        detection = self.detection_chunks if max_claims > 0 else 0
        return (
            max_claims * TOKENS_PER_CLAIM[mode]
            + min(self.audit_judgements, max_audit) * TOKENS_PER_AUDIT
            + detection * TOKENS_PER_DETECTION
        )


def _tokens_label(n: int) -> str:
    if n >= 100_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.0f}k"
    return str(n)


def estimate_text(tokens: int, settings: Settings) -> str:
    """ "estimated ~0.9M tokens (≈ $0.35); actual use may differ", priced with
    `settings.eval.price_per_mtok_in/out` at an 85/15 input/output split."""
    return (
        f"estimated ~{_tokens_label(tokens)} tokens "
        f"(≈ ${estimate_dollars(tokens, settings):.2f}); actual use may differ"
    )


def estimate_dollars(tokens: int, settings: Settings) -> float:
    """The dollars `estimate_text` shows for `tokens`."""
    e = settings.eval
    return (
        tokens
        * (INPUT_SHARE * e.price_per_mtok_in + (1 - INPUT_SHARE) * e.price_per_mtok_out)
        / 1_000_000
    )


def _norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def resolve_sections(tops: list[str], wanted: list[str]) -> set[str]:
    """The top-level section titles (as in `CiteSentence.top`) that `wanted` names:
    the same title ignoring case, spacing and punctuation, else a unique prefix.
    An unknown or ambiguous name raises ValueError listing the paper's sections."""
    have = list(dict.fromkeys(t for t in tops if t))
    by_norm = {_norm_title(t): t for t in have}
    out: set[str] = set()
    for w in wanted:
        n = _norm_title(w)
        if not n:
            continue
        if n in by_norm:
            out.add(by_norm[n])
            continue
        hits = [t for k, t in by_norm.items() if k.startswith(n)]
        if len(hits) != 1:
            why = (
                "matches several sections" if hits else "is not a section of the paper"
            )
            raise ValueError(
                f"{w!r} {why}; its sections: {', '.join(have) or '(none)'}"
            )
        out.add(hits[0])
    return out


def resolve_only(files: dict[str, str], only: str) -> str:
    """The project `.tex` path `only` names: an exact path, else a unique base name.
    Raises ValueError (listing the project's .tex files) when there is none or it is ambiguous."""
    tex = sorted(p for p in files if p.lower().endswith(".tex"))
    if only in tex:
        return only
    base = only.replace("\\", "/").rsplit("/", 1)[-1]
    hits = [p for p in tex if p.rsplit("/", 1)[-1] == base]
    if len(hits) == 1:
        return hits[0]
    why = "matches several .tex files" if hits else "is not a .tex file of the project"
    raise ValueError(f"{only!r} {why}; the project's .tex files: {', '.join(tex)}")


def _shared_dir(a: str, b: str) -> int:
    """Length of the directory prefix (whole folders) two paths share."""
    n = 0
    for x, y in zip(a.split("/")[:-1], b.split("/")[:-1]):
        if x != y:
            break
        n += len(x) + 1
    return n


def _only_flattenings(files: dict[str, str], given: str | None, only: str):
    """(main, flat, line map) of each candidate main in order: the given one, then
    the other `\\documentclass` files nearest to `only` first. Lazy."""
    if given is not None:
        yield (given, *flatten_map(files, given))
    others = sorted(
        (
            p
            for p, t in files.items()
            if p != given and "\\documentclass" in t and "\\begin{document}" in t
        ),
        key=lambda p: (-_shared_dir(p, only), p),
    )
    for p in others:
        yield (p, *flatten_map(files, p))


def paper_of(
    files: dict[str, str], given: str | None, only: str
) -> tuple[str, str, list[tuple[str, int]], bool]:
    """The paper `only` (a project `.tex` path) belongs to: (main file, its flattened
    text, line map, on_its_own). The given main when it includes `only`, else the nearest
    other main that does; `only` by itself (on_its_own) when none does."""
    for main, flat, line_map in _only_flattenings(files, given, only):
        if any(src == only for src, _ in line_map):
            return main, flat, line_map, False
    flat, line_map = flatten_map(files, only)
    return only, flat, line_map, True


def _top_folder(path: str | None) -> str | None:
    return path.split("/", 1)[0] + "/" if path and "/" in path else None


async def plan_scan(
    files: dict[str, str],
    deps: Deps,
    settings: Settings,
    *,
    audit: bool = True,
    suggest_cited: bool = False,
    main: str | None = None,
    only: str | list[str] | None = None,
    sections: list[str] | None = None,
) -> ScanPlan:
    """Parse the project and plan the work; makes no LLM (or network) call.

    `sections` (top-level section titles, see `resolve_sections`) keeps just the
    sentences of those sections.

    `main` names the main file; otherwise `find_main_tex` picks it. Without a local
    index no claim detection is planned (suggestions need the index).
    `only` (a path or unique base name, see `resolve_only`; or several) keeps just the
    sentences of those files; the bibliography and the rest of the project are still
    read as context. Several files must belong to the same paper."""
    notes: list[str] = []
    wanted_files: list[str] = []
    if only is not None:
        wanted_files = [
            resolve_only(files, o) for o in ([only] if isinstance(only, str) else only)
        ]
    only = wanted_files[0] if wanted_files else None
    if main is None:
        main = find_main_tex(files)
        others = sorted(
            p
            for p, t in files.items()
            if p != main and "\\documentclass" in t and "\\begin{document}" in t
        )
        if main is not None and others and only is None:
            notes.append(
                f"several main files found; scanning {main} (also: {', '.join(others)})"
            )
    if (main is None and only is None) or (main is not None and main not in files):
        raise ValueError(
            "no main .tex file (\\documentclass + \\begin{document}) found"
        )
    given = main
    on_its_own = False
    if only is None:
        assert main is not None
        flat, line_map = flatten_map(files, main)
    else:
        main, flat, line_map, on_its_own = paper_of(files, given, only)
        if on_its_own:
            notes.append(f"{only} is not included by any main file; scanned on its own")
        if not on_its_own and main != given:
            notes.append(f"scanning {only} as part of {main}")
    sents = all_sentences(flat)
    positions = [
        line_map[s.line - 1] if 0 < s.line <= len(line_map) else ("", s.line)
        for s in sents
    ]
    if only is not None:
        keep = [i for i, p in enumerate(positions) if p[0] in wanted_files]
        reached = {positions[i][0] for i in keep}
        for f in wanted_files:
            if f not in reached:
                notes.append(f"no sentences of {f} are reached from {main}")
        sents = [sents[i] for i in keep]
        positions = [positions[i] for i in keep]
    if sections:
        wanted = resolve_sections([s.top for s in sents], sections)
        keep = [i for i, s in enumerate(sents) if s.top in wanted and not s.abstract]
        sents = [sents[i] for i in keep]
        positions = [positions[i] for i in keep]
        notes.append("sections scanned: " + ", ".join(sorted(wanted)))
    cand = [
        i
        for i, s in enumerate(sents)
        if len(s.text.split()) >= MIN_WORDS and (suggest_cited or not s.keys)
    ]
    # abstracts normally carry no citations: never ask for one there (their existing
    # cites are still audited through `occ`)
    if any(sents[i].abstract for i in cand):
        cand = [i for i in cand if not sents[i].abstract]
        notes.append(ABSTRACT_NOTE)
    # the same for captions, table cells, drawing code and pseudo-code
    if any(sents[i].part for i in cand):
        cand = [i for i in cand if not sents[i].part or sents[i].part in _NAMED_PARTS]
        notes.append(NONPROSE_NOTE)
    # the same for the conclusion and the acknowledgments
    if any(is_closing_section(sents[i].top) for i in cand):
        cand = [i for i in cand if not is_closing_section(sents[i].top)]
        notes.append(CLOSING_NOTE)
    occ = [(i, k) for i, s in enumerate(sents) for k in s.keys]
    no_index = deps.index is None
    if no_index:
        notes.append("no local index: suggestions skipped")
    # macros expanded ("\\system: Fast X" -> "Zorp: Fast X"), or the paper's own
    # index entry (its preprint) is not recognised and gets suggested
    from citescout.pipeline.context import readable_title  # context imports scan

    self_title = readable_title(flat) or document_title(flat)
    exclude: set[str] = set()
    exclude_keys: set[str] = set()
    if self_title:
        exclude_keys.add(title_key(self_title))
        if deps.index is not None:
            hit = await asyncio.to_thread(deps.index.match_title, self_title, None, [])
            if hit is not None and hit != "unverified":
                if hit.node:
                    exclude.add(hit.node)
                if hit.doi:
                    exclude_keys.add(hit.doi.lower())
        notes.append(f"excluding the scanned paper from suggestions: {self_title}")
    return ScanPlan(
        sents,
        _entries(
            files, main, notes, flat, scope=_top_folder(only) if on_its_own else None
        ),
        [] if no_index else _chunks(cand, sents),
        occ,
        audit,
        notes,
        suggestions_skipped=no_index,
        self_title=self_title,
        exclude=frozenset(exclude),
        exclude_keys=frozenset(exclude_keys),
        positions=positions,
        files=files,
        main=main,
    )


def _map_claim(claim: Claim, chunk: list[int], sents: list[CiteSentence]) -> int | None:
    """The chunk sentence the claim is (a span of, or ≥ MAP_RATIO similar to)."""
    nc = _norm(claim.text)
    best, best_score = None, 0.0
    for i in chunk:
        ns = _norm(sents[i].text)
        score = 1.0 if nc and nc in ns else SequenceMatcher(None, nc, ns).ratio()
        if score > best_score:
            best, best_score = i, score
    return best if best_score >= MAP_RATIO else None


def _usd(tokens: int, settings: Settings) -> float:
    e = settings.eval
    price = INPUT_SHARE * e.price_per_mtok_in + (1 - INPUT_SHARE) * e.price_per_mtok_out
    return tokens * price / 1_000_000


def agent_bound_per_claim(settings: Settings) -> int:
    """Upper bound of the expected agent cost per claim, for the paid cap: the escalation
    rate (0.4) of what one agent run may use, min(agent_max_tokens, 6 high-effort turns
    x 8,000 tokens), plus one more turn when the forced last step is on (it comes
    after the token budget is used up)."""
    run = min(settings.slots.agent_max_tokens, 6 * 8_000)
    if settings.slots.agent_last_step:
        run += 8_000
    return int(0.4 * run)


def _check_slots_budget(
    plan: ScanPlan,
    deps: Deps,
    settings: Settings,
    max_audit: int,
    max_claims: int,
    escalate: bool = False,
) -> None:
    """Slots-mode paid check (R14): the estimated tokens of the scan, plus the claims
    already counted on these deps, must fit max_paid_claims x the per-claim tokens of
    the pipeline. The scan is then counted as that many claims (rounded up)."""
    per_claim = TOKENS_PER_CLAIM["pipeline"]
    estimate = plan.estimate_tokens(max_audit, max_claims, "slots")
    if escalate:  # the cap charges the bound, the shown estimate the expected value
        estimate += max_claims * agent_bound_per_claim(settings)
    cap = settings.max_paid_claims * per_claim
    used = deps.paid_claims * per_claim
    if used + estimate > cap:
        done = f" (+ {used:,} already counted)" if deps.paid_claims else ""
        raise PaidClaimsCapError(
            f"this scan is estimated at ~{estimate:,} tokens "
            f"(≈ ${_usd(estimate, settings):.2f}; estimate, nothing has been spent)"
            f"{done}, above the cap of {cap:,} tokens "
            f"(≈ ${_usd(cap, settings):.2f}: max_paid_claims="
            f"{settings.max_paid_claims} x {per_claim:,} tokens); use "
            "--max-claims / --max-audit / --no-audit or raise max_paid_claims"
        )
    deps.paid_claims += -(-estimate // per_claim)


async def run_scan(
    plan: ScanPlan,
    deps: Deps,
    settings: Settings,
    *,
    max_claims: int = DEFAULT_MAX_CLAIMS,
    max_audit: int = DEFAULT_MAX_AUDIT,
    mode: Literal["pipeline", "agent", "slots"] = "pipeline",
    escalate: bool = True,
    memory: SlotMemory | None = None,
    session_run=None,
    journal=None,
) -> ScanReport:
    """Audit and suggest. `escalate` (slots mode): unanswered spots go to the
    search agent (on by default, as for `find`). `session_run` (slots mode): the paper
    session the scan continues (`pipeline.session_run`).

    Slots mode (`scan_slots.run_slots`) works per citation spot: `max_audit` counts
    cited sentences analysed and `max_claims` the slots searched.

    Otherwise claim detection runs chunk by chunk in document order and stops once
    `max_claims` claims are mapped (none at all when it is 0). On a paid endpoint
    `plan.llm_calls_upper_bound` must fit `settings.max_paid_claims`, else
    `PaidClaimsCapError` is raised before any LLM call.

    Slots mode (R14): its many calls are mostly cheap slot analyses, so the paid
    check compares the scan's estimated tokens (`plan.estimate_tokens`) with
    `max_paid_claims` x TOKENS_PER_CLAIM["pipeline"] tokens instead."""
    if settings.is_paid() and mode == "slots":
        _check_slots_budget(plan, deps, settings, max_audit, max_claims, escalate)
    elif settings.is_paid():
        bound = plan.llm_calls_upper_bound(max_audit, max_claims, mode)
        if deps.paid_claims + bound > settings.max_paid_claims:
            raise PaidClaimsCapError(
                f"this scan is estimated at about {bound} model calls (estimate; "
                f"nothing has been spent), above "
                f"max_paid_claims={settings.max_paid_claims}; use --max-claims / "
                "--max-audit / --no-audit or raise max_paid_claims"
            )
        deps.paid_claims += bound
    if mode == "slots":
        from citescout.scan_slots import run_slots

        return await run_slots(
            plan, deps, settings, max_claims, max_audit, escalate=escalate,
            memory=memory, session_run=session_run, journal=journal,
        )  # fmt: skip
    sents = plan.sentences
    items: dict[int, ScanItem] = {}

    def item(i: int) -> ScanItem:
        if i not in items:
            s = sents[i]
            f, ln = plan.positions[i] if i < len(plan.positions) else ("", s.line)
            items[i] = ScanItem(file=f, line=ln, section=s.section, sentence=s.text)
        return items[i]

    with count_tokens() as tokens:
        mapped: list[tuple[int, Claim]] = []
        unmapped = 0
        detected = 0
        for chunk in plan.chunks:
            if len(mapped) >= max_claims:
                break
            # claims are looked for in running prose only (a caption or a table
            # is checked for the names it shows, in slots mode)
            chunk = [i for i in chunk if not sents[i].part]
            if not chunk:
                continue
            detected += 1
            text = " ".join(sents[i].text for i in chunk)
            for claim in await detect_claims(text, deps.fast_llm):
                hit = _map_claim(claim, chunk, sents)
                if hit is None:
                    unmapped += 1
                else:
                    mapped.append((hit, claim))
        planned = len(mapped)
        run, skipped = mapped[:max_claims], max(0, planned - max_claims)
        skipped_audits = 0
        if plan.audit:
            skipped_audits = await _audit(plan, deps, settings, max_audit, item)
        results = await _search(run, deps, settings, mode, plan)
        for (i, _claim), res in zip(run, results, strict=True):
            it = item(i)
            it.needs_citation = True
            it.suggestions.extend(res.recommendations)
            for r in res.recommendations:
                if (k := _existing_key(r.paper, plan.entries)) is not None:
                    it.bib_keys[r.cite_key] = k
    return ScanReport(
        items=[items[i] for i in sorted(items)],
        planned_claims=planned,
        skipped_claims=skipped,
        skipped_audits=skipped_audits,
        unmapped_claims=unmapped,
        detection_chunks_skipped=len(plan.chunks) - detected,
        tokens=tokens.tokens,
    )


def _doi_points_elsewhere(res: AuditResult) -> bool:
    return any(m.startswith("title (DOI") for m in res.mismatches)


async def _audit(plan, deps, settings, max_audit, item) -> int:
    cache: dict[str, AuditResult] = {}
    for _i, key in plan.occurrences:
        if key not in cache:
            cache[key] = await _audit_key(key, plan.entries, deps)
    limit = asyncio.Semaphore(CLAIM_CONCURRENCY)
    budget = max_audit
    skipped = 0
    jobs: list[tuple[AuditResult, Paper, str]] = []
    rows: list[tuple[int, AuditResult]] = []
    for i, key in plan.occurrences:
        res = cache[key].model_copy()
        rows.append((i, res))
        paper = res.matched
        if paper is None or _doi_points_elsewhere(res):
            continue  # nothing to judge, or the record is another paper
        if not (paper.abstract and paper.abstract.strip()):
            res.support = "no_abstract"
        elif budget > 0:
            budget -= 1
            jobs.append((res, paper, plan.sentences[i].text))
        else:
            skipped += 1

    async def one(res: AuditResult, paper: Paper, text: str) -> None:
        async with limit:
            res.support = await _support(text, paper, deps, settings)

    async with asyncio.TaskGroup() as tg:
        for job in jobs:
            tg.create_task(one(*job))
    for i, res in rows:
        item(i).cites.append(res)
    return skipped


async def scan_paper(
    files: dict[str, str],
    deps: Deps,
    settings: Settings,
    *,
    max_claims: int = DEFAULT_MAX_CLAIMS,
    max_audit: int = DEFAULT_MAX_AUDIT,
    audit: bool = True,
    suggest_cited: bool = False,
    mode: Literal["pipeline", "agent", "slots"] = "pipeline",
) -> ScanReport:
    """`plan_scan` then `run_scan`."""
    plan = await plan_scan(
        files, deps, settings, audit=audit, suggest_cited=suggest_cited
    )
    return await run_scan(
        plan, deps, settings, max_claims=max_claims, max_audit=max_audit, mode=mode
    )


def _existing_key(paper: Paper, entries: dict[str, dict]) -> str | None:
    """The first (sorted) .bib key whose DOI equals the paper's or whose title
    matches exactly. Local only."""
    doi = (paper.doi or "").lower()
    for key in sorted(entries):
        e = entries[key]
        if doi and (e.get("doi") or "").lower() == doi:
            return key
        if e.get("title") and match_titles(e["title"], paper.title) == "exact":
            return key
    return None


existing_key = _existing_key


def bib_entries(
    files: dict[str, str],
    main: str,
    flat: str | None = None,
    scope: str | None = None,
) -> dict[str, dict]:
    """key -> entry for the project's .bib/.bbl files (public wrapper of `_entries`)."""
    return _entries(files, main, notes=[], flat=flat, scope=scope)


top_folder = _top_folder


async def _search(
    run: list[tuple[int, Claim]],
    deps: Deps,
    settings: Settings,
    mode: str,
    plan: ScanPlan | None = None,
) -> list[ClaimResult]:
    if not run:
        return []
    if mode == "agent":
        from citescout.agent.run import find_for_claim_agent as find_one
    else:
        from citescout.pipeline.local import find_for_claim_local as find_one
    cite_keys = _CiteKeys()
    limit = asyncio.Semaphore(CLAIM_CONCURRENCY)

    async def one(claim: Claim) -> ClaimResult:
        async with limit:
            return await find_one(
                claim,
                deps,
                settings,
                None,
                cite_keys=cite_keys,
                exclude=plan.exclude if plan else frozenset(),
                exclude_keys=plan.exclude_keys if plan else frozenset(),
            )

    async with asyncio.TaskGroup() as tg:
        tasks = [tg.create_task(one(c)) for _, c in run]
    return [t.result() for t in tasks]
