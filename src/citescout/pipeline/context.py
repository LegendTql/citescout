"""Context-first resolver: settle a slot from the author's own draft before any search.

Three local checks, no LLM: the draft's bibliography (a name in an entry's title or
key), how the draft cites the same name elsewhere, and wording that means only the
author can supply the reference ("our previous work", "an in-house simulator").
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel

from citescout.evaluation.latex import (
    CITE_COMMANDS,
    document_title,
    find_main_tex,
    flatten,
    text_macros,
)
from citescout.models import Paper
from citescout.names import has_name_token, name_before
from citescout.names import name_key as _norm
from citescout.scan import (
    bib_entries,
    existing_key,
    paper_of,
    resolve_only,
    top_folder,
)
from citescout.slot_models import CiteSlot, unnamed_role_slot

_CITE = re.compile(
    r"\\(" + "|".join(sorted(CITE_COMMANDS, key=len, reverse=True)) + r")\*?"
    r"(?:\s*\[[^\]]*\])*\s*\{([^{}]*)\}"
)
_NAMEISH = re.compile(r"^(?:[A-Z][\w-]*|[\w-]*\d[\w-]*)$")
_FIRST_PERSON = re.compile(
    r"\bour\s+(?:previous|prior|earlier)\s+"
    r"(?:works?|papers?|systems?|stud(?:y|ies))\b"
    r"|\bwe\s+(?:previously|earlier)\b"
    r"|\bin\s+(?:prior|previous)\s+work,?\s+we\b"
    r"|\bas\s+we\s+(?:showed|have\s+shown|shown|demonstrated|reported|described"
    r"|presented)\s+(?:in|previously|earlier)\b",
    re.IGNORECASE,
)
_FIRST_PERSON_THING = re.compile(r"\b(?:our|we|us|my)\b", re.IGNORECASE)
_FIRST_PERSON_ATTACH = {"described_work", "claim", "fact"}
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")


class ProjectContext(BaseModel):
    entries: dict[str, dict] = {}
    cited_after: dict[str, list[str]] = {}
    own_authors: list[str] = []
    # the paper's own system names: macro expansions used in the title, a single-token
    # title head ("SpecOS: ..."), and those macros' own names (`\sysname`)
    own_names: list[str] = []
    notes: list[str] = []
    title: str = ""  # the document's \\title, plain text
    abstract: str = ""  # the document's abstract, plain text
    sections: list[str] = []  # \\section titles, in order


class ContextHit(BaseModel):
    status: Literal["reuse_existing", "author_must_supply", "none_needed"]
    key: str | None = None
    entry: dict | None = None
    note: str = ""


def _name_before(tex: str, pos: int) -> str:
    """The name right before `pos` ("" if none), see `citescout.names.name_before`."""
    return name_before(tex[max(0, pos - 80) : pos])


def _cited_after(tex: str) -> dict[str, list[str]]:
    """name -> cite key, learned only from single-key cites."""
    out: dict[str, list[str]] = {}
    for m in _CITE.finditer(tex):
        keys = [k.strip() for k in m.group(2).split(",") if k.strip()]
        if len(keys) != 1:
            continue
        name = _name_before(tex, m.start())
        if name:
            bucket = out.setdefault(name, [])
            if keys[0] not in bucket:
                bucket.append(keys[0])
    return out


_DROP_CMDS = frozenset(
    {"affiliation", "thanks", "footnote", "inst", "orcid", "email", "IEEEauthorblockA"}
)


def _group(tex: str, i: int) -> int:
    """Index just after the {...} group opening at tex[i] (end of text if unbalanced)."""
    depth = 0
    while i < len(tex):
        depth += {"{": 1, "}": -1}.get(tex[i], 0)
        i += 1
        if depth == 0:
            break
    return i


def _drop_commands(body: str) -> str:
    out, i = [], 0
    while i < len(body):
        m = re.compile(r"\\([A-Za-z]+)\*?").match(body, i)
        if m and m.group(1) in _DROP_CMDS:
            i = m.end()
            while True:
                j = i
                while j < len(body) and body[j].isspace():
                    j += 1
                if j < len(body) and body[j] == "[":
                    k = body.find("]", j)
                    i = k + 1 if k >= 0 else len(body)
                elif j < len(body) and body[j] == "{":
                    i = _group(body, j)
                else:
                    break
            continue
        out.append(body[i])
        i += 1
    return "".join(out)


def _plain(tex: str) -> str:
    """LaTeX fragment -> readable text: comments, citations and commands dropped."""
    t = re.sub(r"(?<!\\)%.*", "", tex)
    t = re.sub(
        r"\\(?:cite[a-z]*|ref|label|eqref|autoref|cref)\*?(?:\[[^\]]*\])*\{[^}]*\}",
        "",
        t,
    )
    t = re.sub(r"\\(?:textbf|textit|emph|texttt|textsc|mbox|text)\{([^}]*)\}", r"\1", t)
    t = re.sub(r"\\[A-Za-z]+\*?", " ", t)
    t = re.sub(r"[{}~$]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def readable_title(tex: str) -> str:
    """The document title as plain text, the paper's text macros expanded
    (`\\sysname: Fast X` with `\\newcommand{\\sysname}{Zorp}` -> `Zorp: Fast X`)."""
    title = document_title(tex) or ""
    for name, body in text_macros(tex).items():
        title = re.sub(
            r"\\" + re.escape(name) + r"(?![A-Za-z])\s*(?:\{\})?", body, title
        )
    return _plain(title)


def document_abstract(tex: str, cap: int = 2000) -> str:
    """The abstract (\\begin{abstract}...\\end{abstract}), as plain text, cut at `cap`."""
    m = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", tex, re.DOTALL)
    return _plain(m.group(1))[:cap] if m else ""


def section_titles(tex: str, cap: int = 30) -> list[str]:
    """The \\section titles in order (starred ones too), plain text."""
    out = [
        _plain(m.group(1))
        for m in re.finditer(r"\\section\*?\s*\{((?:[^{}]|\{[^{}]*\})*)\}", tex)
    ]
    return [t for t in out if t][:cap]


def _own_authors(tex: str) -> list[str]:
    out: list[str] = []
    for m in re.finditer(r"\\author\s*(?:\[[^\]]*\])?\s*\{", tex):
        body = _drop_commands(tex[m.end() : _group(tex, m.end() - 1) - 1])
        body = re.sub(r"\$[^$]*\$", " ", body)
        for chunk in re.split(r"\\and\b|\n\s*\n|\band\b", body):
            line = re.split(r"\\\\", chunk)[0]
            for name in line.split(","):
                toks = re.findall(
                    r"[A-Za-z][A-Za-z'\-]*", re.sub(r"\\[A-Za-z]+", " ", name)
                )
                if (
                    len(toks) >= 2
                    and toks[-1][:1].isupper()
                    and toks[-1].lower() not in out
                ):
                    out.append(toks[-1].lower())
    return out


_OWN_MACRO_NAMES = frozenset(
    {
        "sysname", "systemname", "system", "sys", "name", "toolname", "tool", "ours",
        "ourname", "oursys", "method", "approach", "framework", "projectname", "proj",
    }
)  # fmt: skip
_STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "but",
        "by",
        "for",
        "from",
        "has",
        "have",
        "in",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "that",
        "the",
        "their",
        "this",
        "to",
        "was",
        "we",
        "were",
        "with",
        "our",
        "your",
        "not",
        "no",
        "all",
        "any",
        "can",
    ]
)
_COMMON_NAMES = frozenset(
    [
        "system",
        "systems",
        "kernel",
        "cloud",
        "data",
        "model",
        "network",
        "storage",
        "memory",
        "linux",
        "android",
        "rust",
        "python",
        "java",
        "go",
    ]
)
_TITLE_SPLIT = re.compile(r":|\s[\u2014\u2013-]{1,2}\s|\u2014")


def _name_like(expansion: str) -> bool:
    """1-3 tokens, one with an uppercase letter or a digit, and not a single common
    English word."""
    toks = expansion.split()
    if not 1 <= len(toks) <= 3:
        return False
    if not any(c.isupper() or c.isdigit() for c in expansion):
        return False
    return not (len(toks) == 1 and toks[0].lower() in _STOP | _COMMON_NAMES)


def _own_names(tex: str) -> list[str]:
    """The paper's own names (see `ProjectContext.own_names`). Only two sources, both
    needing a name-like expansion (`_name_like`): (a) a title head (before the first
    ":", " - ", " -- " or em dash) that is exactly one text macro (`\\title{\\sysname:
    ...}`); (b) text macros with a conventional own-system name (`\\sysname`,
    `\\toolname`, `\\ours`, ...). Each gives the expansion and the macro (`\\name`).
    A plain-text title head, or any other macro in the title, is never an own name."""
    macros = text_macros(tex)
    found: list[str] = []
    title = document_title(tex)
    if title:
        head = _TITLE_SPLIT.split(title, maxsplit=1)
        m = re.fullmatch(r"\\([A-Za-z]+)\s*(?:\{\})?", head[0].strip())
        if len(head) > 1 and m:
            found.append(m.group(1))
    found += [m for m in macros if m.lower() in _OWN_MACRO_NAMES]
    out: list[str] = []
    for m in found:
        body = macros.get(m, "")
        if _name_like(body):
            out += [n for n in (body, "\\" + m) if n not in out]
    # (c) the system's components: a macro whose name shares the leading word part
    # of an own system name ("TensorSketch", "TensorPred" for "TensorDex"). The
    # systems a paper compares against get macros too (\zipnn, \bitx) and never
    # share it, so they stay citable
    heads = {h for n in out if not n.startswith("\\") and (h := _lead(n))}
    for m, body in macros.items():
        if heads and _name_like(body) and _lead(body) in heads:
            out += [n for n in (body, "\\" + m) if n not in out]
    # (d) a component listed with one of them, in parentheses that hold nothing but
    # name macros ("a compression planner ({\\tensorpred} and {\\flexsplit})"): the
    # paper names its own parts together; another system is not listed among them
    own_macros = {n[1:] for n in out if n.startswith("\\")}
    for group in _MACRO_GROUP.findall(tex):
        names = re.findall(r"\\([A-Za-z]+)", group)
        if not own_macros.intersection(names):
            continue
        for m in names:
            body = macros.get(m, "")
            if m not in own_macros and _name_like(body):
                out += [n for n in (body, "\\" + m) if n not in out]
    return out


# parentheses holding 2-4 macros joined by "," / "and" / "&" (braces and \\xspace
# allowed), e.g. "({\\tensorx and \\fmplus})"
_M = r"\{?\s*\\[A-Za-z]+(?:\\xspace)?\s*\}?"
_MACRO_GROUP = re.compile(
    r"\(\s*\{?\s*(" + _M + r"(?:\s*(?:,|and|&|,\s*and)\s*" + _M + r"){1,3})\s*\}?\s*\)"
)


_LEAD = re.compile(r"[A-Z][a-z]{3,}|[a-z]{4,}")


def _lead(name: str) -> str:
    """The leading word part of a one-word CamelCase name ("Tensor" of
    "TensorDex"), lower case; "" for other names."""
    if len(name.split()) != 1:
        return ""
    m = _LEAD.match(name)
    return m.group(0).lower() if m and m.end() < len(name) else ""


def build_project_context(
    files: dict[str, str],
    main: str | None = None,
    own_authors: list[str] | None = None,
    file: str | None = None,
) -> ProjectContext:
    """The draft's context. With `file` (a project `.tex` path or unique name) only the
    paper that file belongs to counts, chosen as the scan does for `only`; a file that
    names no single `.tex` falls back to the whole project, with a note."""
    main = main or find_main_tex(files)
    if file is not None:
        try:
            only = resolve_only(files, file)
        except ValueError:
            ctx = build_project_context(files, main, own_authors)
            ctx.notes.append(f"could not tell which paper {file} belongs to")
            return ctx
        pmain, flat, _, alone = paper_of(files, main, only)
        return ProjectContext(
            entries=bib_entries(
                files, pmain, flat, top_folder(only) if alone else None
            ),
            cited_after=_cited_after(flat),
            own_authors=(
                [a.lower() for a in own_authors]
                if own_authors is not None
                else _own_authors(flat)
            ),
            own_names=_own_names(flat),
            title=readable_title(flat),
            abstract=document_abstract(flat),
            sections=section_titles(flat),
        )
    if main is None or main not in files:
        return ProjectContext(own_authors=[a.lower() for a in own_authors or []])
    tex = flatten(files, main)
    return ProjectContext(
        entries=bib_entries(files, main),
        cited_after=_cited_after(tex),
        own_authors=(
            [a.lower() for a in own_authors]
            if own_authors is not None
            else _own_authors(tex)
        ),
        own_names=_own_names(tex),
        title=readable_title(tex),
        abstract=document_abstract(tex),
        sections=section_titles(tex),
    )


def _surname(author: str) -> str:
    a = re.sub(r"[{}\\]", "", author).strip()
    if "," in a:
        a = a.split(",")[0]
    else:
        toks = a.split()
        a = toks[-1] if toks else ""
    return _norm(a)


def _authors_match(slot: CiteSlot, sentence: str, ctx: ProjectContext) -> list[str]:
    head = re.split(r"\bet\s+al\b", slot.thing, flags=re.IGNORECASE)[0]
    names = [
        _norm(n) for n in re.findall(r"[A-Z][A-Za-z'\-]+", head) if n not in ("And",)
    ]
    if not names:
        return []
    year = (_YEAR.findall(slot.thing) or _YEAR.findall(sentence) or [""])[0]
    hits = []
    for key, e in ctx.entries.items():
        sur = [_surname(a) for a in re.split(r"\s+and\s+", e.get("author") or "")]
        if sur[: len(names)] != names:
            continue
        if year and (e.get("year") or "") != year:
            continue
        hits.append(key)
    return hits


def _ws(s: str) -> str:
    return " ".join(s.lower().split())


def _title_forms(title: str) -> set[str]:
    t = _ws(re.sub(r"[{}]", "", title)).rstrip(".")
    head = re.split(r":| - | \u2014 | \u2013 | -- ", t)[0].strip()
    return {t, head} - {""}


def _name_matches(name: str, ctx: ProjectContext, use_cited: bool = True) -> set[str]:
    """Keys the name denotes: cited_after under the same name, a whole title or title
    head equal to the name, or a cite key equal to the name plus an optional year."""
    n = _ws(name)
    if not n:
        return set()
    keys = set(ctx.cited_after.get(_norm(name), [])) if use_cited else set()
    if len(re.sub(r"[^A-Za-z0-9]", "", name)) < 3:
        return keys
    key_re = re.compile(re.escape(n) + r"[:_\-]?(?:\d{2,4}[a-z]?)?")
    for key, e in ctx.entries.items():
        if n in _title_forms(e.get("title") or "") or (
            " " not in n and key_re.fullmatch(key.lower())
        ):
            keys.add(key)
    return keys


def _first_person_on_slot(slot: CiteSlot, sentence: str) -> bool:
    """A first-person phrase ("our earlier study") overlaps the slot's anchor span
    in `sentence`, or occurs in the slot's thing."""
    if _FIRST_PERSON.search(slot.thing):
        return True
    a, b = slot.span
    return any(m.start() < b and a < m.end() for m in _FIRST_PERSON.finditer(sentence))


