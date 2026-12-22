"""The whole-paper test: a real paper with every citation removed (and, cold start,
its bibliography emptied), cited again by CiteScout, scored against the citations the
authors made.

Layout: the authors' source stays untouched; the test folder is one copy of it,

    <test>/                 the paper without citations (every `\\cite` removed, every
                            .bib emptied, no .bbl); CiteScout runs directly on it
    <test>/ground_truth.json   every sentence that had citations: its file, line and
                            text, and the works the authors cite there

- `prepare`: write the test folder from the source.
- `place_check`: place the authors' own keys in the test copy and check them (free).
- `score_written`: judge what `citescout cite` wrote against the ground truth.
- `run_condition` / `score`: engine comparisons without writing (conditions A-D).
"""

from __future__ import annotations

import difflib
import json
import re
import sqlite3
import time
from pathlib import Path

from pydantic import BaseModel

from citescout.evaluation.latex import (
    all_sentences,
    find_main_tex,
    flatten_map,
    parse_bbl,
    parse_bib,
)
from citescout.sources.websearch import host_of

TEXT_SUFFIXES = (".tex", ".bib", ".bbl", ".sty", ".cls")
GROUND_TRUTH = "ground_truth.json"
# a citation command with its leading space/tie; never eats a newline, so the draft
# keeps the source's line numbers
CITE_RE = re.compile(
    r"[ \t]*~?\\(?:no)?(?:cite|citep|citet|citealp|citealt|citeauthor|citeyear"
    r"|citeyearpar|autocite|parencite|textcite)\*?(?:\[[^\]\n]*\]){0,2}\{[^}\n]*\}",
    re.IGNORECASE,
)
CONDITIONS = {
    "A": {"paper_memory": False, "session": False},
    "B": {"paper_memory": True, "session": False},
    "C": {"paper_memory": True, "session": True},
    # C, plus one-click citing: the engine's own choice is
    # recorded as inserted while the scan runs, so the bibliography grows like a real
    # draft's (our suggestions only, never the answer key)
    "D": {"paper_memory": True, "session": True, "auto_cite": True},
}


class SiteRef(BaseModel):
    """One work the authors cite at a site, spelled out for a reader of the file."""

    key: str
    title: str = ""
    in_index: bool = False
    url: str = ""


class GoldSite(BaseModel):
    file: str
    line: int
    section: str
    sentence: str
    keys: list[str]
    references: list[SiteRef] = []  # the works behind `keys` (for reading)
    # "caption", "table", ... when the sentence is not running prose (CiteScout does
    # not cite there); "" otherwise
    part: str = ""


class GoldWork(BaseModel):
    key: str
    title: str = ""
    node: str | None = None  # the local index paper / external work, when resolved
    url: str = ""  # a web page the entry points to (tools, docs, blog posts)


_URL = re.compile(r"https?://[^\s{}]+")


def entry_url(entry: dict | None, raw: str = "") -> str:
    """The first web address of a .bib entry: its url field, else a \\url{...} in
    howpublished / note, else any address in the raw entry text."""
    for field in ("url", "howpublished", "note"):
        m = _URL.search((entry or {}).get(field) or "")
        if m:
            return m.group(0).rstrip(".,)")
    m = _URL.search(raw)
    return m.group(0).rstrip(".,)") if m else ""


def _raw_entries(files: dict[str, str]) -> dict[str, str]:
    out = {}
    for name, text in files.items():
        if name.endswith(".bib"):
            for m in re.finditer(
                r"@\w+\s*\{\s*([^,\s]+)\s*,(.*?)(?=\n\s*@|\Z)", text, re.DOTALL
            ):
                out[m.group(1)] = m.group(2)
    return out


def _host_path(url: str) -> tuple[str, str]:
    m = re.match(r"https?://(?:www\.)?([^/]+)(/[^?#]*)?", url.strip().lower())
    if not m:
        return "", ""
    return m.group(1), (m.group(2) or "/").rstrip("/")


