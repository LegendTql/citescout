"""Which results are written into a paper without the author looking
(one-click citing; design: one-click-cite-design.md).

One rule over the verdicts the workflow already made (no further model call):

- certain:   the key is already in the draft's .bib (`reuse_existing`), or a named
             thing whose paper the judge chose as the reference for it
             (`origin_check`; with that check off: identified and verified in code):
             that one paper;
- tool page: a named tool / dataset / documentation with no paper: its official page;
- likely:    an open claim: the candidates the judge rated as supporting it (for
             a claim, a fact or a body of earlier work, only when the judge's
             quote shares its key words beyond the paper's own subject:
             `quote_states_claim`; for a category, when the quote or title names
             the category: `quote_shows_member`), the works the paper names
             elsewhere first, then in rank order (a category's well-cited members
             before its little-cited ones: `_ordered_picks`), at most as many as
             the spot itself asks for (3 for a claim that needs support, 5 for
             examples of a class, 7 in the introduction or related work) and never
             more than MAX_LIKELY (7);
- (nothing): everything else (check needed, needs full text, only partial support,
             nothing found, an early `refining` result). Never written; the report
             lists it with its suggestions for the author to review.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Literal

from citescout.slot_models import PageSuggestion, SlotCandidate, SlotResult

AutoReason = Literal["", "certain", "tool page", "likely"]

# a claim's quote must share this many of the claim's key words (fewer when the
# claim has fewer). Measured on the first whole-paper result: of 40 claim citations
# it drops 21 the reviewers judged weak or wrong and none they judged justified
CLAIM_QUOTE_MIN = 2
_STOP = frozenset(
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
        "by",
        "from",
        "at",
        "is",
        "are",
        "be",
        "as",
        "that",
        "this",
        "it",
        "its",
        "their",
        "which",
        "into",
        "than",
        "or",
        "not",
        "can",
        "more",
        "most",
        "such",
        "these",
        "those",
        "using",
        "use",
        "used",
        "based",
        "via",
        "over",
        "under",
        "between",
        "we",
        "our",
        "also",
        "have",
        "has",
        "been",
        "was",
        "were",
        "do",
        "does",
        "how",
        "what",
        "when",
        "where",
        "why",
        "both",
        "each",
        "other",
        "any",
        "all",
        "many",
        "may",
    ]
)


# endings taken off before the cut, longest first ("indexes" and "index", "decoding"
# and "decode", "graphs" and "graph" give one key word)
_ENDINGS = ("ings", "ing", "ions", "ion", "ers", "er", "ies", "es", "ed", "s")


def _stem(word: str) -> str:
    """A light stem: one ending off (not below three letters, not the "s" of
    "-ss"), then a final "e", then the first six letters."""
    for end in _ENDINGS:
        if word.endswith(end) and len(word) - len(end) >= 3:
            if end == "s" and word.endswith("ss"):
                break
            word = word[: -len(end)] + ("y" if end == "ies" else "")
            break
    if word.endswith("e") and len(word) > 3:
        word = word[:-1]
    return word[:6]


def key_words(text: str | None) -> set[str]:
    """Content words of `text`, lightly stemmed (`_stem`). A hyphenated word stays one
    word ("tree-based" is not "tree": a method that keeps its index in a tree is not
    a tree-based method; measured on the whole-paper runs, splitting wrote such
    members)."""
    return {
        _stem(w)
        for w in re.findall(r"[a-z][a-z0-9-]+", (text or "").lower())
        if w not in _STOP and len(w) > 2
    }


def _topic_words() -> set[str]:
    """Key words of the paper's own title: its subject, which a quote on the same
    subject shares without stating anything ("large language models")."""
    from citescout.pipeline.paper_memory import current_memory

    mem = current_memory()
    return key_words(mem.title) if mem is not None else set()


def quote_states_claim(evidence: str | None, slot) -> bool:
    """Does the judge's quote say what the claim says? It must share CLAIM_QUOTE_MIN
    of the key words of what the spot asks for (`property`), not counting the
    thing's own name nor the paper's own subject (its title's words). A quote about
    another subject ("we propose DeepSketch, a reference search technique" for
    "choosing bases is NP-hard"), or one sharing only the paper's subject, does not."""
    if not slot.property.strip():
        return True
    want = key_words(slot.property) - key_words(slot.thing) - _topic_words()
    if not want:
        return False  # the claim says nothing beyond the paper's subject
    return len(want & key_words(evidence)) >= min(CLAIM_QUOTE_MIN, len(want))


def quote_names_work(evidence: str | None, title: str, slot) -> bool:
    """A paper for a "prior works" phrase ("prior works show that delta compression
    is effective"): one of a body of earlier work, which the judge rated as
    supporting the phrase. Its quote or title shares a key word of what the spot asks
    (`property`), not counting the thing's name nor the paper's own subject. The test
    of a claim (CLAIM_QUOTE_MIN words) refused papers of exactly that work whose quote
    tells their own contribution in other words."""
    if not slot.property.strip():
        return True
    want = key_words(slot.property) - key_words(slot.thing) - _topic_words()
    if not want:
        return False  # the phrase says nothing beyond the paper's subject
    return bool(want & (key_words(evidence) | key_words(title)))


def quote_shows_member(evidence: str | None, title: str, slot) -> bool:
    """A category's member: its quote or title names the category (one key word of
    the anchor, "entropy coding" -> "entropy"); a paper on a neighbouring subject
    that the judge let through does not."""
    want = key_words(slot.anchor_text) - _topic_words()
    if not want:
        return True
    return bool(want & (key_words(evidence) | key_words(title)))


RECENT_YEARS = 3  # "recent": at most this many years before the newest candidate
# a category's members are representative works ("2-5 representative works"):
# members with at least this many citations come first, the others only when too
# few of those fit. Measured on the labelled whole-paper runs: the members readers
# called wrong had a median of 11 citations, the right ones 301; but in top systems
# papers authors often cite the closest and newest works, little cited yet
# (docs/research/2026-12-23-citation-placement-study.md), so the count orders the
# members and no longer excludes any.
MIN_MEMBER_CITES = 50


def _cites(c: SlotCandidate) -> int:
    return c.rec.paper.citation_count or 0


def paper_pool(results: Iterable[SlotResult]) -> frozenset[str]:
    """The keys the run writes for named things (`certain`): the works the paper
    itself discusses by name. A sentence about earlier work on the same subject ("prior
    works demonstrate that delta compression ...") most likely means them, so they
    come first among an open spot's supporting papers (`_ordered_picks`); they still
    need the judge's "supports" there, like every other paper."""
    return frozenset(
        k for r in results if r.auto_reason == "certain" for k in r.auto_keys
    )


def _ordered_picks(
    res: SlotResult, picks: list[SlotCandidate], pool: frozenset[str] = frozenset()
) -> list[SlotCandidate]:
    """The order of an open spot's supporting papers: the works the paper names
    elsewhere first (`paper_pool`), then the rest in this order. A body of earlier work
    ("prior works on X"): the ranking's order (best fit; it puts top venues and
    much-cited work first among equals). A category: the members with at least
    MIN_MEMBER_CITES citations, most cited first (the classics a reader expects),
    with at least one recent work among the first `need_max` when there is one; then
    the little-cited members the paper names elsewhere (its own niche), in the
    ranking's order; other little-cited members are not written. Recent: published at most
    RECENT_YEARS before the newest candidate of the spot (the run's cutoff, or this
    year). Equal counts keep the ranking's order."""
    out = _ordered_by_kind(res, picks, pool)
    if not pool:
        return out
    named = [c for c in out if candidate_key(c) in pool]
    return named + [c for c in out if candidate_key(c) not in pool]


def _ordered_by_kind(
    res: SlotResult, picks: list[SlotCandidate], pool: frozenset[str] = frozenset()
) -> list[SlotCandidate]:
    years = [c.rec.paper.year for c in res.candidates if c.rec.paper.year]
    if not years or res.slot.reason not in ("prior_work", "category"):
        return picks
    newest = max(years)

    def recent(c: SlotCandidate) -> bool:
        return (c.rec.paper.year or 0) >= newest - RECENT_YEARS

    if res.slot.reason == "prior_work":
        return picks
    # little-cited members: authors pick them in their own niche (works they cite
    # elsewhere too), not as examples of a broad field; written as examples of
    # "attention" or "AllReduce", 17 of a replay's 35 wrong citations were such works
    # (docs/research/2026-12-23-citation-study-wave2.md, "Which works")
    few = [
        c for c in picks if _cites(c) < MIN_MEMBER_CITES and candidate_key(c) in pool
    ]
    picks = sorted(
        (c for c in picks if _cites(c) >= MIN_MEMBER_CITES), key=_cites, reverse=True
    )
    room = max(1, res.slot.need_max)
    head = picks[:room]
    if not any(recent(c) for c in head):
        later = next((c for c in picks[room:] if recent(c)), None)
        if later is not None:
            rest = [c for c in picks[room:] if c is not later]
            picks = [*head[:-1], later, head[-1], *rest]
    return picks + few


MAX_LIKELY = 7  # papers written for one open claim, at most
MAX_PER_SENTENCE = 15  # citations one sentence carries, counting those it has
# spots that have one work to identify; the others are open claims
NAMED_KINDS = frozenset({"name", "term", "authors", "described_work"})

_BIB_KEY = re.compile(r"@\w+\s*\{\s*([^,\s]+)\s*,")


def page_key(page: PageSuggestion) -> str | None:
    """The cite key of a page suggestion (the key of its BibTeX entry)."""
    m = _BIB_KEY.search(page.bibtex or "")
    return m.group(1) if m else None


def candidate_key(c: SlotCandidate) -> str:
    """The key to cite for a candidate: the draft's own key for it, else its new one."""
    return c.existing_bib_key or c.rec.cite_key


def auto_pick(
    res: SlotResult,
    on: bool = True,
    origin: bool = True,
    pool: frozenset[str] = frozenset(),
) -> tuple[list[str], AutoReason]:
    """The keys to cite at this slot without review, and why ("" and [] for none).
    `origin`: a named thing needs the judge's choice (`slots.origin_check`). `pool`:
    the works the paper names elsewhere (`paper_pool`)."""
    if not on or res.refining:
        return [], ""
    if res.status == "reuse_existing":
        key = res.existing_key or next(
            (c.existing_bib_key for c in res.candidates if c.existing_bib_key), None
        )
        return ([key], "certain") if key else ([], "")
    if res.status == "found" and res.candidates:
        # what the spot attaches to decides, not its role: "prior systems apply X"
        # (a class, compared with) is an open claim whatever its role says; only a
        # name, a term, authors or a described study has ONE paper to identify
        if res.slot.attaches_to in NAMED_KINDS:
            top = res.candidates[0]
            # the judge chose its reference (`origin_check`): a name or a term by
            # what introduced it, authors or a described study by who wrote it and
            # what it did (a surname alone matches papers on any subject)
            sure = top.origin is True if origin else top.identity == "verified"
            if sure and top.property_confirmed is not False:
                return [candidate_key(top)], "certain"
            return [], ""
        # an open claim: the papers the judge rated as supporting it, best first
        # (a category's well-cited members first: MIN_MEMBER_CITES)
        picks = [
            c
            for c in res.candidates
            if c.rec.verdict == "supports"
            and c.property_confirmed is not False
            and quote_fits(c, res.slot)
        ]
        ordered = _ordered_picks(res, picks, pool)
        if res.slot.reason == "prior_work" and any(
            candidate_key(c) in pool for c in ordered
        ):
            # the owner's rule: a "prior works" phrase or a precedent stands for the
            # works the paper names elsewhere on that topic; search results only
            # when there are none (they filled the room up to 5 next to them, and
            # were most of a replay's wrong citations at such phrases)
            ordered = [c for c in ordered if candidate_key(c) in pool]
        keys = list(dict.fromkeys(candidate_key(c) for c in ordered))
        keys = keys[: min(MAX_LIKELY, max(1, res.slot.need_max))]
        return (keys, "likely") if keys else ([], "")
    if res.status == "needs_non_paper_source" and res.pages:
        if not res.pages[0].verified:
            return [], ""  # a web search result nothing confirmed: the author decides
        key = page_key(res.pages[0])
        return ([key], "tool page") if key else ([], "")
    return [], ""


def quote_fits(c: SlotCandidate, slot) -> bool:
    """The judge's quote for an open spot says what the spot asks: a claim or a fact
    shares its key words (`quote_states_claim`); a paper of a body of earlier work
    shares one (`quote_names_work`); a category's member names the category
    (`quote_shows_member`)."""
    if slot.reason == "category":
        return quote_shows_member(c.rec.evidence, c.rec.paper.title, slot)
    if slot.reason == "prior_work":
        return quote_names_work(c.rec.evidence, c.rec.paper.title, slot)
    if slot.attaches_to in ("claim", "fact"):
        return quote_states_claim(c.rec.evidence, slot)
    return True


def mark_auto(
    res: SlotResult, on: bool, origin: bool = True, pool: frozenset[str] = frozenset()
) -> SlotResult:
    """`res` with `auto_keys` / `auto_reason` set (in place; none when `on` is off)."""
    res.auto_keys, res.auto_reason = auto_pick(res, on, origin, pool)
    return res


def auto_nodes(res: SlotResult) -> list[tuple[str, str, str]]:
    """(index node, key, title) of the chosen candidates that are index papers."""
    out = []
    for c in res.candidates:
        key = candidate_key(c)
        p = c.rec.paper
        if key in res.auto_keys and p.index_id is not None:
            out.append((f"p:{p.index_id}", key, p.title))
    return out


def sentence_picks(
    results: list[SlotResult], room: int
) -> tuple[dict[int, list[str]], list[tuple[SlotResult, list[str]]]]:
    """Which chosen keys of one sentence's spots are written when `room` more
    citations fit (`MAX_PER_SENTENCE` minus those the sentence already has):
    (id(result) -> keys to write, [(result, keys left out)]).

    Named things and tool pages first, in the order of the spots; then the papers of
    the open claims rank by rank (every claim's best, then every claim's second, ...),
    so no spot is emptied to fill another. A key counts once however many spots of
    the sentence chose it."""
    keep: dict[int, list[str]] = {id(r): [] for r in results}
    seen: set[str] = set()

    def take(r: SlotResult, key: str) -> None:
        if key in seen:  # already written for another spot of the sentence
            return
        if len(seen) < room:
            seen.add(key)
            keep[id(r)].append(key)

    for r in results:
        if r.auto_reason != "likely":
            for key in r.auto_keys:
                take(r, key)
    likely = [r for r in results if r.auto_reason == "likely"]
    for rank in range(max((len(r.auto_keys) for r in likely), default=0)):
        for r in likely:
            if rank < len(r.auto_keys):
                take(r, r.auto_keys[rank])
    cut = []
    for r in results:
        left = [k for k in r.auto_keys if k not in seen]
        if left:
            cut.append((r, left))
    return keep, cut
