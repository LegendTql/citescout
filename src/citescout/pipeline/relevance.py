"""Embedding prefilter and evidence-checked LLM relevance judge."""

from __future__ import annotations

import asyncio
import re
from typing import Literal

from pydantic import BaseModel

from citescout.llm import LLM, TRANSIENT_LLM_ERRORS, Embedder, cosine
from citescout.models import Claim, ClaimKind, Judgment, Paper, QueryPlan
from citescout.text import normalize_ws


def _paper_text(p: Paper) -> str:
    return f"{p.title}. {p.abstract}" if p.abstract else p.title


async def similarities(
    query_text: str, papers: list[Paper], embedder: Embedder
) -> dict[str, float]:
    if not papers:
        return {}
    qvec = (await embedder.embed_query([query_text]))[0]
    vecs = await embedder.embed([_paper_text(p) for p in papers])
    return {p.key: cosine(qvec, v) for p, v in zip(papers, vecs, strict=True)}


async def prefilter(
    claim: Claim, plan: QueryPlan, papers: list[Paper], embedder: Embedder, top: int
) -> tuple[list[Paper], int]:
    with_abs = [p for p in papers if p.abstract and p.abstract.strip()]
    excluded = len(papers) - len(with_abs)
    sims = await similarities(
        claim.text + "\n" + plan.hypothetical_abstract, with_abs, embedder
    )
    ranked = sorted(with_abs, key=lambda p: sims[p.key], reverse=True)
    return ranked[:top], excluded


class _Item(BaseModel):
    id: str
    verdict: Literal["supports", "partial", "no"]
    reason: str = ""
    evidence: str = ""


class _Reply(BaseModel):
    judgments: list[_Item]


_SYSTEM = """You judge whether paper {source}s support a claim from a scientific paper.
For each paper give a verdict:
- supports: the {source} directly backs the claim.
- partial: it backs part of the claim or a closely related statement.
- no: otherwise.
"evidence" must be an exact, verbatim quote from that paper's {source} that justifies a \
supports/partial verdict; use "" for no. Never paraphrase. Judge only from the {source}.
"reason" is one short sentence.
Claim kind: {kind}. {kind_rule}
Return {{"judgments": [{{"id": "P1", "verdict": ..., "reason": ..., "evidence": ...}}]}}, \
one entry per paper."""

_RULES = {
    "fact": "Question: does a passage state this fact/number? This claim states a "
    "specific number or fact: if that specific number/fact "
    'is not in the text, the verdict is at most "partial".',
    "method": "Question: does this paper propose/describe this method? This claim is "
    "about how a technique works or what it achieves: the paper "
    "must describe that technique or mechanism, not merely the same area.",
    "topic": "Question: is this a significant work on this topic? This claim is about "
    "a research topic: a paper that directly studies or "
    "states the idea supports it.",
}


def _topic_rule(topic: str, synonyms: list[str] | None) -> str:
    """The topic question naming the topic and its synonyms (values, not a template)."""
    names = ", ".join(s for s in (normalize_ws(x) for x in synonyms or []) if s)
    also = f" (also called: {names})" if names else ""
    return (
        f"Is this paper a contribution to {normalize_ws(topic)}{also}? "
        "A paper that proposes, analyses or evaluates such work supports the claim."
    )


_TRIM = "\"'`“”‘’….  "


def _clean_evidence(text: str) -> str:
    """Normalize and drop wrapping quotes/ellipses (and edge periods) the LLM may add."""
    return normalize_ws(normalize_ws(text).strip(_TRIM))


def _find_span(evidence: str, abstract: str) -> str | None:
    """Return the verbatim abstract span matching the evidence, or None.

    Matching is case/whitespace-insensitive and on word boundaries. Evidence needs
    at least 3 words (1 if it contains a digit, e.g. "95.2%").
    """
    words = evidence.split()
    if len(words) < 3 and not (words and any(c.isdigit() for c in evidence)):
        return None
    pattern = r"(?<!\w)" + r"\s+".join(re.escape(w) for w in words) + r"(?!\w)"
    m = re.search(pattern, abstract, re.IGNORECASE)
    return m.group(0) if m else None


def _check(item: _Item, text: str, depth: Literal["abstract", "title"]) -> Judgment:
    span = _find_span(_clean_evidence(item.evidence), text)
    verdict = item.verdict if span else "no"
    return Judgment(
        paper_key="",
        verdict=verdict,
        reason=item.reason,
        evidence=span or "",
        depth=depth,
    )