def same_page(gold: str, page: str) -> bool:
    """`page` is the gold address or lies on the same site under (or above) it:
    github.com/git-lfs/git-lfs matches github.com/git-lfs/git-lfs/wiki and
    git-lfs.com does not; aws.amazon.com/s3 matches aws.amazon.com/s3/pricing."""
    gh, gp = _host_path(gold)
    ph, pp = _host_path(page)
    if not gh or gh != ph:
        return False
    if gp in ("", "/") or pp in ("", "/"):
        return gp == pp
    return pp.startswith(gp) or gp.startswith(pp)


class Gold(BaseModel):
    title: str = ""
    sites: list[GoldSite]
    works: dict[str, GoldWork]

    def nodes(self, keys: list[str]) -> set[str]:
        return {w.node for k in keys if (w := self.works.get(k)) and w.node}


def strip_cites(tex: str) -> str:
    return CITE_RE.sub("", tex)


def read_project(src: Path) -> dict[str, str]:
    """The text files of a paper folder; hidden folders (`.citescout`) are skipped."""
    out = {}
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if any(part.startswith(".") for part in rel.parts):
            continue
        if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES:
            out[rel.as_posix()] = p.read_text(encoding="utf-8", errors="replace")
    return out


def load_gold(out: Path) -> Gold:
    return Gold.model_validate_json((out / GROUND_TRUTH).read_text(encoding="utf-8"))


