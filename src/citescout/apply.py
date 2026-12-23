"""One-click citing on the command line: turn a scan's results into edits of the
paper's .tex files and its .bib, write them (backup first), report, undo.

- `plan_citations`: from the scan report (every slot result carries the engine's
  choice, `auto_keys`), the new text of each .tex file and of the .bib, plus what was
  inserted, skipped (uncertain) and not placed.
- `write_plan`: backup to `<root>/.citescout/backup/<time>/`, then write; a file that
  changed on disk since it was read is left alone.
- `undo`: restore the latest backup.
- `report_md`: every inserted citation (sentence, paper, why), every skipped spot.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from citescout.evaluation.latex import bib_resources, parse_bib
from citescout.models import Paper
from citescout.pipeline.auto import (
    MAX_LIKELY,
    MAX_PER_SENTENCE,
    NAMED_KINDS,
    candidate_key,
    page_key,
    quote_fits,
    sentence_picks,
)
from citescout.pipeline.bibtex import versions_of_one_work
from citescout.pipeline.slots import FLOAT_PARTS
from citescout.place import (
    DocIndex,
    _paragraph,
    apply_edits,
    cite_edit,
    cited_keys,
    locate,
    mask_dead_text,
    spot_point,
)
from citescout.scan import ScanPlan, ScanReport
from citescout.slot_models import PageSuggestion, SlotCandidate, SlotResult

STATE_DIR = ".citescout"
NEW_BIB = "references.bib"
_NATBIB = re.compile(r"\\cite[pt]\*?(?:\[[^\]]*\])*\{")
_PLAIN = re.compile(r"\\cite\*?(?:\[[^\]]*\])*\{")
_COMMENT = re.compile(r"(?<!\\)%.*")


@dataclass
class Inserted:
    file: str
    line: int
    sentence: str
    anchor: str
    key: str
    title: str
    reason: str  # certain | tool page | likely
    why: str  # the evidence shown to the author
    new_entry: bool  # a BibTeX entry was added for it
    approximate: bool = False  # the sentence was found by fuzzy matching
    node: str | None = None  # the index paper ("p:123"), when it is one
    url: str = ""  # a tool page's address


@dataclass
class Skipped:
    file: str
    line: int
    sentence: str
    anchor: str
    status: str
    suggestions: list[str] = field(default_factory=list)
    note: str = ""


@dataclass
class CitePlan:
    root: Path
    texts: dict[str, str]  # relative path -> new text (changed files only)
    originals: dict[str, str]  # relative path -> text as read (changed files only)
    bib_file: str | None  # relative path of the .bib written to (None: nothing to add)
    bib_created: bool
    inserted: list[Inserted]
    skipped: list[Skipped]
    unplaced: list[Skipped]
    notes: list[str]
    command: str = "cite"
    # chosen papers left out because their sentence would pass MAX_PER_SENTENCE, or
    # because the items of a list are cited one by one (the general term is not)
    trimmed: list[Skipped] = field(default_factory=list)
    # what only the author can give: the source of a number or reported fact, the
    # reference of the paper's own or unnamed artefacts
    supply: list[Skipped] = field(default_factory=list)
    # a "prior works" phrase: the other works confirmed for it, beyond those written
    more: list[Skipped] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.texts


def read_raw(root: Path, rel: str) -> str | None:
    """The file's text with its line endings as on disk; None when it is not UTF-8
    (such a file is never written)."""
    try:
        return (root / rel).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def cite_command(texts: list[str]) -> str:
    """`citep` when the draft cites with natbib's \\citep / \\citet and never with a
    plain \\cite; else `cite`."""
    body = "\n".join(_COMMENT.sub("", t) for t in texts)
    return "citep" if _NATBIB.search(body) and not _PLAIN.search(body) else "cite"


def choose_bib(
    files: dict[str, str], flat: str, given: str | None
) -> tuple[str | None, bool, str]:
    """(the .bib to add entries to, whether it must be created, a note).
    `given`: the user's --bib (a project-relative path). Otherwise the one file the
    paper's \\bibliography names; several: an error (the user chooses); none:
    `references.bib` is created."""
    bibs = sorted(
        f for f in files if f.endswith(".bib") and not f.startswith("__extra__/")
    )
    if given is not None:
        return given, given not in files, ""
    named = []
    for name in bib_resources(flat):
        base = name if name.endswith(".bib") else f"{name}.bib"
        hit = [b for b in bibs if b == base or b.endswith("/" + base)]
        named += hit[:1]
    named = list(dict.fromkeys(named))
    if len(named) == 1:
        return named[0], False, ""
    if len(named) > 1 or (not named and len(bibs) > 1):
        many = ", ".join(named or bibs)
        raise ValueError(
            f"the paper has several .bib files ({many}); choose one with --bib"
        )
    if len(bibs) == 1:
        return (
            bibs[0],
            False,
            f"{bibs[0]} is not named by \\bibliography; entries added to it",
        )
    return (
        NEW_BIB,
        True,
        f"no .bib found: {NEW_BIB} is created; add \\bibliography{{references}} to the paper",
    )


def _fold(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


# a sentence the paper could be cited in again: (file, line, sentence, top section)
Mention = tuple[str, int, str, str]
_ENUM_CUE = re.compile(
    r"\b(?:including|such as|namely|ranging from|e\.g\.|i\.e\.)|:", re.IGNORECASE
)
_TITLE_HEAD = re.compile(r"\s*(?::| - | \u2014 | \u2013 )")
FACT_NOTE = "a number or a reported fact: give its source (often not a paper)"
OWN_NOTE = "your own or an unnamed artefact: only you can give its reference"
AGAIN_SECTION = "cited again: its first mention in this section"
AGAIN_LABEL = "cited again: where it is defined"
AGAIN_FLOAT = "cited again: in a figure or table"
SUPPLY_TEXT = (
    "CiteScout does not write these: the source of a number or of a reported fact is "
    "often a report, a post or a web page that only you know, and your own artefacts "
    "are yours to reference."
)


def umbrella_spots(sentence: str, chosen: list[SlotResult]) -> list[SlotResult]:
    """The open spot that only introduces a list whose items are cited themselves:
    "ANN algorithms ..., including hashing-based [..], graph-based [..]" or "a line
    of work keeps indexes fresh: SPFresh [..] splits ..., and Quake [..] ...". The
    general term before the list is not cited too (authors cite the items)."""
    order = sorted(chosen, key=lambda r: r.slot.span[0])
    for i, r in enumerate(order):
        later = order[i + 1 :]
        if r.auto_reason != "likely" or len(later) < 2:
            continue
        if _ENUM_CUE.search(sentence[r.slot.span[1] : later[0].slot.span[0]]):
            return [r]
    return []


MORE_WORKS = 10  # other works listed for a "prior works" phrase, at most
MORE_NOTE = "more works on what the phrase stands for, confirmed but not written"


def more_works(res: SlotResult, written: set[str]) -> list[str]:
    """The works confirmed for a "prior works" phrase that were not written (the
    spot writes up to its count; the author may add these): "key: title (year)"."""
    out = []
    for c in res.candidates:
        key = candidate_key(c)
        if (
            key not in written
            and c.rec.verdict == "supports"
            and c.property_confirmed is not False
            and quote_fits(c, res.slot)
        ):
            year = f" ({c.rec.paper.year})" if c.rec.paper.year else ""
            out.append(f"{key}: {c.rec.paper.title}{year}")
    return list(dict.fromkeys(out))[:MORE_WORKS]


def _stands_for(
    res: SlotResult, named: dict[str, Inserted], keys: list[str]
) -> dict[str, Inserted]:
    """The named works a "prior works" phrase stands for (`refers_to`) that were
    cited before it, by key: they are cited at the phrase with the key they got."""
    if res.slot.reason != "prior_work" or not res.slot.refers_to:
        return {}
    by_name = {_fold(n): one for n, one in named.items()}
    out: dict[str, Inserted] = {}
    for n in res.slot.refers_to:
        one = named.get(n) or by_name.get(_fold(n))
        if one is not None and one.key not in keys:
            out.setdefault(one.key, one)
    return out


def work_name(title: str) -> str:
    """The name a paper goes by, when its title starts with one ("FastCDC: a Fast
    and Efficient ..."): up to three words before the colon or dash; else ""."""
    parts = _TITLE_HEAD.split(title.strip(), maxsplit=1)
    head = parts[0].strip() if len(parts) == 2 else ""
    return head if 3 <= len(head) <= 40 and len(head.split()) <= 3 else ""


def name_span(sentence: str, name: str) -> tuple[int, int] | None:
    """Where `name` stands in `sentence` as a whole name (not inside "FM-Delta" or
    "FM++" for "FM"). An everyday word ("Quake") counts only inside the sentence,
    where its capital shows that it is a name."""
    if not name:
        return None
    plain = name.isalpha() and name[1:].islower()
    for m in re.finditer(r"(?<![\w+-])" + re.escape(name) + r"(?![\w+]|-\w)", sentence):
        if plain and not sentence[: m.start()].strip():
            continue
        return m.span()
    return None


def mentions_of(plan: ScanPlan) -> list[Mention]:
    """The sentences of a scan that may carry a citation, in reading order."""
    out = []
    for chunk in plan.chunks:
        for i in chunk:
            if i < len(plan.positions):
                s = plan.sentences[i]
                out.append((plan.positions[i][0], plan.positions[i][1], s.text, s.top))
    return out


def work_id(c: SlotCandidate | None, page: PageSuggestion | None) -> str:
    """What a chosen key stands for, the same for two records of one work: a paper
    by its title (letters and digits only) and first author's surname; a web page by
    its address without scheme, "www." and a final slash; "" for the draft's own key."""
    if c is not None:
        p = c.rec.paper
        first = (p.authors[0].split()[-1] if p.authors else "") if p.title else ""
        return f"paper:{_fold(p.title)}:{_fold(first)}" if p.title else ""
    if page is not None:
        u = re.sub(r"^https?://(?:www\.)?", "", page.url.strip().lower()).rstrip("/")
        return f"page:{u}"
    return ""


def _append_entries(bib_text: str, entries: dict[str, str]) -> tuple[str, list[str]]:
    """`bib_text` with the entries whose key it does not hold yet, and those keys."""
    have = {k.lower() for k in parse_bib(bib_text)}
    add = [(k, e) for k, e in entries.items() if k.lower() not in have]
    if not add:
        return bib_text, []
    nl = "\r\n" if "\r\n" in bib_text else "\n"
    out = bib_text
    if out and not out.endswith(("\n", "\r\n")):
        out += nl
    for _k, entry in add:
        if out.strip():
            out += nl
        out += entry.strip().replace("\r\n", "\n").replace("\n", nl) + nl
    return out, [k for k, _ in add]


# roles of a named thing that the paper itself uses or compares its results with
# (`CiteSlot.role`): such a mention is cited where a section first meets the name
OWN_USE_ROLES = frozenset({"use", "baseline"})


def _is_label(sentence: str, name: str) -> bool:
    """`sentence` opens with `name` as a label: "ZipNN: groups ...", "ZipNN (ours):",
    or a variant of it in a list of baselines, "ZipNN vanilla:" (up to three words
    between the name and the colon)."""
    if not name.strip():
        return False
    return bool(
        re.match(
            r"\s*" + re.escape(name.strip()) + r"(?:[ \t]+[\w.+-]+){0,3}"
            r"\s*(?:\([^)]*\))?\s*:",
            sentence,
        )
    )


def plan_citations(
    report: ScanReport,
    root: Path,
    files: dict[str, str],
    flat: str,
    *,
    bib: str | None = None,
    command: str | None = None,
    mentions: list[Mention] | None = None,
) -> CitePlan:
    """The edits for every slot result that carries `auto_keys`. `files`: the project
    as the scan read it (used to find the .bib); the .tex texts are read again from
    disk with their own line endings. `mentions` (`mentions_of(plan)`): with them, a
    named system that was cited is cited again at its first mention in each further
    section and where it is defined ("ZipNN: groups ..."), with the key it has."""
    notes: list[str] = []
    raw: dict[str, str | None] = {}
    index: dict[str, DocIndex] = {}

    def text_of(rel: str) -> str | None:
        if rel not in raw:
            raw[rel] = read_raw(root, rel)
            if raw[rel] is None:
                notes.append(f"{rel}: not readable as UTF-8; left unchanged")
        return raw[rel]

    cmd = command or cite_command([t for f, t in files.items() if f.endswith(".tex")])
    # (file, at) -> ordered keys; `at` in the original text
    spots: dict[tuple[str, int], list[Inserted]] = {}
    seen_in_sentence: dict[tuple[str, int, int], set[str]] = {}
    entries: dict[str, str] = {}
    key_of: dict[str, str] = {}  # cite key -> the work it stands for in this run
    first_key: dict[str, str] = {}  # work -> the key it was first cited by
    chosen_papers: list[tuple[str, Paper]] = []  # (work, paper) of each work chosen
    new_key: dict[str, bool] = {}  # key -> it needs a new .bib entry
    # keys of the user's own .bib files, lowercase (BibTeX keys ignore case): a NEW
    # entry under such a key would be dropped as a duplicate and the citation would
    # silently point at the user's other paper
    own_keys = {
        k.lower()
        for name, text in files.items()
        if name.endswith(".bib")
        for k in parse_bib(text)
    }
    clashes: set[str] = set()
    taken_keys: set[str] = set()
    web_down: dict[str, int] = {}  # outside source -> spots searched without it
    llm_down = 0  # spots made while a model call failed
    defects: set[str] = set()  # tools that failed because of a bug
    defect_spots = 0
    skipped: list[Skipped] = []
    unplaced: list[Skipped] = []
    trimmed: list[Skipped] = []
    supply: list[Skipped] = []
    more: list[Skipped] = []
    term_key: dict[str, str] = {}  # a general term -> the one key it is cited by
    last_at: dict[str, tuple[str, int]] = {}  # key -> (file, number of the sentence)
    named: dict[str, Inserted] = {}  # a named system -> how it was first cited
    top_of = {(f, ln): top for f, ln, _, top in mentions or []}
    cited_in: set[tuple[str, str]] = set()  # (name, top section) cited by the scan
    written_in: set[tuple[str, str]] = set()  # (key, top section) written there
    # (file, start of the paragraph) -> the keys written there for named things
    in_paragraph: dict[tuple[str, int], set[str]] = {}
    # captions and tables: each is a place of its own where the reader meets a name
    float_at = {(it.file, it.line) for it in report.items if it.part in FLOAT_PARTS}
    repeats = 0
    paragraph_repeats = 0
    mentions_left = 0  # mentions of a cited work that take nothing from it
    for item_no, item in enumerate(report.items):
        # at most MAX_PER_SENTENCE citations in one sentence, counting its own
        keep: dict[int, list[str]] = {}
        chosen = [r for r in item.slot_results if r.auto_keys]
        umbrellas = umbrella_spots(item.sentence, chosen)
        chosen = [r for r in chosen if not any(r is u for u in umbrellas)]
        for res in umbrellas:
            titles = {candidate_key(c): c.rec.paper.title for c in res.candidates}
            trimmed.append(
                Skipped(
                    item.file, item.line, item.sentence, res.slot.anchor_text,
                    res.status, [f"{k}: {titles.get(k, '')}" for k in res.auto_keys],
                    "the items of the list after it are cited one by one",
                )
            )  # fmt: skip
        if chosen or umbrellas:
            have = 0
            text = text_of(item.file)
            if text is not None:
                idx = index.get(item.file)
                if idx is None:
                    idx = index[item.file] = DocIndex(mask_dead_text(text))
                got = locate(idx, item.sentence, item.line)
                if got is not None:
                    have = len(cited_keys(idx.text[got[0].start : got[0].end]))
            keep, cut = sentence_picks(chosen, MAX_PER_SENTENCE - have)
            keep.update({id(u): [] for u in umbrellas})
            for res, keys in cut:
                titles = {candidate_key(c): c.rec.paper.title for c in res.candidates}
                titles.update({page_key(p) or "": p.title for p in res.pages})
                trimmed.append(
                    Skipped(
                        item.file, item.line, item.sentence, res.slot.anchor_text,
                        res.status, [f"{k}: {titles.get(k, '')}" for k in keys],
                        f"the sentence would pass {MAX_PER_SENTENCE} citations",
                    )
                )  # fmt: skip
        for res in item.slot_results:
            anchor = res.slot.anchor_text
            for d in res.degraded:
                if d.startswith("web:"):
                    web_down[d[4:]] = web_down.get(d[4:], 0) + 1
            if "llm" in res.degraded:
                llm_down += 1
            if any(d.startswith("defect:") for d in res.degraded):
                defects.update(d[7:] for d in res.degraded if d.startswith("defect:"))
                defect_spots += 1
            if any(res is u for u in umbrellas):
                continue  # listed above: its items carry the citations
            if not res.auto_keys:
                if res.status == "none_needed":
                    continue
                if res.status == "author_must_supply":
                    supply.append(
                        Skipped(
                            item.file, item.line, item.sentence, anchor, res.status,
                            note=OWN_NOTE,
                        )
                    )  # fmt: skip
                    continue
                titles = [
                    f"{candidate_key(c)}: {c.rec.paper.title}"
                    for c in res.candidates[:3]
                ] + [
                    f"{p.title} <{p.url}>"
                    + ("" if p.verified else " (from a web search, not confirmed)")
                    for p in res.pages[:2]
                ]
                if res.slot.attaches_to == "fact":
                    # a number or reported fact: the source is the author's to
                    # give; what was found is listed with it
                    supply.append(
                        Skipped(
                            item.file, item.line, item.sentence, anchor, res.status,
                            titles, FACT_NOTE,
                        )
                    )  # fmt: skip
                    continue
                skipped.append(
                    Skipped(
                        item.file, item.line, item.sentence, anchor, res.status, titles
                    )
                )
                continue
            is_float = item.part in FLOAT_PARTS
            section = top_of.get((item.file, item.line)) or item.file
            # one concept, one source: a general term or a category is cited once
            # in each section ("entropy coding" gets its works where it first stands
            # there); a caption or a table cites only names, wherever they stand
            term = (
                (_fold(res.slot.thing or anchor), section)
                if not is_float
                and (res.slot.attaches_to == "term" or res.slot.reason == "category")
                else None
            )
            if term and term in term_key:
                repeats += 1
                continue
            text = text_of(item.file)
            if text is None:
                unplaced.append(
                    Skipped(
                        item.file,
                        item.line,
                        item.sentence,
                        anchor,
                        res.status,
                        note="file not readable",
                    )
                )
                continue
            # found and placed in the text without comments and disabled blocks (same
            # offsets), so never inside something that is not part of the paper
            idx = index.get(item.file)
            if idx is None:
                idx = index[item.file] = DocIndex(mask_dead_text(text))
            got = locate(idx, item.sentence, item.line)
            if got is None:
                unplaced.append(
                    Skipped(
                        item.file, item.line, item.sentence, anchor, res.status,
                        [*res.auto_keys], "the sentence was not found in the file",
                    )
                )  # fmt: skip
                continue
            span, approx = got
            at = spot_point(idx.text, span, item.sentence, tuple(res.slot.span))
            by_key = {candidate_key(c): c for c in res.candidates}
            # the pages of one spot share one key (the thing's name): the first one,
            # best ranked, is the page the rule chose (`auto_pick`), not the last
            pages: dict[str | None, PageSuggestion] = {}
            for p in res.pages:
                pages.setdefault(page_key(p), p)
            done = seen_in_sentence.setdefault((item.file, span.start, span.end), set())
            paragraph = in_paragraph.setdefault(
                (item.file, _paragraph(idx.text, span.start)[0]), set()
            )
            thing = (res.slot.thing or "").strip()
            keys = list(keep.get(id(res), res.auto_keys))
            # a "prior works" phrase stands for named works the paragraph cites: they
            # come first, with the keys they got, then the works found for it
            stands_for = _stands_for(res, named, keys)
            if stands_for:
                room = max(
                    len(keys), min(res.slot.need_max, len(keys) + len(stands_for))
                )
                keys = [*stands_for, *keys][:room]
            for key in keys:
                c = by_key.get(key)
                page = pages.get(key)
                # the bracket goes on the work's own name when that name stands in
                # the sentence outside the spot ("rolling hashes ..., FastCDC, ...")
                key_at, key_anchor = at, anchor
                name = thing if res.slot.attaches_to == "name" else ""
                if c is not None and not name:
                    name = work_name(c.rec.paper.title)
                where = name_span(item.sentence, name) if name else None
                if where is not None and not (
                    res.slot.span[0] <= where[0] and where[1] <= res.slot.span[1]
                ):
                    key_at = spot_point(idx.text, span, item.sentence, where)
                    key_anchor = name
                # one work, one key: the same paper found as two index records, or
                # the same site under two names, is cited by the key it got first
                ident = work_id(c, page)
                if c is not None:
                    # a preprint and its published version, or a conference paper
                    # and its journal version, are one work: the first key stands
                    same = next(
                        (
                            i
                            for i, p in chosen_papers
                            if i != ident and versions_of_one_work(p, c.rec.paper)
                        ),
                        None,
                    )
                    if same is not None:
                        ident = same
                    elif ident:
                        chosen_papers.append((ident, c.rec.paper))
                if ident:
                    key = first_key.setdefault(ident, key)
                if key in done:
                    continue  # one sentence never cites the same key twice
                # one key, one work: a key that already stands for another paper in
                # this run is not written a second time for a different one
                if ident and key_of.setdefault(key, ident) != ident:
                    clashes.add(key)
                    continue
                # decided where the key is first used: a later record of the same
                # work takes that key (and whether it needs a new .bib entry) as it is
                is_new = new_key.setdefault(
                    key,
                    page is not None or (c is not None and c.existing_bib_key is None),
                )
                if is_new and key.lower() in own_keys:
                    taken_keys.add(key)
                    continue
                # a mention that takes nothing from the work (the paper's own result
                # about it, its own use of it) is cited only where the paper first
                # cites that work: a citation says the sentence comes from there
                if not res.slot.attributes and key in last_at and not is_float:
                    mentions_left += 1
                    continue
                # a name the paper uses or measures against is met once in each top
                # section; its later mentions there are the paper's own use of it
                # and take nothing from it (whatever the analysis said). A "Name:"
                # label is such a mention too. A caption or a table is a place of its
                # own: a reader may look at it without the text around it
                if (
                    not is_float
                    and res.slot.attaches_to in ("name", "term")
                    and res.slot.role in OWN_USE_ROLES
                    and (key, section) in written_in
                ):
                    mentions_left += 1
                    continue
                # within a paragraph a named work is cited once: the sentences after
                # go on describing it (a claim taken from it may cite it again)
                if (
                    not is_float
                    and res.slot.attaches_to in NAMED_KINDS
                    and key in paragraph
                ):
                    paragraph_repeats += 1
                    continue
                done.add(key)
                if not is_float:
                    written_in.add((key, section))
                    last_at[key] = (item.file, item_no)
                    if res.slot.attaches_to in NAMED_KINDS:
                        paragraph.add(key)
                if term:
                    term_key[term] = key
                node, url = None, ""
                if c is not None:
                    title, why = c.rec.paper.title, c.rec.evidence or c.rec.reason
                    new = is_new
                    if c.rec.paper.index_id is not None:
                        node = f"p:{c.rec.paper.index_id}"
                    if new:
                        entries.setdefault(key, c.rec.bibtex)
                elif page is not None:
                    # a page found by the web search says why it was chosen
                    why = page.raw_reference if page.found_by else page.url
                    title, new, url = page.title, True, page.url
                    entries.setdefault(key, page.bibtex)
                elif key in stands_for:  # a named work the phrase stands for
                    first = stands_for[key]
                    title, new, node, url = first.title, False, first.node, first.url
                    why = f"the phrase stands for {first.anchor}, cited before"
                else:  # the draft's own key (reuse_existing without a candidate)
                    title, why, new = "(already in your .bib)", "", False
                one = Inserted(
                    item.file, item.line, item.sentence, key_anchor, key, title,
                    res.auto_reason, why, new, approx,
                    node,
                    url,
                )  # fmt: skip
                spots.setdefault((item.file, key_at), []).append(one)
                if res.auto_reason == "certain" and res.slot.attaches_to == "name":
                    name = thing or anchor.strip()
                    named.setdefault(name, one)
                    if not is_float:
                        cited_in.add((name, top_of.get((item.file, item.line), "")))
            if res.slot.reason == "prior_work":
                extra = more_works(res, set(keys))
                if extra:
                    more.append(
                        Skipped(
                            item.file, item.line, item.sentence, anchor, res.status,
                            extra, MORE_NOTE,
                        )
                    )  # fmt: skip

    # a named system is cited again where a reader meets it anew: at its first
    # mention in each further section, and in each caption or table
    again = 0
    seen_top: set[tuple[str, str]] = set()
    for m_no, (m_file, m_line, m_sent, m_top) in enumerate(mentions or []):
        if (m_file, m_line) in float_at:
            m_top = f"float:{m_file}:{m_line}"
        for name, first in named.items():
            where = name_span(m_sent, name)
            if where is None:
                continue
            label = _is_label(m_sent, name)
            new_section = (name, m_top) not in seen_top and (
                (name, m_top) not in cited_in
            )
            seen_top.add((name, m_top))
            if not new_section:
                continue
            text = text_of(m_file)
            if text is None:
                continue
            idx = index.get(m_file)
            if idx is None:
                idx = index[m_file] = DocIndex(mask_dead_text(text))
            got = locate(idx, m_sent, m_line)
            if got is None:
                continue
            span, approx = got
            done = seen_in_sentence.setdefault((m_file, span.start, span.end), set())
            there = cited_keys(idx.text[span.start : span.end])
            if first.key in done or first.key in there:
                continue
            if len(done) + len(there) >= MAX_PER_SENTENCE:
                continue
            done.add(first.key)
            again += 1
            spots.setdefault(
                (m_file, spot_point(idx.text, span, m_sent, where)), []
            ).append(
                Inserted(
                    m_file, m_line, m_sent, name, first.key, first.title,
                    "certain",
                    AGAIN_FLOAT
                    if m_top.startswith("float:")
                    else AGAIN_LABEL if label else AGAIN_SECTION,
                    False,
                    approx, first.node, first.url,
                )
            )  # fmt: skip
    if again:
        notes.append(
            f"{again} of the citations repeat a named system that was already cited: "
            "at its first mention in a further section, or where it is defined"
        )
    if mentions_left:
        notes.append(
            f"{mentions_left} mentions of a work cited earlier were not cited again: "
            "the sentence says something of the paper's own about it (a result, its "
            "own use of it), nothing taken from that work"
        )
    if repeats:
        notes.append(
            f"{repeats} chosen citations were not written a second time: a general "
            "term or a category is cited once in each section, where it first stands"
        )
    if paragraph_repeats:
        notes.append(
            f"{paragraph_repeats} citations of a named work were not written again in "
            "the same paragraph: the sentences after its first citation go on "
            "describing it"
        )

    n_pages = len(
        {i.key for ins in spots.values() for i in ins if i.reason == "tool page"}
    )
    if n_pages:
        notes.append(
            f"{n_pages} web pages are cited. CiteScout does not open a page, so their "
            ".bib entries carry no access date: add `note = {Accessed: <day>}` if "
            "your venue asks for it"
        )
    if clashes:
        notes.append(
            "not written, because the key already stands for another paper in this "
            "run: " + ", ".join(sorted(clashes))
        )
    if taken_keys:
        notes.append(
            "not written, because your .bib already uses the key for another entry: "
            + ", ".join(sorted(taken_keys))
        )
    for name, n in sorted(web_down.items()):
        notes.append(f"{n} spots were searched without the outside source {name}")
    if llm_down:
        notes.append(
            f"{llm_down} spots were made while a model call failed (unreachable, "
            "timed out or rate-limited), so their results are weaker than usual and "
            "were not kept: run the same command again to do them properly"
        )
    if defect_spots:
        notes.append(
            f"{defect_spots} spots hit an internal error in a search tool "
            f"({', '.join(sorted(defects))}). That is a fault in CiteScout, not "
            '"nothing found": their results were not kept, and the error is in the '
            "log (run with --debug to see it)"
        )
    texts: dict[str, str] = {}
    originals: dict[str, str] = {}
    placed: list[tuple[str, int, int, Inserted]] = []
    by_file: dict[str, list[tuple[int, list[Inserted]]]] = {}
    for (f, at), ins in spots.items():
        by_file.setdefault(f, []).append((at, ins))
    for f, places in by_file.items():
        cur = raw[f]
        assert cur is not None
        # right to left, so the offsets of the spots still to do stay true
        for at, ins in sorted(places, key=lambda x: x[0], reverse=True):
            for n, one in enumerate(ins):
                e = cite_edit(cur, at, one.key, cmd)
                if e is None:
                    continue  # already cited right there (a rerun)
                cur = apply_edits(cur, [e])
                placed.append((f, at, n, one))
        if cur != raw[f]:
            texts[f] = cur
            originals[f] = raw[f]  # type: ignore[assignment]
    inserted = [one for *_, one in sorted(placed, key=lambda x: x[:3])]  # reading order

    bib_file: str | None = None
    created = False
    used = {i.key for i in inserted if i.new_entry}
    need = {k: v for k, v in entries.items() if k in used}
    if need:
        bib_file, created, note = choose_bib(files, flat, bib)
        if note:
            notes.append(note)
        old = "" if created else (read_raw(root, bib_file) or "")
        if not created and read_raw(root, bib_file) is None:
            raise ValueError(f"{bib_file} is not readable as UTF-8")
        new_text, added = _append_entries(old, need)
        if added:
            texts[bib_file] = new_text
            originals[bib_file] = old
        else:
            bib_file = None
    return CitePlan(
        root=root, texts=texts, originals=originals, bib_file=bib_file,
        bib_created=created and bib_file is not None, inserted=inserted,
        skipped=skipped, unplaced=unplaced, notes=notes, command=cmd,
        trimmed=trimmed, supply=supply, more=more,
    )  # fmt: skip


_PLACEHOLDER = re.compile(r"check date|\bTODO\b|\bFIXME\b|\?\?\?", re.IGNORECASE)
_HEADING_CITE = re.compile(
    r"\\(?:sub)*(?:section|paragraph)\*?\s*\{[^{}]*\\cite", re.IGNORECASE
)


def check_plan(plan: CitePlan, bib_texts: dict[str, str]) -> list[str]:
    """What a last look at the planned files finds, as notes for the report (the
    plan is not changed): a key with no .bib entry, a bracket above the limit, a
    placeholder or an address inside a title in a new entry, a citation in a section
    heading, braces that no longer balance. `bib_texts`: every .bib of the project
    as it is on disk, by path."""
    notes: list[str] = []
    bibs = dict(bib_texts)
    bibs.update({f: t for f, t in plan.texts.items() if f.endswith(".bib")})
    have = {k.lower() for text in bibs.values() for k in parse_bib(text)}
    missing: set[str] = set()
    crowded: list[str] = []
    for rel, text in plan.texts.items():
        if not rel.endswith(".tex"):
            continue
        old = plan.originals.get(rel, "")
        if text.count("{") - text.count("}") != old.count("{") - old.count("}"):
            notes.append(f"check `{rel}`: its braces no longer balance as before")
        new_keys = {i.key for i in plan.inserted if i.file == rel}
        masked = mask_dead_text(text)
        for n, line in enumerate(masked.split("\n"), 1):
            for m in re.finditer(r"\\cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]*)\}", line):
                keys = [k.strip() for k in m.group(1).split(",") if k.strip()]
                if not new_keys.intersection(keys):
                    continue
                missing.update(k for k in keys if k.lower() not in have)
                if len(keys) > MAX_LIKELY:
                    crowded.append(f"`{rel}` line {n} ({len(keys)})")
            if _HEADING_CITE.search(line) and new_keys:
                notes.append(f"check `{rel}` line {n}: a citation inside a heading")
    if missing:
        notes.append(
            "check: cited but without a .bib entry: " + ", ".join(sorted(missing))
        )
    if crowded:
        notes.append(
            f"check: more than {MAX_LIKELY} works in one bracket (several spots "
            "share it): " + ", ".join(crowded[:8])
        )
    if plan.bib_file and plan.bib_file in plan.texts:
        new_text = plan.texts[plan.bib_file]
        added = {i.key for i in plan.inserted if i.new_entry}
        for key, entry in parse_bib(new_text).items():
            if key not in added:
                continue
            title = str(entry.get("title", ""))
            if _PLACEHOLDER.search(" ".join(str(v) for v in entry.values())):
                notes.append(f"check the .bib entry `{key}`: it holds a placeholder")
            if re.search(r"https?://", title):
                notes.append(f"check the .bib entry `{key}`: an address in its title")
            if not title.strip():
                notes.append(f"check the .bib entry `{key}`: it has no title")
    return notes


def diff_text(plan: CitePlan) -> str:
    out = []
    for rel in sorted(plan.texts):
        out += difflib.unified_diff(
            plan.originals[rel].splitlines(keepends=True),
            plan.texts[rel].splitlines(keepends=True),
            f"a/{rel}",
            f"b/{rel}",
            n=1,
        )
    return "".join(line if line.endswith("\n") else line + "\n" for line in out)


# -- writing, backup, undo -------------------------------------------------------------


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _state(root: Path) -> Path:
    d = root / STATE_DIR
    d.mkdir(exist_ok=True)
    ignore = d / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n")  # backups and reports are never committed
    return d


def _write_atomic(path: Path, data: bytes) -> None:
    """Replace `path`'s content in one step. A symlinked file keeps its link: the
    file it points to is replaced."""
    if path.is_symlink():
        path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".citescout-tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    if path.exists():
        os.chmod(tmp, path.stat().st_mode & 0o7777)
    os.replace(tmp, path)


def write_plan(plan: CitePlan) -> tuple[list[str], list[str], Path | None]:
    """Back up, then write, all or nothing. Returns (files written, files that kept
    it from writing, the backup folder).

    Nothing is written unless every file is still as it was read: a .tex citing a
    key whose .bib entry could not be added would be worse than no change. The
    backups and the list of what will change are on disk before the first file is
    touched, so `undo` can always put things back; if a write fails part-way, the
    files already written are restored at once."""
    if plan.empty:
        return [], [], None
    order = sorted(plan.texts, key=lambda r: (r != plan.bib_file, r))  # the .bib first
    blocked: list[str] = []
    exists: dict[str, bool] = {}
    for rel in order:
        target = plan.root / rel
        exists[rel] = target.exists()
        before = plan.originals[rel].encode("utf-8")
        if (
            exists[rel]
            and target.read_bytes() != before
            or not exists[rel]
            and not (rel == plan.bib_file and plan.bib_created)
        ):
            blocked.append(rel)
    if blocked:
        return [], blocked, None
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = _state(plan.root) / "backup" / stamp
    n = 1
    while backup.exists():  # two runs in one second
        n += 1
        backup = backup.with_name(f"{stamp}-{n:03d}")
    manifest: dict[str, dict] = {}
    for rel in order:
        before = plan.originals[rel].encode("utf-8")
        if exists[rel]:
            _write_atomic(backup / rel, before)
        manifest[rel] = {
            "created": not exists[rel],
            "before": _sha(before) if exists[rel] else None,
            "after": _sha(plan.texts[rel].encode("utf-8")),
            "done": False,
        }

    def save_manifest() -> None:
        backup.mkdir(parents=True, exist_ok=True)
        _write_atomic(backup / "manifest.json", json.dumps(manifest, indent=1).encode())

    save_manifest()
    written: list[str] = []
    try:
        for rel in order:
            _write_atomic(plan.root / rel, plan.texts[rel].encode("utf-8"))
            manifest[rel]["done"] = True
            save_manifest()
            written.append(rel)
    except OSError:
        # put back what was already written; the caller reports that nothing changed
        failed = [r for r in order if r not in written]
        try:
            for rel in written:
                if manifest[rel]["created"]:
                    (plan.root / rel).unlink(missing_ok=True)
                else:
                    _write_atomic(plan.root / rel, plan.originals[rel].encode("utf-8"))
                manifest[rel]["done"] = False
            save_manifest()
            (backup / "manifest.json").rename(backup / "manifest.undone.json")
        except OSError:
            pass  # `undo` can still finish it from the manifest
        return [], failed, None
    return written, [], backup


def latest_backup(root: Path) -> Path | None:
    base = root / STATE_DIR / "backup"
    if not base.is_dir():
        return None
    live = sorted(
        d for d in base.iterdir() if d.is_dir() and (d / "manifest.json").exists()
    )
    return live[-1] if live else None


def undo(root: Path, force: bool = False) -> tuple[list[str], list[str], Path | None]:
    """Restore the latest backup: (files restored, files left alone because they
    changed since the run, the backup used). A file the run created is removed."""
    backup = latest_backup(root)
    if backup is None:
        return [], [], None
    manifest = json.loads((backup / "manifest.json").read_text())
    restored: list[str] = []
    kept: list[str] = []
    for rel, info in manifest.items():
        if not info.get("done", True):
            continue  # this file was never changed by that run
        target = root / rel
        now = target.read_bytes() if target.exists() else None
        if not force and (now is None or _sha(now) != info["after"]):
            kept.append(rel)
            continue
        if info["created"]:
            target.unlink(missing_ok=True)
        else:
            _write_atomic(target, (backup / rel).read_bytes())
        restored.append(rel)
    if not kept:
        (backup / "manifest.json").rename(backup / "manifest.undone.json")
    return restored, kept, backup


# -- the report ------------------------------------------------------------------------


def _short(text: str, n: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1] + "…"


def report_md(
    plan: CitePlan,
    written: list[str],
    changed: list[str],
    backup: Path | None,
    *,
    dry_run: bool = False,
    cost: str = "",
) -> str:
    ins = [i for i in plan.inserted if dry_run or i.file in written]
    by_reason: dict[str, int] = {}
    for i in ins:
        by_reason[i.reason] = by_reason.get(i.reason, 0) + 1
    head = "would insert" if dry_run else "inserted"
    lines = [
        "# CiteScout: citations " + ("planned (dry run)" if dry_run else "inserted"),
        "",
        f"- Citations {head}: **{len(ins)}** "
        + "("
        + ", ".join(f"{n} {r}" for r, n in sorted(by_reason.items()))
        + ")"
        if ins
        else f"- Citations {head}: **0**",
        f"- Spots left for you (uncertain): **{len(plan.skipped)}**",
        f"- Spots not placed: **{len(plan.unplaced)}**",
    ]
    if plan.supply:
        lines.append(
            f"- For you to supply (numbers, reported facts, your own artefacts): "
            f"**{len(plan.supply)}** (listed below)"
        )
    if plan.trimmed:
        n_cut = sum(len(s.suggestions) for s in plan.trimmed)
        lines.append(
            f"- Chosen but not written, because a sentence would pass "
            f"{MAX_PER_SENTENCE} citations: **{n_cut}** (listed below)"
        )
    if plan.bib_file:
        n_new = len({i.key for i in ins if i.new_entry})
        lines.append(
            f"- New .bib entries: **{n_new}** in `{plan.bib_file}`"
            + (" (file created)" if plan.bib_created else "")
        )
    if cost:
        lines.append(f"- Cost: {cost}")
    if backup is not None:
        lines.append(
            f"- Backup: `{backup.relative_to(plan.root)}`; undo with `citescout cite --undo {plan.root}`"
        )
    if changed:
        lines.append(
            "- **Nothing was written.** These files changed on disk while CiteScout "
            "was working (or could not be written): "
            + ", ".join(f"`{r}`" for r in changed)
            + ". The finished work is kept: run the same command with `--apply`."
        )
    for note in plan.notes:
        lines.append(f"- Note: {note}")
    lines += ["", "## Inserted", ""]
    if not ins:
        lines.append("Nothing.")
    cur = None
    for i in ins:
        if i.file != cur:
            cur = i.file
            lines += [f"### `{cur}`", ""]
        lines.append(
            f"- **line {i.line}** · `\\{plan.command}{{{i.key}}}` after “{_short(i.anchor, 60)}” · *{i.reason}*"
            + (" · new .bib entry" if i.new_entry else " · key already in your .bib")
            + (" · position approximate, please check" if i.approximate else "")
        )
        lines.append(f"  - Paper: {i.title}")
        lines.append(f"  - Sentence: {_short(i.sentence)}")
        if i.why:
            lines.append(f"  - Why: {_short(i.why, 240)}")
    lines += ["", "## Left for you (uncertain results are never written)", ""]
    if not plan.skipped:
        lines.append("Nothing.")
    for s in plan.skipped:
        lines.append(
            f"- `{s.file}` **line {s.line}** · “{_short(s.anchor, 60)}” · {s.status.replace('_', ' ')}"
        )
        lines.append(f"  - Sentence: {_short(s.sentence)}")
        for t in s.suggestions:
            lines.append(f"  - Suggestion: {_short(t, 140)}")
    if plan.trimmed:
        lines += [
            "",
            f"## Not written: the sentence would pass {MAX_PER_SENTENCE} citations",
            "",
        ]
        for s in plan.trimmed:
            lines.append(f"- `{s.file}` **line {s.line}** · “{_short(s.anchor, 60)}”")
            lines.append(f"  - Sentence: {_short(s.sentence)}")
            for t in s.suggestions:
                lines.append(f"  - Left out: {_short(t, 140)}")
    if plan.more:
        lines += [
            "",
            '## More works for "prior works" phrases',
            "",
            (
                "Confirmed by the judge for what the phrase stands for, beyond the "
                "ones written: add the ones you want."
            ),
            "",
        ]
        for s in plan.more:
            lines.append(f"- `{s.file}` **line {s.line}** · “{_short(s.anchor, 60)}”")
            lines.append(f"  - Sentence: {_short(s.sentence)}")
            for t in s.suggestions:
                lines.append(f"  - {_short(t, 140)}")
    if plan.supply:
        lines += [
            "",
            "## For you to supply",
            "",
            SUPPLY_TEXT,
            "",
        ]
        for s in plan.supply:
            lines.append(
                f"- `{s.file}` **line {s.line}** · “{_short(s.anchor, 60)}” · {s.note}"
            )
            lines.append(f"  - Sentence: {_short(s.sentence)}")
            for t in s.suggestions:
                lines.append(f"  - Found, not written: {_short(t, 140)}")
    if plan.unplaced:
        lines += ["", "## Not placed", ""]
        for s in plan.unplaced:
            lines.append(
                f"- `{s.file}` **line {s.line}** · {s.note} · keys: {', '.join(s.suggestions)}"
            )
            lines.append(f"  - Sentence: {_short(s.sentence)}")
    return "\n".join(lines) + "\n"


def find_project_root(paths: list[Path], max_up: int = 4) -> Path:
    """The folder of the paper that `paths` (.tex files or one directory) belong to:
    a directory is itself; for files, the nearest folder at or above them that holds
    a main file (\\documentclass and \\begin{document})."""
    if len(paths) == 1 and paths[0].is_dir():
        return paths[0].resolve()
    parents = [p.resolve().parent for p in paths]
    start = Path(os.path.commonpath([str(p) for p in parents]))
    d = start
    for _ in range(max_up + 1):
        for tex in sorted(d.glob("*.tex")):
            try:
                head = tex.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if "\\documentclass" in head and "\\begin{document}" in head:
                return d
        if d.parent == d:
            break
        d = d.parent
    return start


def spots_json(report: ScanReport) -> str:
    """Every citation spot the run searched (`.citescout/spots.json`): what the sentence
    analysis asked for, what was found and how it was judged, and what was chosen. The
    whole-paper evaluation reads it to tell where each of the authors' citations was
    lost (`evaluation.whole_paper.lost_stages`). Abstracts and quotes are left out."""
    out = []
    for item in report.items:
        if not item.slot_results:
            continue
        spots = []
        for r in item.slot_results:
            spots.append(
                {
                    "reason": r.slot.reason,
                    "attaches_to": r.slot.attaches_to,
                    "anchor": r.slot.anchor_text,
                    "status": r.status,
                    "route": list(r.route),
                    "auto_keys": list(r.auto_keys),
                    "candidates": [
                        {
                            "key": candidate_key(c),
                            "index_id": c.rec.paper.index_id,
                            "doi": c.rec.paper.doi or "",
                            "arxiv": c.rec.paper.arxiv_id or "",
                            "title": c.rec.paper.title,
                            "authors": list(c.rec.paper.authors),
                            "year": c.rec.paper.year,
                            "verdict": c.rec.verdict,
                            "origin": c.origin,
                            "property_confirmed": c.property_confirmed,
                        }
                        for c in r.candidates
                    ],
                    "pages": [
                        {"key": page_key(p), "url": p.url, "title": p.title}
                        for p in r.pages
                    ],
                }
            )
        out.append(
            {
                "file": item.file,
                "line": item.line,
                "sentence": item.sentence,
                "spots": spots,
            }
        )
    return json.dumps(out, indent=1, ensure_ascii=False)


def result_json(
    plan: CitePlan, written: list[str], cost: str = "", before: str = ""
) -> str:
    """The run as data (`.citescout/result.json`): what was inserted and skipped."""
    from dataclasses import asdict

    return json.dumps(
        {
            "command": plan.command,
            "bib_file": plan.bib_file,
            "written": written,
            "cost": cost,
            "before": before,  # the publication cutoff of an experiment ("" for none)
            "inserted": [asdict(i) for i in plan.inserted],
            "skipped": [asdict(s) for s in plan.skipped],
            "unplaced": [asdict(s) for s in plan.unplaced],
            "trimmed": [asdict(s) for s in plan.trimmed],
            "supply": [asdict(s) for s in plan.supply],
            "more": [asdict(s) for s in plan.more],
            "notes": plan.notes,
        },
        indent=1,
        ensure_ascii=False,
    )
