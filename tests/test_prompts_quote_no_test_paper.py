"""No prompt quotes a paper the whole-paper test is run on.

A prompt that carries a test paper's own sentences (as a rule or an example) makes a
run on that paper prove nothing about other papers. The test papers live under
`data/eval/whole_paper/<Name>/` (git-ignored): without them this test is skipped.
"""

from __future__ import annotations

import importlib
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
N = 5  # words in a row that may not be shared

MODULES = [
    "citescout.pipeline.slots",
    "citescout.pipeline.claims",
    "citescout.pipeline.origin_check",
    "citescout.pipeline.content_check",
    "citescout.pipeline.relevance",
    "citescout.pipeline.fulltext_check",
    "citescout.pipeline.things",
    "citescout.pipeline.session_run",
    "citescout.agent.slot_agent",
    "citescout.agent.selfcheck",
    "citescout.agent.crawler",
    "citescout.sources.pages",
]


_GONE = re.compile(  # commands whose argument is not prose: dropped with it
    r"\\(?:cite[a-zA-Z]*|ref|cref|Cref|autoref|eqref|label|url|href|input|include)"
    r"\*?(?:\[[^\]]*\])*\{[^}]*\}"
)


def _words(text: str) -> list[str]:
    text = _GONE.sub(" ", text)
    text = re.sub(r"\\[a-zA-Z]+\*?", " ", text)  # other commands; their text stays
    return re.findall(r"[a-z0-9]+(?:[-'][a-z0-9]+)*", text.lower())


# common words: a run made of them ("more than half of the") is plain English, not a
# quotation; a run counts when it holds at least 3 other words
_COMMON_WORDS = (
    "a an the of to in on for by with as at from and or but not no is are was were be "
    "been it its this that these those than then there their they we our us you he she "
    "more most less half all any each some such can could may might will would should "
    "do does did has have had into over under about between only also very so if when "
    "which who what where how"
)
_COMMON = frozenset(_COMMON_WORDS.split())


def _grams(words: list[str]) -> set[str]:
    runs = (words[i : i + N] for i in range(len(words) - N + 1))
    return {" ".join(r) for r in runs if sum(w not in _COMMON for w in r) >= 3}


def _prompts() -> dict[str, str]:
    out = {}
    for name in MODULES:
        mod = importlib.import_module(name)
        for attr, value in vars(mod).items():
            if (
                isinstance(value, str)
                and len(value) > 200
                and attr.lstrip("_").isupper()
            ):
                out[f"{name}.{attr}"] = value
    return out


def _test_papers() -> dict[str, set[str]]:
    papers = {}
    base = ROOT / "data" / "eval" / "whole_paper"
    for folder in sorted(base.glob("*")) if base.is_dir() else []:
        if not folder.is_dir() or folder.name.endswith(("-test", "-review")):
            continue
        tex = [*folder.glob("sections/*.tex"), *folder.glob("Sections/*.tex")]
        if tex:
            papers[folder.name] = _grams(
                _words(" ".join(t.read_text(errors="replace") for t in tex))
            )
    return papers


def test_no_prompt_shares_a_run_of_words_with_a_test_paper():
    papers = _test_papers()
    if not papers:
        pytest.skip("no whole-paper test papers on this machine")
    prompts = _prompts()
    assert "citescout.pipeline.slots.SLOTS_SYSTEM" in prompts
    found = [
        f"{where}: {paper}: '{gram}'"
        for where, text in prompts.items()
        for paper, grams in papers.items()
        for gram in sorted(_grams(_words(text)) & grams)
    ]
    assert not found, "\n".join(found)