def _entries(files: dict[str, str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for name, text in files.items():
        if name.endswith(".bbl"):
            for k, v in parse_bbl(text).items():
                out.setdefault(k, v)
    for name, text in files.items():
        if name.endswith(".bib"):
            out.update(parse_bib(text))  # a .bib beats the compiled .bbl
    return out


def gold_sites(files: dict[str, str]) -> tuple[list[GoldSite], str]:
    main = find_main_tex(files)
    if main is None:
        raise ValueError("no main .tex file (with \\documentclass) found")
    flat, lmap = flatten_map(files, main)
    sites = []
    for s in all_sentences(flat, leak_check=False):  # named + cited is a real site
        if not s.keys:
            continue
        f, ln = lmap[s.line - 1] if 0 < s.line <= len(lmap) else (main, s.line)
        sites.append(
            GoldSite(
                file=f,
                line=ln,
                section=s.section,
                sentence=s.text,
                keys=s.keys,
                part=s.part,
            )
        )
    return sites, main


def prepare(src: Path, out: Path, db: sqlite3.Connection | None = None) -> Gold:
    """Write the test folder `out`: a copy of the paper `src` with every citation
    removed, every .bib emptied and no .bbl (cold start), plus `ground_truth.json`.
    An existing test folder (one that holds a ground truth file) is replaced; any
    other existing non-empty folder is refused."""
    import shutil

    from citescout.evaluation.sentences import _Resolver
    from citescout.index.match import external_index
    from citescout.pipeline.context import readable_title

    o, s_ = out.resolve(), src.resolve()
    if o == s_ or o in s_.parents or s_ in o.parents:
        raise ValueError(
            "the test folder must be separate from the paper's folder (not the same, "
            "not inside it, not around it)"
        )
    if out.exists() and any(out.iterdir()) and not (out / GROUND_TRUTH).exists():
        raise ValueError(f"{out} exists and is not a test folder; choose another path")
    files = read_project(src)
    sites, main = gold_sites(files)
    entries = _entries(files)
    raw = _raw_entries(files)
    keys = sorted({k for s in sites for k in s.keys})
    resolve = _Resolver(db, entries, external_index(db)) if db is not None else None
    works = {}
    for k in keys:
        ref = resolve(k) if resolve is not None else None
        works[k] = GoldWork(
            key=k,
            title=(entries.get(k) or {}).get("title", ""),
            node=ref.node if ref else None,
            url=entry_url(entries.get(k), raw.get(k, "")),
        )
    for site in sites:
        site.references = [
            SiteRef(
                key=k,
                title=works[k].title,
                in_index=works[k].node is not None,
                url=works[k].url,
            )
            for k in site.keys
        ]
    gold = Gold(
        # the flattened paper: a title macro may be defined in an included file
        title=readable_title(flatten_map(files, main)[0]),
        sites=sites,
        works=works,
    )
    if out.exists():
        shutil.rmtree(out)
    # the whole paper (figures, class files): the copy still compiles
    shutil.copytree(src, out, ignore=shutil.ignore_patterns(".*", "*.bbl"))
    for name, text in files.items():
        # only the paper's text changes; class and style files stay byte for byte
        # (the compiled .bbl, which would give the answers away, is not copied)
        if name.endswith(".bib"):
            (out / name).write_text("")
        elif name.endswith(".tex"):
            stripped = strip_cites(text)
            if stripped != text:
                (out / name).write_text(stripped, encoding="utf-8")
    (out / GROUND_TRUTH).write_text(gold.model_dump_json(indent=1), encoding="utf-8")
    return gold


# -- aligning the scan with the answer key ------------------------------------------


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _similar(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _words(a), _words(b), autojunk=False).ratio()


MIN_SIMILAR = 0.6


def align(sites: list[GoldSite], items: list[dict]) -> list[int | None]:
    """For each gold site, the index of the scan item holding the same sentence:
    same file, nearest line (within 3), most similar text; None when none fits."""
    out: list[int | None] = []
    for s in sites:
        best, best_score = None, MIN_SIMILAR
        for i, it in enumerate(items):
            if it.get("file") and it["file"] != s.file:
                continue
            if abs(int(it.get("line", 0)) - s.line) > 3:
                continue
            score = _similar(s.sentence, it.get("sentence", ""))
            if score > best_score:
                best, best_score = i, score
        out.append(best)
    return out


def _cands(item: dict) -> list[dict]:
    seen, out = set(), []
    for r in item.get("slot_results") or []:
        for c in r.get("candidates") or []:
            p = c["rec"]["paper"]
            node = f"p:{p['index_id']}" if p.get("index_id") is not None else None
            key = node or p.get("title", "").lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(
                {
                    "node": node,
                    "title": p.get("title", ""),
                    "own": c.get("own_work", False),
                }
            )
    return out


class Score(BaseModel):
    condition: str
    sites: int
    sites_found: int  # gold sites whose sentence the scan flagged as needing a citation
    extra_spots: int  # sentences flagged that the authors did not cite
    works: int
    works_in_index: int
    works_found: int  # cited works shown at a site where the authors cite them
    shown: int  # candidates shown at gold sites
    shown_author: int
    shown_linked: int
    shown_co_cited: int
    shown_other: int  # no citation evidence
    shown_outside_index: int
    own_works: int  # cited works by the authors themselves (in the index)
    own_found: int
    web_works: int = 0  # cited works outside the index that have a web address
    web_found: int = 0  # ... whose page was suggested where the authors cite them
    pages_shown: int = 0  # web pages suggested at citation sites
    seconds: float = 0.0
    tokens: int = 0
    cache_hit: int = 0
    cache_miss: int = 0
    usd: float = 0.0
    compactions: int = 0
    reused_claims: int = 0
    inserted: int = 0  # D: papers the simulated author inserted


def score(
    gold: Gold,
    report: dict,
    db: sqlite3.Connection | None,
    condition: str = "",
    own_nodes: set[str] | None = None,
    usage: dict | None = None,
) -> Score:
    from citescout.evaluation.alternatives import classify

    items = report.get("items") or []
    match = align(gold.sites, items)
    flagged = {i for i, it in enumerate(items) if it.get("needs_citation")}
    found_sites = sum(1 for m in match if m is not None and m in flagged)
    found_works: set[str] = set()
    kinds = {"author": 0, "linked": 0, "co_cited": 0, "other": 0}
    shown = outside = 0
    for s, m in zip(gold.sites, match):
        if m is None or m not in flagged:
            continue
        want = gold.nodes(s.keys)
        for c in _cands(items[m]):
            shown += 1
            if c["node"] is None:
                outside += 1
                continue
            if c["node"] in want:
                found_works |= {k for k in s.keys if gold.works[k].node == c["node"]}
            if db is not None:
                kinds[classify(c["node"], [want], db)] += 1
            elif c["node"] in want:
                kinds["author"] += 1
            else:
                kinds["other"] += 1
    web = {k for k, w in gold.works.items() if not w.node and w.url}
    web_found: set[str] = set()
    pages_shown = 0
    for s, m in zip(gold.sites, match):
        if m is None or m not in flagged:
            continue
        pages = [
            pg.get("url", "")
            for r in items[m].get("slot_results") or []
            for pg in r.get("pages") or []
        ]
        pages_shown += len(pages)
        for k in s.keys:
            if k in web and any(same_page(gold.works[k].url, u) for u in pages):
                web_found.add(k)
    own = {k for k, w in gold.works.items() if own_nodes and w.node in own_nodes}
    u = usage or {}
    return Score(
        condition=condition,
        sites=len(gold.sites),
        sites_found=found_sites,
        extra_spots=len(flagged - {m for m in match if m is not None}),
        works=len(gold.works),
        works_in_index=sum(1 for w in gold.works.values() if w.node),
        works_found=len(found_works),
        shown=shown,
        shown_author=kinds["author"],
        shown_linked=kinds["linked"],
        shown_co_cited=kinds["co_cited"],
        shown_other=kinds["other"],
        shown_outside_index=outside,
        own_works=len(own),
        own_found=len(own & found_works),
        web_works=len(web),
        web_found=len(web_found),
        pages_shown=pages_shown,
        **{k: u[k] for k in Score.model_fields if k in u},
    )


# -- one run ---------------------------------------------------------------------------


async def run_condition(
    out: Path,
    condition: str,
    settings,
    *,
    max_claims: int,
    estimate_only: bool = False,
    reuse_replies: bool = False,
) -> dict:
    """Scan the test folder `out` under `condition`; write
    `out/.citescout/runs/<condition>/report.json`
    and `usage.json`. With `estimate_only`, plan only (no model call) and return the
    estimate."""
    from citescout import llm
    from citescout.api.sessions import open_run
    from citescout.evaluation.slots_eval import estimate_usd
    from citescout.pipeline.context import build_project_context
    from citescout.pipeline.run import build_deps
    from citescout.scan import (
        TOKENS_PER_CLAIM,
        agent_bound_per_claim,
        plan_scan,
        run_scan,
    )
    from citescout.session import SessionStore

    flags = CONDITIONS[condition]
    run_dir = out / ".citescout" / "runs" / condition
    run_dir.mkdir(parents=True, exist_ok=True)
    s = settings.model_copy(deep=True)
    s.slots.paper_memory = flags["paper_memory"]
    s.slots.session = flags["session"]
    s.slots.auto_cite = flags.get("auto_cite", False)
    s.cache_path = run_dir / "replies.sqlite"  # fresh: every call goes to the model
    if s.cache_path.exists() and not reuse_replies:  # reuse: debugging a crash only
        s.cache_path.unlink()
    files = read_project(out)
    main = find_main_tex(files)
    deps = build_deps(s)
    try:
        plan = await plan_scan(files, deps, s, main=main, audit=False)
        # the same bound as the scan's own safety cap (`scan._check_slots_budget`):
        # every spot charged as if it went to the agent
        tokens = plan.estimate_tokens(0, max_claims, "slots")
        if s.slots.escalate:
            tokens += max_claims * agent_bound_per_claim(s)
        estimate = {
            "sentences": len(plan.sentences),
            "llm_calls_upper_bound": plan.llm_calls_upper_bound(0, max_claims, "slots"),
            "tokens": tokens,
            "usd_upper": round(estimate_usd(tokens, s), 2),
            "within_cap": tokens <= s.max_paid_claims * TOKENS_PER_CLAIM["pipeline"],
        }
        if estimate_only:
            return estimate
        run = None
        if flags["session"]:
            ctx = build_project_context(files, main)
            run = open_run(
                "whole-paper:" + str(out.resolve()),
                ctx,
                s,
                llm=deps.fast_llm,
                store=SessionStore(run_dir / "sessions"),
            )
        start = time.monotonic()
        with llm.count_tokens() as c:
            report = await run_scan(
                plan,
                deps,
                s,
                max_claims=max_claims,
                max_audit=0,
                mode="slots",
                escalate=s.slots.escalate,
                session_run=run,
            )
        usage = {
            "seconds": round(time.monotonic() - start, 1),
            "tokens": c.tokens,
            "cache_hit": c.cache_hit,
            "cache_miss": c.cache_miss,
            "usd": round(estimate_usd(c.tokens, s, c.cache_hit, c.cache_miss), 3),
            "compactions": c.compactions,
            "reused_claims": (run.session.stats.get("reused_claims", 0) if run else 0)
            + (run.session.stats.get("waited_claims", 0) if run else 0),
            "inserted": len(run.inserted_nodes()) if run else 0,
            "estimate": estimate,
        }
        (run_dir / "report.json").write_text(report.model_dump_json(indent=1))
        (run_dir / "usage.json").write_text(json.dumps(usage, indent=1))
        return usage
    finally:
        await deps.aclose()


# -- placement check (free) ------------------------------------------------------------


def _in_comment(text: str, at: int) -> bool:
    line = text[text.rfind("\n", 0, at) + 1 : at]
    return re.search(r"(?<!\\)%", line) is not None


def _in_math(text: str, at: int) -> bool:
    ps = max(text.rfind("\n\n", 0, at), 0)
    return len(re.findall(r"(?<!\\)\$", text[ps:at])) % 2 == 1


def place_check(out: Path) -> dict:
    """For every citation site of the answer key: find its sentence in the draft,
    place the authors' first key with the command line's placer, and check the
    result. Returns counts and the failures (free: no model call)."""
    from citescout.place import (
        DocIndex,
        apply_edits,
        cite_edit,
        insertion_point,
        locate,
    )

    gold = load_gold(out)
    files = read_project(out)
    index: dict[str, DocIndex] = {}
    counts = {"sites": len(gold.sites), "found": 0, "approximate": 0, "placed_ok": 0}
    problems: list[str] = []
    for s in gold.sites:
        text = files.get(s.file)
        where = f"{s.file}:{s.line}"
        if text is None:
            problems.append(f"{where}: file not in the draft")
            continue
        idx = index.setdefault(s.file, DocIndex(text))
        got = locate(idx, s.sentence, s.line)
        if got is None:
            problems.append(f"{where}: sentence not found: {s.sentence[:70]}")
            continue
        span, approx = got
        counts["found"] += 1
        counts["approximate"] += approx
        at = insertion_point(text, span)
        edit = cite_edit(text, at, s.keys[0])
        if edit is None:
            problems.append(f"{where}: no edit")
            continue
        new = apply_edits(text, [edit])
        bad = []
        if not span.start <= edit.start <= span.end:
            bad.append("outside the sentence")
        if _in_comment(text, edit.start):
            bad.append("inside a comment")
        if _in_math(text, edit.start):
            bad.append("inside math")
        if strip_cites(new) != text:
            bad.append("removing the cite does not give the draft back")
        if abs(text.count("\n", 0, span.start) + 1 - s.line) > 3:
            bad.append("far from the expected line")
        if bad:
            problems.append(f"{where}: {', '.join(bad)}: {s.sentence[:60]}")
        else:
            counts["placed_ok"] += 1
    return {**counts, "problems": problems}


# -- scoring what `citescout cite` wrote ----------------------------------------------

KINDS = ("author", "linked", "co_cited", "other")


def score_written(gold: Gold, result: dict, db: sqlite3.Connection | None) -> dict:
    """Judge every citation `citescout cite` inserted (`.citescout/result.json`)
    against the authors' citations of the same sentence.

    Per group (certain / tool page / likely): the authors' choice, linked to one,
    often cited together with one, no evidence; inserts at sentences the authors did
    not cite are counted apart (judged against all of the paper's citations).
    Also: how many of the authors' works were written at their sentence."""
    from citescout.evaluation.alternatives import classify

    inserted = result.get("inserted") or []
    sentences: list[dict] = []
    where: dict[tuple, int] = {}
    for i in inserted:
        k = (i["file"], i["line"], i["sentence"])
        if k not in where:
            where[k] = len(sentences)
            sentences.append(
                {"file": i["file"], "line": i["line"], "sentence": i["sentence"]}
            )
    match = align(gold.sites, sentences)
    site_of = {m: n for n, m in enumerate(match) if m is not None}
    all_nodes = {w.node for w in gold.works.values() if w.node}
    # under a publication cutoff, works dated on or after it (or of that year with no
    # date on record) could not be suggested: the reachable part of the index works
    before = result.get("before") or ""
    reachable = set(all_nodes)
    if before and db is not None:
        year = int(before[:4])
        for node in all_nodes:
            if not node.startswith("p:"):
                continue
            row = db.execute(
                "SELECT pub_date, year FROM papers WHERE id = ?", (int(node[2:]),)
            ).fetchone()
            if row is None:
                continue
            ok = row[0] < before if row[0] else (row[1] is not None and row[1] < year)
            if not ok:
                reachable.discard(node)
    groups: dict[str, dict[str, int]] = {}
    pages = {"same_page": 0, "same_site": 0, "other_site": 0, "no_page_cited_there": 0}
    found: set[str] = set()
    examples: list[str] = []
    for i in inserted:
        n = site_of.get(where[(i["file"], i["line"], i["sentence"])])
        site = gold.sites[n] if n is not None else None
        g = groups.setdefault(i["reason"], {k: 0 for k in (*KINDS, "extra", "unknown")})
        want = gold.nodes(site.keys) if site else set()
        kind = "unknown"
        if i.get("url"):
            hits = [
                k
                for k in (site.keys if site else gold.works)
                if gold.works[k].url and same_page(gold.works[k].url, i["url"])
            ]
            kind = "author" if hits else "other"
            if site:
                found |= set(hits)
            # web pages, counted apart: the authors' address, another address of the
            # same site they cite at this sentence, or a different site
            theirs = [
                gold.works[k].url
                for k in (site.keys if site else [])
                if gold.works[k].url
            ]
            if hits:
                pages["same_page"] += 1
            elif any(host_of(u) == host_of(i["url"]) for u in theirs):
                pages["same_site"] += 1
            elif theirs:
                pages["other_site"] += 1
            else:
                pages["no_page_cited_there"] += 1
        elif i.get("node"):
            if site is None:
                kind = (
                    classify(i["node"], [all_nodes], db)
                    if db is not None
                    else ("author" if i["node"] in all_nodes else "other")
                )
            elif db is not None:
                kind = classify(i["node"], [want], db)
            else:
                kind = "author" if i["node"] in want else "other"
            if site and i["node"] in want:
                found |= {k for k in site.keys if gold.works[k].node == i["node"]}
        if site is None and kind != "unknown":
            g["extra"] += 1
            if len(examples) < 40:
                examples.append(
                    f"extra ({kind}) | {i['anchor'][:40]} | {i['title'][:70]}"
                )
            continue
        g[kind] += 1
        if kind in ("other", "co_cited") and len(examples) < 40:
            examples.append(f"{kind} | {i['anchor'][:40]} | {i['title'][:70]}")
    total = {
        k: sum(g[k] for g in groups.values()) for k in (*KINDS, "extra", "unknown")
    }
    return {
        "inserted": len(inserted),
        "groups": groups,
        "pages": pages,
        "total": total,
        "sites": len(gold.sites),
        "sites_not_prose": sum(1 for x in gold.sites if x.part),
        "sites_with_an_insert": len(site_of),
        "works": len(gold.works),
        "works_in_index": len(all_nodes),
        "works_reachable": len(reachable),
        "before": before,
        "works_with_a_web_address": sum(
            1 for w in gold.works.values() if not w.node and w.url
        ),
        "works_written_at_their_sentence": len(found),
        "left_for_the_author": len(result.get("skipped") or []),
        "not_placed": len(result.get("unplaced") or []),
        "cost": result.get("cost", ""),
        "examples": examples,
    }


_NO_CITE_ARG = re.compile(
    r"^(?:ref|eqref|cref|Cref|autoref|pageref|nameref|label|cite[a-z]*|autocite"
    r"|includegraphics|url|href|input|include|begin|end|bibliography)$"
)


def _enclosing_command(text: str, at: int) -> str:
    """The command whose {...} argument encloses `at` (nearest one), or ""."""
    depth = 0
    i = at - 1
    lo = max(0, at - 2000)
    while i >= lo:
        c = text[i]
        if c == "}" and (i == 0 or text[i - 1] != "\\"):
            depth += 1
        elif c == "{" and (i == 0 or text[i - 1] != "\\"):
            if depth == 0:
                m = re.search(r"\\([A-Za-z]+)\*?(?:\[[^\]]*\])*\s*$", text[lo:i])
                return m.group(1) if m else ""
            depth -= 1
        i -= 1
    return ""


def spot_check(out: Path) -> dict:
    """Place a made-up key at several spots (start, middle, end, whole sentence) of
    every sentence a run would analyse, the way `citescout cite` does, and check
    each position. Free: no model call. Returns counts and the failures."""
    from citescout.place import (
        DocIndex,
        apply_edits,
        cite_edit,
        locate,
        mask_dead_text,
        spot_point,
        tokenize,
    )
    from citescout.scan import MIN_WORDS, is_closing_section

    files = read_project(out)
    main = find_main_tex(files)
    flat, lmap = flatten_map(files, main)
    raw: dict[str, str] = {}
    index: dict[str, DocIndex] = {}
    counts = {"sentences": 0, "found": 0, "approximate": 0, "spots": 0, "spots_ok": 0}
    problems: list[str] = []
    for s in all_sentences(flat):
        if s.abstract or s.part or is_closing_section(s.top) or s.keys:
            continue
        if len(s.text.split()) < MIN_WORDS:
            continue
        f, ln = lmap[s.line - 1] if 0 < s.line <= len(lmap) else (main, s.line)
        if f not in raw:
            raw[f] = (out / f).read_bytes().decode("utf-8")
            index[f] = DocIndex(mask_dead_text(raw[f]))
        text, idx = raw[f], index[f]
        counts["sentences"] += 1
        got = locate(idx, s.text, ln)
        where = f"{f}:{ln}"
        if got is None:
            problems.append(f"{where}: sentence not found: {s.text[:70]}")
            continue
        span, approx = got
        counts["found"] += 1
        counts["approximate"] += approx
        if abs(text.count("\n", 0, span.start) + 1 - ln) > 3:
            problems.append(f"{where}: found far from its line: {s.text[:60]}")
            continue
        toks = tokenize(s.text, comments=False)
        if not toks:
            continue
        mid = len(toks) // 2
        spots = {
            "start": (toks[0].start, toks[min(1, len(toks) - 1)].end),
            "middle": (toks[max(mid - 1, 0)].start, toks[mid].end),
            "end": (toks[-1].start, toks[-1].end),
            "whole": (0, len(s.text)),
        }
        for name, spot in spots.items():
            counts["spots"] += 1
            at = spot_point(idx.text, span, s.text, spot)
            edit = cite_edit(text, at, "KEY")
            bad = []
            if edit is None:
                bad.append("no edit")
            else:
                p = edit.start
                if not span.start <= p <= span.end:
                    bad.append("outside the sentence")
                if p > 0 and idx.text[p - 1] != text[p - 1]:
                    bad.append("inside a comment or a disabled block")
                if _in_comment(text, p):
                    bad.append("inside a comment")
                if _in_math(idx.text, p):
                    bad.append("inside math")
                cmd = _enclosing_command(idx.text, p)
                if cmd and _NO_CITE_ARG.match(cmd):
                    bad.append(f"inside the argument of \\{cmd}")
                if strip_cites(apply_edits(text, [edit])) != text:
                    bad.append("removing the cite does not give the file back")
            if bad:
                problems.append(f"{where} [{name}]: {', '.join(bad)}: {s.text[:60]}")
            else:
                counts["spots_ok"] += 1
    return {**counts, "problems": problems}
