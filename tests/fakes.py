"""Shared test fakes: LLM, embedder, paper source. No network."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable

from pydantic import BaseModel, ValidationError

from citescout.llm import LLMOutputError, ToolTurn, record_tokens
from citescout.models import Paper
from citescout.sources.base import SourceError
from citescout.text import paper_text


class FakeLLM:
    """Handler returns a BaseModel (passed through) or a str (validated against schema)."""

    def __init__(
        self,
        handler: Callable[[str, str, type], BaseModel | str],
        tool_turns: list[ToolTurn | Exception] | None = None,
    ) -> None:
        self.handler = handler
        self.tool_turns = list(tool_turns or [])
        self.tool_calls_seen: list[list[dict]] = []  # messages of each complete_tools
        self.tool_defs_seen: list = []  # the tool list of each complete_tools
        self.calls: list[tuple[str, str, type]] = []
        self.tokens_used = 0

    async def complete_json(self, system: str, user: str, schema):
        self.calls.append((system, user, schema))
        self.tokens_used += 10
        record_tokens(10)
        out = self.handler(system, user, schema)
        if isinstance(out, BaseModel):
            return out
        try:
            return schema.model_validate_json(out)
        except ValidationError as e:
            raise LLMOutputError(f"fake LLM output invalid: {e}") from e

    async def complete_tools(self, messages, tools) -> ToolTurn:
        self.tool_calls_seen.append(list(messages))
        self.tool_defs_seen.append(tools)
        self.tokens_used += 10
        record_tokens(10)
        if not self.tool_turns:
            raise AssertionError("FakeLLM tool_turns exhausted")
        turn = self.tool_turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        return turn


class FakeEmbedder:
    DIMS = 256

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    async def embed_query(self, texts: list[str]) -> list[list[float]]:
        # same vectors as embed; records the calls (subclasses may skip __init__)
        self.__dict__.setdefault("query_calls", []).append(list(texts))
        return await self.embed(texts)

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.DIMS
        for w in re.findall(r"\w+", text.lower()):
            h = int.from_bytes(hashlib.md5(w.encode()).digest()[:4], "big")
            v[h % self.DIMS] += 1.0
        norm = math.sqrt(sum(x * x for x in v))
        return [x / norm for x in v] if norm else v


class FakeSource:
    def __init__(
        self,
        name: str,
        search_results: dict[str, list[Paper]] | None = None,
        refs: dict[str, list[Paper]] | None = None,
        cites: dict[str, list[Paper]] | None = None,
        fail: bool = False,
    ) -> None:
        self.name = name
        self.search_results = search_results or {}
        self.refs = refs or {}
        self.cites = cites or {}
        self.fail = fail

    def _check(self) -> None:
        if self.fail:
            raise SourceError(self.name, 503)

    async def search(self, query: str, limit: int) -> list[Paper]:
        self._check()
        return self.search_results.get(query, [])[:limit]

    async def references(self, paper: Paper, limit: int) -> list[Paper]:
        self._check()
        return self.refs.get(paper.key, [])[:limit]

    async def citations(self, paper: Paper, limit: int) -> list[Paper]:
        self._check()
        return self.cites.get(paper.key, [])[:limit]


class FakeReranker:
    """Score = fraction of the query's words that appear in the paper text."""

    async def rerank(self, query: str, papers: list[Paper]) -> list[float]:
        q = set(re.findall(r"\w+", query.lower()))
        out = []
        for p in papers:
            words = set(re.findall(r"\w+", paper_text(p.title, p.abstract).lower()))
            out.append(len(q & words) / len(q) if q else 0.0)
        return out


class FakeRecords:
    """Stands in for crossref/arxiv/openalex/dblp: knows the given papers by DOI and
    OpenAlex id; DBLP BibTeX is unavailable (BibTeX is built from the record)."""

    def __init__(self, papers: list[Paper]) -> None:
        self.by_doi_ = {p.doi: p for p in papers}
        self.by_oa = {p.openalex_id: p for p in papers if p.openalex_id}

    async def by_doi(self, doi):
        return self.by_doi_.get(doi)

    async def by_id(self, ident):
        return self.by_oa.get(ident)

    async def search_title(self, title, limit=3):
        return []

    async def bibtex(self, key):
        raise SourceError("dblp", 404)


def quoting_judge(words: tuple[str, ...] | None = None) -> FakeLLM:
    """Judge that quotes each abstract (or title) verbatim as evidence. With `words`,
    only papers whose text contains one of them are judged `supports`."""

    def verdict(text: str) -> str:
        if words is None or any(w in text.lower() for w in words):
            return "supports"
        return "no"

    def handler(system, user, schema):
        items = []
        for pid, abstract in re.findall(
            r"^(P\d+)\nTitle: .*\nAbstract: (.*)$", user, re.MULTILINE
        ):
            v = verdict(abstract)
            ev = abstract if v != "no" else ""
            items.append({"id": pid, "verdict": v, "reason": "r", "evidence": ev})
        for pid, title in re.findall(
            r"^(P\d+)\nTitle: (.*)\nVenue: .*$", user, re.MULTILINE
        ):
            v = verdict(title)
            ev = title if v != "no" else ""
            items.append({"id": pid, "verdict": v, "reason": "r", "evidence": ev})
        return json.dumps({"judgments": items})

    return FakeLLM(handler)