OWN_NOTE = "your own system"
_SUBJECT_KINDS = frozenset({"claim", "described_work", "fact"})
_LEAD_IN = frozenset(
    [
        "however",
        "moreover",
        "thus",
        "therefore",
        "also",
        "here",
        "now",
        "finally",
        "overall",
        "then",
        "and",
        "but",
    ]
)
_ADVERBS = frozenset(["also", "further", "then", "now", "first", "thus", "always"])
_CONTRIBUTION = frozenset(
    [
        "present",
        "propose",
        "introduce",
        "design",
        "build",
        "implement",
        "develop",
        "achieve",
        "attain",
        "reach",
        "reduce",
        "cut",
        "shrink",
        "prune",
        "improve",
        "speed",
        "accelerate",
        "enable",
        "employ",
        "evaluate",
        "show",
        "demonstrate",
    ]
)
_IRREGULAR = {"built": "build", "shown": "show", "cut": "cut"}
_LEAN_ON = re.compile(
    r"\b(?:on|upon|from|following|after|like|than|unlike|prior|previous|existing|"
    r"recent|study|studies|works?|papers?|approach of|design of|as in|as shown|"
    r"as reported|according to)\b",
    re.IGNORECASE,
)
_GENERIC_ACRONYMS = frozenset(
    ["LLM", "CPU", "GPU", "OS", "VM", "API", "I/O", "SSD", "DRAM", "NVMe", "RDMA"]
)
_STOP_OBJECT = frozenset(
    [
        "to",
        "by",
        "with",
        "using",
        "in",
        "for",
        "that",
        "and",
        "or",
        "while",
        "which",
        "through",
        "via",
        ",",
        "of",
        "at",
        "as",
    ]
)
_DETERMINERS = frozenset(["a", "an", "the", "our", "its", "up", "some", "more"])
_LINKS = frozenset(
    ["using", "with", "via", "against", "versus", "vs", "and", "or", "over"]
)


