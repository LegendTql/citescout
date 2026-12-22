"""MCP server (stdio): CiteScout as tools for Claude Code, Cursor and VS Code Copilot.

Needs the optional extra (`pip install 'citescout[mcp]'`) only for `build_server` /
`serve`; the tool functions are plain async functions. Every tool returns a
JSON-serialisable dict and never raises: failures come back as `{"error": ...}`.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from citescout.api.schema import (
    FindRequest,
    ScanRequest,
    SearchRequest,
    VerifyRequest,
)
from citescout.api.service import run_find, run_scan, run_search, run_verify
from citescout.config import Settings
from citescout.index import SearchFilters
from citescout.pipeline.run import Deps

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP

FIND_K_MAX = 20
SEARCH_K_MAX = 50

_deps: Deps | None = None
_settings: Settings | None = None


def set_context(deps: Deps, settings: Settings) -> None:
    """Bind the deps and settings the tools use (one set per server)."""
    global _deps, _settings
    _deps, _settings = deps, settings


def _ctx() -> tuple[Deps, Settings]:
    if _deps is None or _settings is None:
        raise RuntimeError("server is not initialised")
    return _deps, _settings


def _call_deps(deps: Deps) -> Deps:
    """The shared deps (same clients, index and LLMs) with a paid-claims budget of
    its own for one tool call: what the call reserves is released when it ends,
    success or error, so `max_paid_claims` caps each call and the server's count
    never grows across calls."""
    return dataclasses.replace(deps, paid_claims=0)


def _error(e: BaseException) -> dict[str, str]:
    msg = (str(e).splitlines() or [""])[0]
    return {"error": f"{type(e).__name__}: {msg}"}


async def find_citations_tool(
    text: str, k: int = 5, mode: Literal["pipeline", "agent", "slots"] | None = None
) -> dict:
    """Find verified references for the claims in a passage of LaTeX or plain text
    (k: references per claim, at most 20).

    mode: "slots" (default when a local index exists, else "pipeline"), "pipeline" or
    "agent". Mode "slots": one result per citation spot, each with a status: found (cite the
    first candidate; it is in cite_command), check_needed (candidates found but
    their identity is not confirmed or the name is ambiguous: read the notes and
    check before citing; never in cite_command), reuse_existing, author_must_supply,
    none_needed, needs_full_text, needs_non_paper_source, none_found."""
    try:
        deps, settings = _ctx()
        if mode is not None and mode not in ("pipeline", "agent", "slots"):
            raise ValueError("mode must be 'pipeline', 'agent' or 'slots'")
        if k < 1:
            raise ValueError("k must be at least 1")
        req = FindRequest(sentence=text, k=min(k, FIND_K_MAX), mode=mode)
        res = await run_find(req, _call_deps(deps), settings)
        return res.model_dump(mode="json")
    except Exception as e:  # noqa: BLE001 - a tool never kills the server
        return _error(e)


async def verify_reference_tool(
    title: str | None = None, doi: str | None = None, bibtex: str | None = None
) -> dict:
    """Check that a reference exists (index, DBLP/arXiv titles, then Crossref) and return clean BibTeX.

    status: "exists" (record found and accepted), "mismatch" (the DOI's record has
    another title), "not_found", or "unverified" (lookup failed, or only a loose or
    uncorroborated match: see the "closest record" note)."""
    try:
        deps, settings = _ctx()
        req = VerifyRequest(title=title, doi=doi, bibtex=bibtex)
        return (await run_verify(req, deps, settings)).model_dump(mode="json")
    except Exception as e:  # noqa: BLE001
        return _error(e)


async def search_papers_tool(
    query: str,
    k: int = 10,
    tiers: list[str] | None = None,
    areas: list[str] | None = None,
    year_min: int | None = None,
) -> dict:
    """Search the local CCF paper index (hybrid keyword + vector; k at most 50)."""
    try:
        deps, settings = _ctx()
        if k < 1:
            raise ValueError("k must be at least 1")
        req = SearchRequest(query=query, k=min(k, SEARCH_K_MAX))
        filters = SearchFilters(tiers=tiers, areas=areas, year_min=year_min)
        res = await run_search(req, deps, settings, filters)
        return res.model_dump(mode="json")
    except Exception as e:  # noqa: BLE001
        return _error(e)


async def scan_latex_tool(
    path: str,
    max_claims: int = 20,
    max_audit: int = 50,
    mode: Literal["pipeline", "agent", "slots"] | None = None,
) -> dict:
    """Audit the citations of a .tex file or project and suggest missing references.

    mode: "slots" (default when a local index exists, else "pipeline"), "pipeline"
    or "agent"."""
    from citescout.cli import _read_project

    try:
        deps, settings = _ctx()
        p = Path(path).expanduser()
        if not p.exists():
            raise FileNotFoundError(f"no such path: {path}")
        if mode is not None and mode not in ("pipeline", "agent", "slots"):
            raise ValueError("mode must be 'pipeline', 'agent' or 'slots'")
        files = await asyncio.to_thread(_read_project, p, None)
        if not any(f.endswith(".tex") for f in files):
            raise ValueError(f"no .tex file found under {path}")
        req = ScanRequest(
            project_id="local",
            max_claims=max(max_claims, 0),
            max_audit=max(max_audit, 0),
            mode=mode,
        )
        res = await run_scan(
            files,
            p.name if p.is_file() else None,
            req,
            _call_deps(deps),
            settings,
        )
        return res.model_dump(mode="json")
    except Exception as e:  # noqa: BLE001 - includes PaidClaimsCapError
        return _error(e)


def build_server(deps: Deps, settings: Settings) -> FastMCP:
    """A FastMCP server with the four tools, bound to `deps` and `settings`."""
    from mcp.server.fastmcp import FastMCP

    set_context(deps, settings)
    server = FastMCP("citescout")
    for name, fn in (
        ("find_citations", find_citations_tool),
        ("verify_reference", verify_reference_tool),
        ("search_papers", search_papers_tool),
        ("scan_latex", scan_latex_tool),
    ):
        server.tool(name=name, description=fn.__doc__)(fn)
    return server


def serve(settings: Settings) -> None:
    """Run the stdio server; the deps are built once and closed on shutdown."""
    from citescout.pipeline.run import build_deps

    deps = build_deps(settings)
    server = build_server(deps, settings)
    try:
        server.run(transport="stdio")
    finally:
        with contextlib.suppress(Exception):  # shutting down anyway
            asyncio.run(deps.aclose())
