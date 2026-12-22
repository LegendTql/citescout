"""Citation-graph scores (in-field citations, PageRank) and per-query graph lookups.

Nodes are ``"p:<papers.id>"`` (index papers) and ``"x:<openalex id>"`` (external works).
Edges run citing -> cited and only come from main-track, non-editorial index papers.

`node_scores` are computed over the whole graph and are NOT time-filtered: a
``published_before`` filter restricts which nodes a lookup returns (and which citing
papers `co_cited` counts), but the in-field citation counts and PageRank used for
ordering still include later citations. Under an evaluation cutoff ranking therefore
uses `in_field_before` instead: distinct citing papers published before the cutoff,
excluding the evaluated paper and its twins.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Sequence
from datetime import date
from typing import Literal

import numpy as np

from citescout.index import SearchFilters
from citescout.index.db import published_before_sql, row_to_paper, searchable_sql
from citescout.models import Paper

_CITING_OK = "c.main_track = 1 AND COALESCE(c.non_paper, 0) = 0"
_DST = (
    "CASE WHEN r.cited_paper IS NOT NULL THEN 'p:' || r.cited_paper "
    "ELSE 'x:' || r.cited_openalex END"
)
_DST_OK = "(r.cited_paper IS NOT NULL OR e.openalex_id IS NOT NULL)"
# The cited side as (node, index id, external id) for filtering.
_DST_COLS = (
    f"{_DST} AS node, r.cited_paper AS pid, "
    "CASE WHEN r.cited_paper IS NULL THEN r.cited_openalex END AS oa"
)
# Joins the filter columns onto a derived table d(node, pid, oa).
_FILTER_JOIN = (
    "LEFT JOIN papers fp ON fp.id = d.pid "
    "LEFT JOIN external_works fe ON fe.openalex_id = d.oa "
    "LEFT JOIN node_scores s ON s.node = d.node"
)
_FROM = (
    "FROM refs r JOIN papers c ON c.id = r.citing "
    "LEFT JOIN external_works e ON e.openalex_id = r.cited_openalex"
)

_VIEW = f"""
CREATE VIEW IF NOT EXISTS graph_edges AS
SELECT DISTINCT 'p:' || r.citing AS src, {_DST} AS dst
{_FROM}
WHERE {_CITING_OK} AND {_DST_OK}
"""

_CHUNK = 500_000
_BATCH = 100_000


def _ensure_view(db: sqlite3.Connection) -> None:
    db.execute(_VIEW)
    db.commit()


def _stream(db: sqlite3.Connection, sql: str, convert) -> list[np.ndarray]:
    """Run ``sql`` and return chunks of an (n, 2) int64 array of node indexes."""
    out = []
    cur = db.execute(sql)
    while True:
        rows = cur.fetchmany(_CHUNK)
        if not rows:
            break
        arr = convert(rows)
        if len(arr):
            out.append(arr)
    return out


def compute_scores(
    db: sqlite3.Connection, damping: float = 0.85, iterations: int = 30
) -> int:
    """Fill ``node_scores`` (in-field citation count, PageRank). Returns the node count."""
    _ensure_view(db)
    paper_ids = np.fromiter(
        (r[0] for r in db.execute("SELECT id FROM papers ORDER BY id")), dtype=np.int64
    )
    ext_ids = [
        r[0] for r in db.execute("SELECT openalex_id FROM external_works ORDER BY 1")
    ]
    n_p, n = len(paper_ids), len(paper_ids) + len(ext_ids)
    if n == 0:
        return 0
    ext_index = {w: n_p + i for i, w in enumerate(ext_ids)}

    def pidx(ids: np.ndarray) -> np.ndarray:
        pos = np.searchsorted(paper_ids, ids)
        pos[pos >= n_p] = 0
        return (
            np.where(paper_ids[pos] == ids, pos, -1) if n_p else np.full(len(ids), -1)
        )

    def conv_pp(rows):
        a = np.array(rows, dtype=np.int64)
        return np.stack([pidx(a[:, 0]), pidx(a[:, 1])], axis=1)

    def conv_px(rows):
        s = pidx(np.fromiter((r[0] for r in rows), dtype=np.int64, count=len(rows)))
        d = np.fromiter(
            (ext_index.get(r[1], -1) for r in rows), dtype=np.int64, count=len(rows)
        )
        return np.stack([s, d], axis=1)

    base = f"FROM refs r JOIN papers c ON c.id = r.citing WHERE {_CITING_OK}"
    chunks = _stream(
        db,
        f"SELECT r.citing, r.cited_paper {base} AND r.cited_paper IS NOT NULL",
        conv_pp,
    )
    chunks += _stream(
        db,
        f"SELECT r.citing, r.cited_openalex {base} AND r.cited_paper IS NULL "
        "AND r.cited_openalex IS NOT NULL",
        conv_px,
    )
    edges = np.concatenate(chunks) if chunks else np.empty((0, 2), dtype=np.int64)
    del chunks
    edges = edges[
        (edges[:, 0] >= 0) & (edges[:, 1] >= 0) & (edges[:, 0] != edges[:, 1])
    ]
    # Distinct (citing, cited) pairs: several ref sources may report the same edge.
    keys = np.unique(edges[:, 0] * n + edges[:, 1])
    del edges
    src, dst = keys // n, keys % n
    del keys

    in_cites = np.bincount(dst, minlength=n)
    outdeg = np.bincount(src, minlength=n).astype(np.float64)
    dangling = outdeg == 0
    inv_out = np.zeros(n)
    inv_out[~dangling] = 1.0 / outdeg[~dangling]
    rank = np.full(n, 1.0 / n)
    for _ in range(iterations):
        spread = np.bincount(dst, weights=(rank * inv_out)[src], minlength=n)
        rank = (1.0 - damping) / n + damping * (spread + rank[dangling].sum() / n)
    rank /= rank.sum()

    names = [f"p:{i}" for i in paper_ids.tolist()] + [f"x:{w}" for w in ext_ids]
    db.execute("DELETE FROM node_scores")
    db.commit()
    for lo in range(0, n, _BATCH):
        hi = min(lo + _BATCH, n)
        db.executemany(
            "INSERT OR REPLACE INTO node_scores (node, in_field_cites, pagerank) VALUES (?,?,?)",
            zip(
                names[lo:hi],
                in_cites[lo:hi].tolist(),
                rank[lo:hi].tolist(),
                strict=True,
            ),
        )
        db.commit()
    return n


def node_of(paper: Paper) -> str | None:
    """Graph node for a paper: ``p:<index_id>``, else ``x:<openalex_id>``, else None.

    An ``x:`` node only has graph edges if the work is in `external_works`.
    """
    if paper.index_id is not None:
        return f"p:{paper.index_id}"
    if paper.openalex_id:
        return f"x:{paper.openalex_id}"
    return None


def _published_before(alias: str) -> str:
    return published_before_sql(alias)


def _node_filter(
    filters: SearchFilters | None,
    exclude: Iterable[str],
    extra_tiers: Sequence[str] = (),
) -> tuple[str, list]:
    """WHERE clause over d(node, pid, oa) joined with fp (papers) and fe (external_works).

    Index papers are filtered on tier/area/year/published_before. External works
    only have a year: year bounds use it, published_before keeps works from earlier
    years, and any tier or area filter excludes them.
    """
    track, targs = searchable_sql("fp", extra_tiers)
    # Returned index papers are exactly the searchable set (like every other lookup).
    conds: list[str] = [
        f"(d.pid IS NULL OR ({track} AND COALESCE(fp.non_paper, 0) = 0))"
    ]
    args: list = list(targs)
    excl = sorted(set(exclude))
    if excl:
        conds.append("d.node NOT IN (SELECT value FROM json_each(?))")
        args.append(json.dumps(excl))
    f = filters
    if f is not None:
        pc: list[str] = []
        pa: list = []
        xc: list[str] = []
        xa: list = []
        if f.tiers:
            pc.append(f"fp.ccf_tier IN ({','.join('?' * len(f.tiers))})")
            pa += f.tiers
            xc.append("0")
        if f.areas:
            pc.append(f"fp.area IN ({','.join('?' * len(f.areas))})")
            pa += f.areas
            xc.append("0")
        if f.year_min is not None:
            pc.append("fp.year >= ?")
            pa.append(f.year_min)
            xc.append("fe.year >= ?")
            xa.append(f.year_min)
        if f.year_max is not None:
            pc.append("fp.year <= ?")
            pa.append(f.year_max)
            xc.append("fe.year <= ?")
            xa.append(f.year_max)
        if f.published_before is not None:
            pc.append(_published_before("fp"))
            pa += [f.published_before.isoformat(), f.published_before.year]
            xc.append("fe.year < ?")
            xa.append(f.published_before.year)
        if pc:
            conds.append(
                f"(CASE WHEN d.pid IS NOT NULL THEN ({' AND '.join(pc)}) "
                f"ELSE ({' AND '.join(xc)}) END)"
            )
            args += pa + xa
    return (" AND ".join(conds) or "1"), args


def neighbors(
    db: sqlite3.Connection,
    node: str,
    direction: Literal["refs", "cited_by"],
    k: int,
    filters: SearchFilters | None = None,
    exclude: Iterable[str] = frozenset(),
    extra_tiers: Sequence[str] = (),
) -> list[str]:
    """Graph neighbours of ``node``, most in-field-cited first.

    `filters` and `exclude` apply to the returned nodes in SQL, before the LIMIT
    (see `_node_filter`; for ``cited_by`` the returned nodes are the citing papers).
    """
    kind, _, ident = node.partition(":")
    if direction == "refs":
        if kind != "p":
            return []
        inner = (
            f"SELECT DISTINCT {_DST_COLS} {_FROM} "
            f"WHERE r.citing = ? AND {_CITING_OK} AND {_DST_OK}"
        )
    elif kind == "p":
        inner = (
            f"SELECT DISTINCT 'p:' || r.citing AS node, r.citing AS pid, NULL AS oa {_FROM} "
            f"WHERE r.cited_paper = ? AND {_CITING_OK}"
        )
    elif kind == "x":
        inner = (
            f"SELECT DISTINCT 'p:' || r.citing AS node, r.citing AS pid, NULL AS oa {_FROM} "
            f"WHERE r.cited_openalex = ? AND r.cited_paper IS NULL "
            f"AND e.openalex_id IS NOT NULL AND {_CITING_OK}"
        )
    else:
        return []
    arg: int | str = int(ident) if kind == "p" and ident.isdigit() else ident
    where, fargs = _node_filter(filters, exclude, extra_tiers)
    sql = (
        f"SELECT d.node FROM ({inner}) d {_FILTER_JOIN} WHERE {where} "
        "ORDER BY COALESCE(s.in_field_cites, 0) DESC, d.node LIMIT ?"
    )
    return [r[0] for r in db.execute(sql, [arg, *fargs, k])]


def co_cited(
    db: sqlite3.Connection,
    nodes: list[str],
    k: int,
    exclude: Iterable[str] = frozenset(),
    filters: SearchFilters | None = None,
    extra_tiers: Sequence[str] = (),
) -> list[tuple[str, int]]:
    """Works cited by the most of ``nodes`` (ties: higher in-field citations first).

    Only ``p:`` inputs contribute: external works have no outgoing edges, so ``x:``
    inputs are ignored. `filters`/`exclude` apply to the returned works in SQL before
    the LIMIT; `filters.published_before` also drops citing papers published on or
    after that date from the counts.
    """
    ids = [int(n[2:]) for n in nodes if n.startswith("p:") and n[2:].isdigit()]
    if not ids:
        return []
    cond = f"r.citing IN ({','.join('?' * len(ids))}) AND {_CITING_OK} AND {_DST_OK}"
    args: list = list(ids)
    if filters is not None and filters.published_before is not None:
        cond += " AND " + _published_before("c")
        args += [filters.published_before.isoformat(), filters.published_before.year]
    where, fargs = _node_filter(filters, exclude, extra_tiers)
    sql = (
        f"SELECT d.node, d.n FROM (SELECT {_DST_COLS}, COUNT(DISTINCT r.citing) AS n "
        f"{_FROM} WHERE {cond} GROUP BY 1, 2, 3) d {_FILTER_JOIN} WHERE {where} "
        "ORDER BY d.n DESC, COALESCE(s.in_field_cites, 0) DESC, d.node LIMIT ?"
    )
    return [(r[0], r[1]) for r in db.execute(sql, [*args, *fargs, k])]


def pool_votes(
    db: sqlite3.Connection, voters: list[str], candidates: Iterable[str]
) -> dict[str, int]:
    """For each of `candidates`, how many of `voters` cite it (only p: voters have
    references); candidates no voter cites are left out. Used to find the works a
    body of related papers agrees on: a broad "prior work on X" citation tends to be
    one that many of the other candidates cite too."""
    ids = [int(n[2:]) for n in voters if n.startswith("p:") and n[2:].isdigit()]
    want = set(candidates)
    if not ids or not want:
        return {}
    sql = (
        "SELECT r.cited_paper, r.cited_openalex, COUNT(DISTINCT r.citing) FROM refs r "
        f"WHERE r.citing IN ({','.join('?' * len(ids))}) GROUP BY 1, 2"
    )
    out: dict[str, int] = {}
    for paper, oa, n in db.execute(sql, ids):
        node = f"p:{paper}" if paper is not None else (f"x:{oa}" if oa else None)
        if node in want:
            out[node] = max(out.get(node, 0), n)
    return out


def node_to_paper(db: sqlite3.Connection, node: str) -> Paper | None:
    kind, _, ident = node.partition(":")
    if kind == "p" and ident.isdigit():
        row = db.execute("SELECT * FROM papers WHERE id = ?", (int(ident),)).fetchone()
        return row_to_paper(row) if row else None
    if kind == "x":
        row = db.execute(
            "SELECT * FROM external_works WHERE openalex_id = ?", (ident,)
        ).fetchone()
        if row:
            return Paper(
                title=row["title"] or "",
                year=row["year"],
                venue=row["venue"],
                doi=row["doi"],
                openalex_id=row["openalex_id"],
                citation_count=row["cited_by"],
                abstract=row["abstract"],
                source="external",
            )
    return None


def in_field_before(
    db: sqlite3.Connection,
    nodes: list[str],
    published_before: date,
    exclude: Iterable[str],
) -> dict[str, int]:
    """In-field citations of `nodes` as of `published_before`, without look-ahead.

    Counts distinct citing index papers (main-track, non-editorial) published before
    the cutoff and not in `exclude` (index nodes, ``"p:<id>"``). Every requested node
    is a key; unknown nodes map to 0.
    """
    out = dict.fromkeys(nodes, 0)
    ex = json.dumps([n for n in exclude if n.startswith("p:")])
    cut = [published_before.isoformat(), published_before.year]
    for prefix, col in (("p:", "r.cited_paper"), ("x:", "r.cited_openalex")):
        ids = [n[2:] for n in nodes if n.startswith(prefix)]
        if prefix == "p:":
            ids = [i for i in ids if i.isdigit()]
        if not ids:
            continue
        sql = (
            f"SELECT {col} AS k, COUNT(DISTINCT r.citing) "
            f"FROM refs r JOIN papers c ON c.id = r.citing "
            f"WHERE {col} IN (SELECT value FROM json_each(?)) "
            f"AND {_CITING_OK} AND {_published_before('c')} "
            "AND 'p:' || c.id NOT IN (SELECT value FROM json_each(?)) "
            "GROUP BY k"
        )
        arg = json.dumps([int(i) for i in ids] if prefix == "p:" else ids)
        for k, n in db.execute(sql, [arg, *cut, ex]):
            out[f"{prefix}{k}"] = int(n)
    return out


def bib_links(
    db: sqlite3.Connection, bib: Iterable[str], candidates: Iterable[str]
) -> dict[str, int]:
    """For each of `candidates`, how many papers of the draft's bibliography it cites
    or is cited by. Candidates with no link are left out."""
    bib = set(bib)
    want = set(candidates)
    if not bib or not want:
        return {}
    out: dict[str, int] = {}

    def node(paper: int | None, oa: str | None) -> str | None:
        return f"p:{paper}" if paper is not None else (f"x:{oa}" if oa else None)

    cand_ids = [int(n[2:]) for n in want if n.startswith("p:") and n[2:].isdigit()]
    bib_ids = [int(n[2:]) for n in bib if n.startswith("p:") and n[2:].isdigit()]
    seen: set[tuple[str, str]] = set()
    if cand_ids:  # a candidate cites a bibliography paper
        sql = (
            "SELECT citing, cited_paper, cited_openalex FROM refs "
            f"WHERE citing IN ({','.join('?' * len(cand_ids))})"
        )
        for citing, paper, oa in db.execute(sql, cand_ids):
            target = node(paper, oa)
            if target in bib and (f"p:{citing}", target) not in seen:
                seen.add((f"p:{citing}", target))
                out[f"p:{citing}"] = out.get(f"p:{citing}", 0) + 1
    if bib_ids:  # a bibliography paper cites a candidate
        sql = (
            "SELECT citing, cited_paper, cited_openalex FROM refs "
            f"WHERE citing IN ({','.join('?' * len(bib_ids))})"
        )
        for citing, paper, oa in db.execute(sql, bib_ids):
            target = node(paper, oa)
            if target in want and (target, f"p:{citing}") not in seen:
                seen.add((target, f"p:{citing}"))
                out[target] = out.get(target, 0) + 1
    return out
