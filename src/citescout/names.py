"""Recognising the name right before a citation marker, and the one key names are
compared under.

Shared by the draft-side resolver (`pipeline/context.py`, LaTeX text) and the
citation-context index (`index/grobid.py` and `index/contexts.py`, GROBID text, both
when storing and when querying), so all decide the same way what a "name" is and
compare names under the same key (`name_key`).
"""

from __future__ import annotations

import re
import unicodedata

NOT_NAMES = frozenset(
    [
        "The",
        "This",
        "That",
        "These",
        "Those",
        "In",
        "On",
        "At",
        "We",
        "Our",
        "It",
        "Its",
        "As",
        "A",
        "An",
        "And",
        "Or",
        "But",
        "However",
        "Moreover",
        "Since",
        "While",
        "When",
        "Although",
        "For",
        "Of",
        "To",
        "By",
        "With",
        "From",
        "Figure",
        "Table",
        "Section",
        "Thus",
        "Therefore",
        "Also",
        "Both",
        "See",
        "Recent",
        "Prior",
        "Previous",
        "Existing",
        "Equation",
        "Algorithm",
        "Appendix",
        "Theorem",
        "Lemma",
        "Definition",
        "Proposition",
        "Corollary",
        "Chapter",
        "Listing",
        "Recently",
        "Finally",
        "Overall",
        "Here",
        "There",
        "Then",
        "Next",
        "Using",
        "Consider",
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ]
)


def fold(s: str) -> str:
    """Accents stripped (Pelikán -> Pelikan)."""
    return "".join(
        c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)
    )


def name_key(s: str) -> str:
    """The key a name is stored and looked up under: lowercase, accents stripped,
    internal hyphens kept, surrounding punctuation dropped, LaTeX `~` a space
    ("X-Engine" -> "x-engine", "Pelikán," -> "pelikan", "Open~vSwitch" ->
    "open vswitch")."""
    return " ".join(
        re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", fold(s).lower().replace("~", " "))
    )


norm = name_key  # the historical name of the same function


def bare(tok: str) -> str:
    return tok.strip("()[]{},;:\"'`")


def strong(b: str) -> bool:
    """Name-like without sentence context: a letter and a digit, or an uppercase letter
    after the first character (gRPC, RocksDB, DPDK). Pure numbers are never names."""
    return (
        bool(re.fullmatch(r"[\w-]+", b))
        and any(c.isalpha() for c in b)
        and (any(c.isdigit() for c in b) or any(c.isupper() for c in b[1:]))
    )


def name_before(text: str, *, sentence_start: bool = False) -> str:
    """The name at the end of `text` ("" if none): the maximal run of up to 3 tokens,
    each capitalised or name-like (digit / inner capital). Leading not-names words
    (The, Figure...) are dropped; a run left with one merely-capitalised token is
    learned only if that token neither starts its sentence nor is a not-name. The full
    run is the name, never a sub-span. `sentence_start`: `text` begins a sentence."""
    tokens = re.findall(r"[^\s~]+", text)

    def ok(i: int) -> bool:
        b = bare(tokens[i])
        return bool(re.fullmatch(r"[\w-]+", b)) and (
            strong(b) or (len(b) > 1 and b[0].isupper())
        )

    run: list[int] = []
    i = len(tokens) - 1
    while i >= 0 and len(run) < 3 and ok(i):
        run.append(i)
        if i < len(tokens) - 1 and tokens[i][-1:] in ".!?,;:":
            run.pop()
            break
        i -= 1
    run.reverse()
    while run and bare(tokens[run[0]]) in NOT_NAMES:
        run.pop(0)
    if not run:
        return ""
    if len(run) == 1:
        j = run[0]
        initial = tokens[j - 1][-1:] in ".!?" if j > 0 else sentence_start
        if not strong(bare(tokens[j])) and initial:
            return ""
    return " ".join(norm(bare(tokens[j])) for j in run)


def _initial_only(tok: str, sentence: str) -> bool:
    """Every occurrence of `tok` in `sentence` starts the sentence (or a sentence)."""
    spots = [
        m.start()
        for m in re.finditer(rf"(?<![\w-]){re.escape(tok)}(?![\w-])", sentence)
    ]
    return bool(spots) and all(
        not sentence[:i].strip() or sentence[:i].rstrip()[-1] in ".!?" for i in spots
    )


def has_name_token(text: str, sentence: str = "") -> bool:
    """`text` contains a name-like token: one with a letter and a digit or an inner
    capital (DPDK, gRPC, X5), or a capitalised word that is not a not-name ("The",
    "Our") and is not capitalised only because it starts the sentence. "an in-house
    simulator", "a simple baseline" and "our previous system" have none."""
    for t in re.findall(r"[^\W_][\w-]*", fold(text).replace("~", " ")):
        if strong(t):
            return True
        if (
            len(t) > 1
            and t[0].isupper()
            and t not in NOT_NAMES
            and not (sentence and _initial_only(t, fold(sentence)))
        ):
            return True
    return False


def compact(s: str) -> str:
    """The hyphen- and space-insensitive form of a name: lowercase, accents stripped,
    only letters and digits kept ("L-Eval", "Leval" -> "leval"; "Tiny LFU", "Tiny-LFU",
    "TinyLFU" -> "tinylfu"; "Rocks DB" -> "rocksdb")."""
    return "".join(re.findall(r"[a-z0-9]+", fold(s).lower()))


_RUN_MAX_WORDS = 4  # a name written as up to this many words ("Rocks DB", "L Eval")


def compact_run(name: str, text: str) -> bool:
    """`text` contains the name as whole words under the compact form: a run of its
    consecutive words (hyphens and spaces both separate words) whose compact forms
    concatenate to `compact(name)`. "Leval" is in "L-Eval: ...", "RocksDB" in "The
    Rocks DB internals", never inside a longer word ("raft" is not in "craft")."""
    want = compact(name)
    if not want:
        return False
    words = re.findall(r"[a-z0-9]+", fold(text).lower())
    for i in range(len(words)):
        acc = ""
        for w in words[i : i + _RUN_MAX_WORDS]:
            acc += w
            if acc == want:
                return True
            if not want.startswith(acc):
                break
    return False


def _camel_words(name: str) -> list[str]:
    out: list[str] = []
    for chunk in re.findall(r"[A-Za-z0-9]+", fold(name)):
        out += re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", chunk)
    return [w.lower() for w in out]


def compact_variants(name: str) -> list[str]:
    """Phrases (space-separated lowercase words) other than the plain phrase of
    `name`, under which a title may spell it: the words joined ("tinylfu"), the
    camel-case split of the written name ("TinyLFU" -> "tiny lfu"; "RocksDB" ->
    "rocks db"), and every two-word split of the compact form ("leval" -> "l eval").
    Used as FTS phrases; nothing scans a table. Empty for names under 2 characters."""
    plain = " ".join(re.findall(r"[a-z0-9]+", fold(name).lower()))
    flat = compact(name)
    if len(flat) < 2:
        return []
    found = [flat, " ".join(_camel_words(name))]
    if len(flat) <= 24:
        found += [f"{flat[:i]} {flat[i:]}" for i in range(1, len(flat))]
    return [v for v in dict.fromkeys(found) if v and v != plain]