async def _judge_batch(
    claim: Claim,
    papers: list[Paper],
    llm: LLM,
    kind: ClaimKind | None = None,
    title_only: bool = False,
    topic: str | None = None,
    synonyms: list[str] | None = None,
) -> list[Judgment] | None:
    """Judgments for one batch, or None if the batch was skipped (transient error)."""
    kind = kind or claim.kind
    depth: Literal["abstract", "title"] = "title" if title_only else "abstract"
    if title_only:
        listing = "\n\n".join(
            f"P{i}\nTitle: {p.title}\nVenue: {p.venue or 'unknown'}"
            for i, p in enumerate(papers, 1)
        )
    else:
        listing = "\n\n".join(
            f"P{i}\nTitle: {p.title}\nAbstract: {p.abstract}"
            for i, p in enumerate(papers, 1)
        )
    rule = _RULES[kind]
    if kind == "topic" and topic and topic.strip():
        rule = _topic_rule(topic, synonyms)
    system = _SYSTEM.format(source=depth, kind=kind, kind_rule=rule)

    def text_of(p: Paper) -> str:
        return (p.title if title_only else p.abstract) or ""

    # experiments (`cite --record` / `--replay`): each paper's verdict is kept on its
    # own too, and a replay takes it from there. A change that adds or removes one
    # paper of a claim moves the boundaries of every batch after it; without this
    # each of them would be asked again
    log = getattr(llm, "replies", None)
    reply_key = getattr(llm, "_reply_key", None)
    one = None
    if log is not None and reply_key is not None:

        def one(p: Paper) -> str:
            return reply_key(
                "judge-one", system, claim.text, p.key, p.title, text_of(p)
            )

        kept = {p.key: log.get(one(p)) for p in papers}
        if any(v is not None for v in kept.values()):
            log.reused += 1
            out = [
                _check(_Item(id="", **kept[p.key]), text_of(p), depth).model_copy(
                    update={"paper_key": p.key}
                )
                for p in papers
                if kept[p.key] is not None
            ]
            todo = [p for p in papers if kept[p.key] is None]
            if todo:
                rest = await _judge_batch(
                    claim, todo, llm, kind, title_only, topic, synonyms
                )
                if rest is None:
                    return None
                out += rest
            return out
    user = f"Claim: {claim.text}\n\nPapers:\n\n{listing}"
    try:
        reply = await llm.complete_json(system, user, _Reply)
    except TRANSIENT_LLM_ERRORS:
        return None
    by_id = {f"P{i}": p for i, p in enumerate(papers, 1)}
    seen: set[str] = set()
    out = []
    for item in reply.judgments:
        pid = item.id.strip().upper()
        paper = by_id.get(pid)
        if paper is None or pid in seen:
            continue
        seen.add(pid)
        if one is not None:
            log.keep(one(paper), item.model_dump(exclude={"id"}))
        j = _check(item, text_of(paper), depth)
        out.append(j.model_copy(update={"paper_key": paper.key}))
    return out


async def judge(
    claim: Claim,
    papers: list[Paper],
    llm: LLM,
    batch: int,
    kind: ClaimKind | None = None,
    topic: str | None = None,
    synonyms: list[str] | None = None,
) -> tuple[list[Judgment], int]:
    """Judge papers in batches; returns (judgments, number of skipped batches).

    With ``kind`` set (index/agent modes), papers without an abstract are judged on
    title and venue for topic claims (evidence must quote the title) and skipped for
    method/fact claims. ``kind=None`` keeps the v1 behaviour. Transient LLM errors
    skip a batch; any other error propagates. For topic claims, ``topic`` and
    ``synonyms`` (from the claim analysis) turn the question into "is this paper a
    contribution to <topic> (also called ...)?"; other kinds ignore them.
    """
    if kind is None:  # v1 rules (claim types ablated): no topic question
        topic, synonyms = None, None
    with_abs = papers
    title_papers: list[Paper] = []
    if kind is not None:
        with_abs = [p for p in papers if p.abstract and p.abstract.strip()]
        if kind == "topic":
            title_papers = [
                p for p in papers if not (p.abstract and p.abstract.strip())
            ]
    jobs = [
        _judge_batch(claim, with_abs[i : i + batch], llm, kind, False, topic, synonyms)
        for i in range(0, len(with_abs), batch)
    ] + [
        _judge_batch(
            claim,
            title_papers[i : i + batch],
            llm,
            kind,
            title_only=True,
            topic=topic,
            synonyms=synonyms,
        )
        for i in range(0, len(title_papers), batch)
    ]
    results = await asyncio.gather(*jobs)
    skipped = sum(1 for r in results if r is None)
    return [j for r in results if r is not None for j in r], skipped