def _lemma_in_list(tok: str) -> str | None:
    t = tok.lower()
    if t in _IRREGULAR:
        return _IRREGULAR[t]
    for cand in (
        t,
        t[:-1] if t.endswith("s") else "",
        t[:-2] if t.endswith("es") else "",
        t[:-1] if t.endswith("d") else "",
        t[:-2] if t.endswith("ed") else "",
        t[:-3] + "y" if t.endswith("ies") else "",
        t[:-3] if t.endswith("ing") else "",
    ):
        if cand in _CONTRIBUTION:
            return cand
    return None


def _name_like_token(tok: str) -> bool:
    b = tok.strip("()[]{}.,;:\"'`")
    if not b or not re.fullmatch(r"[\w/%-]+", b):
        return False
    if re.fullmatch(r"[A-Z]{2,}(?:s)?|I/O", b) and b.rstrip("s") in _GENERIC_ACRONYMS:
        return False
    if b in _GENERIC_ACRONYMS:
        return False
    letters = any(c.isalpha() for c in b)
    return letters and (any(c.isupper() for c in b) or any(c.isdigit() for c in b))


def _own_subject(slot: CiteSlot, sentence: str, own_names: list[str]) -> bool:
    """The slot's clause is the authors' own contribution, by a cheap textual rule (no
    parser). Clause = text between ";" and ":" holding the anchor, minus leading
    lead-in words ("However,"). All must hold: (1) the subject is exactly an own name,
    "we" or "our <noun>" (a coordination, "The SpecOS prototype" and the like fail);
    (2) the main verb, the first token after the subject (adverbs skipped), is in
    `_CONTRIBUTION` after a small suffix rule ("employs", "pruned"); (3) the clause
    has none of `_LEAN_ON` ("on", "from", "prior", "study", "than", ...) and no other
    name-like token (uppercase or letter+digit, not sentence-initial, not a generic
    acronym) in the part before the main verb, in the main verb's direct object (up
    to two tokens after its determiners) or right after using/with/via/and/against;
    what follows an infinitive ("to prune the Kconfig space") is not checked, which
    lets "\\sysname employs LLMs to prune the Kconfig space" pass; (4) a `fact` slot
    needs an own name as subject, never "we"/"our"."""
    text = re.sub(
        r"\\(?:cite|ref|cref|eqref)\w*\*?(?:\[[^\]]*\])*\{[^}]*\}", " ", sentence
    )
    bounds = [m.end() for m in re.finditer(r"[;:]", text[: slot.span[0]])]
    clause = re.split(r"[;:]", text[bounds[-1] if bounds else 0 :])[0]
    if _LEAN_ON.search(clause):
        return False
    toks = clause.replace(",", " , ").split()
    while toks and (toks[0].lower() in _LEAD_IN or toks[0] == ","):
        toks = toks[1:]
    if not toks:
        return False
    owns = [n.split() for n in own_names]
    n_own = next(
        (
            len(o)
            for o in owns
            if o and [t.lower() for t in toks[: len(o)]] == [w.lower() for w in o]
        ),
        0,
    )
    if n_own:
        n_subj, by_name = n_own, True
    elif toks[0].lower() == "we":
        n_subj, by_name = 1, False
    elif toks[0].lower() == "our":
        k = next((j for j in (2, 3) if j < len(toks) and _lemma_in_list(toks[j])), None)
        if k is None or any(t in ("and", ",", "both") for t in toks[1:k]):
            return False
        n_subj, by_name = k, False
    else:
        return False
    if slot.attaches_to == "fact" and not by_name:
        return False
    v = n_subj
    while v < len(toks) and toks[v].lower() in _ADVERBS:
        v += 1
    if v >= len(toks) or _lemma_in_list(toks[v]) is None:
        return False
    checked = [(i, t) for i, t in enumerate(toks[:v]) if i >= n_subj]
    j = v + 1
    while j < len(toks) and toks[j].lower() in _DETERMINERS:
        j += 1
    checked += [
        (i, toks[i])
        for i in range(j, min(j + 2, len(toks)))
        if toks[i].lower() not in _STOP_OBJECT
    ]
    checked += [
        (i, toks[i]) for i in range(v + 1, len(toks)) if toks[i - 1].lower() in _LINKS
    ]
    return not any(_name_like_token(t) for _, t in checked)


