"""CCF recommended-venue table and paper-to-venue lookup."""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from importlib import resources
from typing import Literal

from pydantic import BaseModel

from citescout.models import Paper
from citescout.text import normalize_title


class VenueInfo(BaseModel):
    abbr: str
    name: str
    tier: Literal["A", "B", "C"]
    kind: Literal["conference", "journal"]
    dblp_prefix: str = ""
    area: str = ""
    aliases: tuple[str, ...] = ()  # other spellings of the same venue name


# DBLP prefixes of PACM-format proceedings of CCF conferences (see data/pacm.csv,
# read only by `index build`): their index rows carry the conference as venue_abbr.
PACM_PREFIXES = frozenset(
    {
        "journals/pacmmod",
        "journals/pacmse",
        "journals/pomacs",
        "journals/pacmnet",
        "journals/pacmpl",
    }
)
_TIER_ORDER = {"A": 0, "B": 1, "C": 2}


def _read(name: str) -> tuple[VenueInfo, ...]:
    text = (
        resources.files("citescout")
        .joinpath(f"data/{name}")
        .read_text(encoding="utf-8")
    )
    rows = []
    for row in csv.DictReader(text.splitlines()):
        aliases = tuple(a.strip() for a in (row.pop("aliases", "") or "").split("|"))
        rows.append(VenueInfo(**row, aliases=tuple(a for a in aliases if a)))
    return tuple(rows)


@lru_cache(maxsize=1)
def load_table() -> tuple[VenueInfo, ...]:
    """The primary CCF table (data/ccf.csv)."""
    return _read("ccf.csv")


@lru_cache(maxsize=1)
def load_extra_table() -> tuple[VenueInfo, ...]:
    """The rest of the CCF list (data/ccf_extra.csv), without rows already in ccf.csv.

    A venue listed under two areas keeps its highest tier (first listed on a tie).
    """
    primary = {(v.dblp_prefix, v.abbr.lower()) for v in load_table() if v.dblp_prefix}
    best: dict[tuple[str, str], VenueInfo] = {}
    for v in _read("ccf_extra.csv"):
        key = (v.dblp_prefix, v.abbr.lower()) if v.dblp_prefix else ("", v.name)
        if key in primary:
            continue
        old = best.get(key)
        if old is None or _TIER_ORDER[v.tier] < _TIER_ORDER[old.tier]:
            best[key] = v
    return tuple(best.values())


_STRIP_WORDS = frozenset(
    ["acm", "ieee", "usenix", "sigops", "annual", "international", "the"]
)
_PROCEEDINGS = re.compile(r"\bproceedings of\b")
_ORDINAL = re.compile(r"\b\d+(?:st|nd|rd|th)\b")
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
# Containment keys need this many words; shorter names only match exactly.
_MIN_CONTAIN_WORDS = 3
# Words that may follow a contained name: years, volumes, the abbreviation.
_TRAILING_OK = re.compile(r"^(?:\d+|volume|vol|part|proceedings|i|ii|iii|iv)$")


def _norm_venue(venue: str) -> str:
    """Normalize a venue string for name matching.

    Drops "proceedings of (the)", ordinals ("29th"), 4-digit years, publisher /
    society words ("acm", "ieee", "usenix", "sigops") and "annual", "international".
    """
    t = normalize_title(venue.replace("&", " and "))
    t = _PROCEEDINGS.sub(" ", t)
    t = _ORDINAL.sub(" ", t)
    t = _YEAR.sub(" ", t)
    return " ".join(w for w in t.split() if w not in _STRIP_WORDS)


def _names(v: VenueInfo) -> tuple[str, ...]:
    return (v.name, *v.aliases)


_Indexes = tuple[
    dict[str, VenueInfo],
    dict[str, list[VenueInfo]],
    tuple[tuple[str, VenueInfo], ...],
]


@lru_cache(maxsize=1)
def _by_prefix() -> dict[str, list[VenueInfo]]:
    """DBLP prefix -> rows of both tables (ccf.csv rows first)."""
    out: dict[str, list[VenueInfo]] = {}
    for v in (*load_table(), *load_extra_table()):
        if v.dblp_prefix:
            out.setdefault(v.dblp_prefix, []).append(v)
    return out


@lru_cache(maxsize=2)
def _indexes(extra: bool = False) -> _Indexes:
    """Text indexes over ccf.csv, or (extra=True) over ccf_extra.csv."""
    by_prefix: dict[str, VenueInfo] = {}
    by_text: dict[str, list[VenueInfo]] = {}
    contain: list[tuple[str, VenueInfo]] = []
    for v in load_extra_table() if extra else load_table():
        by_prefix[v.dblp_prefix] = v
        keys = {normalize_title(v.abbr)}
        for name in _names(v):
            keys |= {normalize_title(name), _norm_venue(name)}
            norm = _norm_venue(name)
            words = norm.split()
            if len(words) >= _MIN_CONTAIN_WORDS and words[0] not in {
                "on",
                "of",
                "for",
                "in",
                "and",
            }:
                contain.append((norm, v))
        for t in keys - {""}:
            if v not in by_text.setdefault(t, []):
                by_text[t].append(v)
    return by_prefix, by_text, tuple(contain)