def resolve_in_context(
    slot: CiteSlot, sentence: str, ctx: ProjectContext | None
) -> ContextHit | None:
    """A hit, or None to carry on to the resolver/search. Never guesses."""
    thing = slot.thing.strip()
    surnames = {_norm(thing_tok) for thing_tok in re.findall(r"[A-Za-z'\-]+", thing)}
    if ctx and any(a in surnames for a in ctx.own_authors):
        return None
    # a described work's thing may be left empty by the analysis: its anchor stands in
    what = thing or (slot.anchor_text if slot.attaches_to == "described_work" else "")
    own_thing = (
        not what
        or bool(_FIRST_PERSON_THING.search(what))
        or bool(_FIRST_PERSON_THING.search(slot.anchor_text))
    )
    own_sentence = bool(_FIRST_PERSON.search(sentence))
    first_person = own_thing and own_sentence
    # "We use the simulator from our earlier study": a name/term slot with no name
    # whose own anchor (or thing) carries the first-person phrase; a term elsewhere
    # in such a sentence ("Unlike our previous system, we use LSM trees") is not
    unnamed_own = (
        _first_person_on_slot(slot, sentence)
        and slot.attaches_to in ("name", "term")
        and not has_name_token(thing, sentence)
        and not has_name_token(slot.anchor_text, sentence)
    )
    if (first_person and slot.attaches_to in _FIRST_PERSON_ATTACH) or unnamed_own:
        return ContextHit(
            status="author_must_supply",
            note="refers to the authors' own earlier work",
        )
    # a role-designated slot with no name is the author's to supply only when the
    # model judged the thing to be the authors' own / unidentifiable (`own_artifact`):
    # "...like current long-context datasets" is a public class, not theirs
    if slot.own_artifact and unnamed_role_slot(slot, sentence):
        return ContextHit(
            status="author_must_supply",
            note=(
                "refers to the authors' own earlier work"
                if first_person
                else "an unnamed tool or artifact of the authors"
            ),
        )
    if ctx is not None and ctx.own_names:
        own = {_norm(n) for n in ctx.own_names}
        if _norm(thing) in own or _norm(slot.anchor_text) in own:
            return ContextHit(status="none_needed", note=OWN_NOTE)
        if slot.attaches_to in _SUBJECT_KINDS and _own_subject(
            slot, sentence, ctx.own_names
        ):
            return ContextHit(status="none_needed", note=OWN_NOTE)
    if ctx is None or not thing:
        return None
    if slot.attaches_to == "authors":
        keys = set(_authors_match(slot, sentence, ctx))
        if not keys:
            keys = _name_matches(thing, ctx, use_cited=False)
    else:
        keys = _name_matches(thing, ctx, use_cited=slot.attaches_to in ("name", "term"))
    if len(keys) != 1:
        return None
    key = next(iter(keys))
    return ContextHit(
        status="reuse_existing",
        key=key,
        entry=ctx.entries.get(key),
        note="already cited in the draft",
    )


def _arxiv_ids(e: dict) -> set[str]:
    blob = " ".join(
        str(e.get(f) or "") for f in ("eprint", "url", "howpublished", "note", "venue")
    )
    ids = set(re.findall(r"\b(\d{4}\.\d{4,5})(?:v\d+)?\b", blob))
    ids |= set(re.findall(r"arxiv[:/\s]+([a-z\-]+/\d{7})", blob, re.IGNORECASE))
    return ids


def bib_key_for(paper: Paper, ctx: ProjectContext | None) -> str | None:
    """The draft's bib key for `paper`: DOI, then exact title key, then arXiv id."""
    if ctx is None:
        return None
    key = existing_key(paper, ctx.entries)
    if key or not paper.arxiv_id:
        return key
    aid = re.sub(r"v\d+$", "", paper.arxiv_id.lower().replace("arxiv:", ""))
    for k in sorted(ctx.entries):
        if aid in {i.lower() for i in _arxiv_ids(ctx.entries[k])}:
            return k
    return None