def _distinctive(abbr: str) -> bool:
    """Abbreviations safe to match outside parentheses: not short, not an ordinary word."""
    if len(abbr) < 4 or (" " in abbr and not abbr.isupper()):
        return False
    return sum(c.isupper() for c in abbr) >= 2


def _word_re(abbr: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![A-Za-z0-9]){re.escape(abbr)}(?![A-Za-z])")


@lru_cache(maxsize=2)
def _abbr_patterns(
    extra: bool = False,
) -> tuple[tuple[VenueInfo, re.Pattern[str], bool], ...]:
    table = load_extra_table() if extra else load_table()
    return tuple((v, _word_re(v.abbr), _distinctive(v.abbr)) for v in table if v.abbr)


def _pick(cands: list[VenueInfo], kind: str | None) -> VenueInfo | None:
    """Resolve to a single row, using the paper's venue kind to break ties."""
    if kind in ("conference", "journal"):
        narrowed = [c for c in cands if c.kind == kind]
        cands = narrowed or cands
    return cands[0] if len(cands) == 1 else None


def _match_abbr_in_text(
    venue: str, kind: str | None, extra: bool = False
) -> VenueInfo | None:
    parens = " ".join(re.findall(r"\(([^)]*)\)", venue))
    hits = [
        v
        for v, pat, distinctive in _abbr_patterns(extra)
        if pat.search(venue if distinctive else parens)
    ]
    if len({v.abbr for v in hits}) > 1:
        return None
    return _pick(hits, kind) if hits else None


_OTHER_KIND_WORDS = {
    "journal": {"conference", "symposium", "workshop"},
    "conference": {"journal", "transactions"},
}


def _match_contained(
    venue: str, kind: str | None, extra: bool = False
) -> VenueInfo | None:
    """Most specific (longest) table name contained in the normalized venue.

    A contained name may only be followed by a year, volume or the abbreviation,
    and the rest of the string must not name the other venue kind.
    """
    norm = _norm_venue(venue)
    padded = f" {norm} "
    hits: list[tuple[int, VenueInfo]] = []
    for key, v in _indexes(extra)[2]:
        pos = padded.find(f" {key} ")
        if pos < 0:
            continue
        before = padded[:pos].split()
        after = padded[pos + len(key) + 2 :].split()
        abbr_words = set(normalize_title(v.abbr).split())
        if not all(w in abbr_words or _TRAILING_OK.match(w) for w in after):
            continue
        if _OTHER_KIND_WORDS[v.kind] & set(before):
            continue
        hits.append((len(key), v))
    if not hits:
        return None
    best = max(n for n, _ in hits)
    cands = list({v.dblp_prefix: v for n, v in hits if n == best}.values())
    if len({v.abbr for v in cands}) > 1:
        return None
    return _pick(cands, kind)


def _is_workshop_or_track(venue: str, v: VenueInfo) -> bool:
    """Workshops and tracks co-located with a venue are not the venue itself."""
    if "workshop" in normalize_title(venue) and not any(
        "workshop" in normalize_title(n) for n in _names(v)
    ):
        return True
    # "ICSE-SEIP", "ICSE-NIER": the abbreviation followed by "-" and letters.
    track = rf"(?<![A-Za-z0-9]){re.escape(v.abbr)}-[A-Za-z]"
    return re.search(track, venue) is not None


def _match_in(venue: str, kind: str | None, extra: bool) -> VenueInfo | None:
    by_text = _indexes(extra)[1]
    for norm in (normalize_title(venue), _norm_venue(venue)):
        if norm in by_text:
            return _pick(by_text[norm], kind)
    return _match_contained(venue, kind, extra) or _match_abbr_in_text(
        venue, kind, extra
    )


def _match_text(venue: str, kind: str | None) -> VenueInfo | None:
    """ccf.csv first (unchanged behaviour), then ccf_extra.csv for the rest."""
    return _match_in(venue, kind, False) or _match_in(venue, kind, True)


def _by_stored_abbr(rows: list[VenueInfo], venue: str | None) -> VenueInfo | None:
    want = normalize_title(venue or "")
    return next((v for v in rows if want and normalize_title(v.abbr) == want), None)


def ccf_lookup(paper: Paper) -> VenueInfo | None:
    if paper.dblp_key:
        prefix = "/".join(paper.dblp_key.split("/")[:2])
        if prefix in PACM_PREFIXES and paper.venue:
            # PACM proceedings of a CCF conference: the stored abbreviation names it
            v = _by_stored_abbr(
                [
                    r
                    for r in (*load_table(), *load_extra_table())
                    if r.kind == "conference"
                ],
                paper.venue,
            )
            if v is not None:
                return v
        rows = _by_prefix().get(prefix)
        if rows:
            # a prefix holding several venues (conf/ccs: CCS, AsiaCCS): the stored one
            return _by_stored_abbr(rows, paper.venue) or rows[0]
    if not paper.venue:
        return None
    v = _match_text(paper.venue, paper.venue_kind)
    if v is None or _is_workshop_or_track(paper.venue, v):
        return None
    return v
