"""ToolLookup: official pages and repositories from Wikidata and GitHub (no network)."""

import itertools

import pytest

from citescout.sources.base import SourceError
from citescout.sources.tools import ToolLookup

WD = "https://www.wikidata.org/w/api.php"
GH = "https://api.github.com/search/repositories"


def _claim(value, rank="normal"):
    return {"rank": rank, "mainsnak": {"datavalue": {"value": value}}}


def _entity(label, desc="", aliases=(), p856=(), p1324=(), prog=True):
    e = {
        "labels": {"en": {"language": "en", "value": label}},
        "aliases": {"en": [{"language": "en", "value": a} for a in aliases]},
        "descriptions": {"en": {"language": "en", "value": desc}} if desc else {},
        "claims": {},
    }
    if p856:
        e["claims"]["P856"] = [_claim(v) for v in p856]
    if p1324:
        e["claims"]["P1324"] = [_claim(v) for v in p1324]
    if prog:  # "programmed in": a software-like item
        e["claims"]["P277"] = [_claim("Q28865")]
    return e


class Fake:
    """Injected fetcher: Wikidata entities by id, GitHub items; records the calls."""

    def __init__(self, entities=None, repos=None, wd_error=None, gh_error=None):
        self.entities = entities or {}
        self.repos = repos or []
        self.wd_error, self.gh_error = wd_error, gh_error
        self.calls = []

    async def __call__(self, url, params):
        self.calls.append((url, dict(params)))
        if url == WD:
            if self.wd_error:
                raise self.wd_error
            if params["action"] == "wbsearchentities":
                return {"search": [{"id": q} for q in self.entities]}
            ids = params["ids"].split("|")
            return {"entities": {q: self.entities[q] for q in ids}}
        assert url == GH
        if self.gh_error:
            raise self.gh_error
        return {"items": self.repos}

    def hosts(self):
        return [u for u, _ in self.calls]


def _repo(full, desc="a db", stars=5000, fork=False, archived=False, url=None):
    owner, name = full.split("/")
    return {
        "full_name": full,
        "name": name,
        "owner": {"login": owner},
        "description": desc,
        "stargazers_count": stars,
        "fork": fork,
        "archived": archived,
        "html_url": url or f"https://github.com/{full}",
    }


def _lookup(fake, **kw):
    now = [0.0]

    async def sleep(s):
        now[0] += s

    return ToolLookup(fake, clock=lambda: now[0], sleep=sleep, **kw), now


async def test_wikidata_official_website():
    fake = Fake(
        {"Q1": _entity("Nginx", "web server", ["engine x"], ["https://nginx.org/"])}
    )
    look, _ = _lookup(fake)
    out = await look.find("nginx", "software")
    assert [p.url for p in out] == ["https://nginx.org/"]
    p = out[0]
    assert p.title == "Nginx: web server"
    assert p.raw_reference == "Wikidata official website"
    assert p.times_cited == 0
    assert p.bibtex.startswith("@misc{") and "https://nginx.org/" in p.bibtex
    assert "author" not in p.bibtex and "year" not in p.bibtex


async def test_wikidata_alias_and_compact_form_match_and_repository_fallback():
    fake = Fake(
        {
            "Q1": _entity(
                "Rocks Database",
                aliases=["Rocks-DB"],
                p1324=["https://github.com/facebook/rocksdb"],
            )
        }
    )
    look, _ = _lookup(fake)
    out = await look.find("RocksDB", "software")
    assert [p.url for p in out] == ["https://github.com/facebook/rocksdb"]
    assert out[0].raw_reference == "Wikidata source code repository"


async def test_wikidata_label_mismatch_skipped():
    fake = Fake(
        {"Q1": _entity("Nginx Unit", "app server", p856=["https://unit.nginx.org/"])}
    )
    look, _ = _lookup(fake)
    assert await look.find("nginx", "software") == []


async def test_wikidata_entity_without_site_or_repo_skipped():
    fake = Fake({"Q1": _entity("Nginx", "web server")})
    look, _ = _lookup(fake)
    assert await look.find("nginx", "software") == []


async def test_github_hit_with_stars():
    fake = Fake(
        repos=[
            _repo("redis/redis", "In-memory database", 60000),
            _repo("x/redis-cli", stars=9000),
        ]
    )
    look, _ = _lookup(fake)
    out = await look.find("Redis", "software")
    assert [p.url for p in out] == ["https://github.com/redis/redis"]
    assert out[0].title == "redis/redis: In-memory database"
    assert out[0].raw_reference == "GitHub repository, 60000 stars"
    assert out[0].times_cited == 0
    q = next(p for u, p in fake.calls if u == GH)
    assert q["q"] == "Redis in:name" and q["sort"] == "stars"


async def test_github_fewer_than_100_stars_skipped():
    fake = Fake(repos=[_repo("a/zorp", stars=99)])
    look, _ = _lookup(fake)
    assert await look.find("zorp", "software") == []


async def test_both_sources_failing_gives_empty_and_never_raises():
    err = SourceError("h", 500)
    fake = Fake(wd_error=err, gh_error=RuntimeError("boom"))
    look, _ = _lookup(fake)
    assert await look.find("zorp", "software") == []


async def test_wikidata_site_and_the_agreeing_repository_are_both_returned():
    fake = Fake(
        {
            "Q1": _entity(
                "Redis",
                "database",
                p856=["https://redis.io/"],
                p1324=["https://github.com/redis/redis"],
            )
        },
        repos=[_repo("redis/redis"), _repo("a/redis", stars=500)],
    )
    look, _ = _lookup(fake)
    out = await look.find("redis", "software")
    assert [p.url for p in out] == [
        "https://redis.io/",
        "https://github.com/redis/redis",
    ]


# --- namesakes (responses shaped like the live probe) --------------------------------


async def test_redis_rejects_the_python_library_and_the_journal():
    fake = Fake(
        {
            "Q1": _entity(
                "redis", "Python library", p1324=["https://github.com/redis/redis-py"]
            ),
            "Q2": _entity(
                "REDIS",
                "Spanish academic journal",
                p856=["https://redis.example/"],
                prog=False,
            ),
        },
        repos=[
            _repo("redis/redis", "In-memory db", 60000),
            _repo("andymccurdy/redis-py", stars=12000),
        ],
    )
    look, _ = _lookup(fake)
    out = await look.find("Redis", "software")
    assert [p.url for p in out] == ["https://github.com/redis/redis"]


async def test_ray_rejects_the_singer():
    fake = Fake(
        {
            "Q1": _entity(
                "Ray", "Japanese singer", p856=["https://singer.example/"], prog=False
            )
        },
        repos=[
            _repo("ray-project/ray", "distributed", 30000),
            _repo("foo/ray", stars=500),
        ],
    )
    look, _ = _lookup(fake)
    out = await look.find("Ray", "software")
    assert [p.url for p in out] == ["https://github.com/ray-project/ray"]


async def test_gem5_drops_the_fork():
    fake = Fake(
        repos=[
            _repo("gem5/gem5", "simulator", 1800),
            _repo("OpenXiangShan/GEM5", stars=177, fork=True),
        ]
    )
    look, _ = _lookup(fake)
    out = await look.find("gem5", "software")
    assert [p.url for p in out] == ["https://github.com/gem5/gem5"]


async def test_nginx_unchanged():
    fake = Fake(
        {"Q1": _entity("Nginx", "web server", p856=["https://nginx.org/"])},
        repos=[_repo("nginx/nginx", "web server", 34500)],
    )
    look, _ = _lookup(fake)
    out = await look.find("nginx", "software")
    assert [p.url for p in out] == [
        "https://nginx.org/",
        "https://github.com/nginx/nginx",
    ]


async def test_short_names_make_no_call():
    fake = Fake()
    look, _ = _lookup(fake)
    assert (
        await look.find("Go", "software") == []
        and await look.find("R", "software") == []
    )
    assert fake.calls == []


async def test_two_qualifying_wikidata_items_give_nothing():
    fake = Fake(
        {
            "Q1": _entity(
                "Spark", "analytics engine", p856=["https://spark.apache.org/"]
            ),
            "Q2": _entity("Spark", "browser engine", p856=["https://spark.example/"]),
        }
    )
    look, _ = _lookup(fake)
    assert await look.find("Spark", "software") == []


@pytest.mark.parametrize(
    "desc",
    [
        "musician",
        "film",
        "village in Spain",
        "software client library",
        "bindings for X",
        "wrapper for X",
        "American company",
    ],
)
async def test_non_software_descriptions_rejected(desc):
    fake = Fake({"Q1": _entity("Zorp", desc, p856=["https://zorp.io/"])})
    look, _ = _lookup(fake)
    assert await look.find("Zorp", "software") == []


async def test_company_with_software_in_description_allowed():
    fake = Fake({"Q1": _entity("Zorp", "software company", p856=["https://zorp.io/"])})
    look, _ = _lookup(fake)
    assert [p.url for p in await look.find("Zorp", "software")] == ["https://zorp.io/"]


async def test_item_without_software_property_rejected():
    fake = Fake({"Q1": _entity("Zorp", "thing", p856=["https://zorp.io/"], prog=False)})
    look, _ = _lookup(fake)
    assert await look.find("Zorp", "software") == []


async def test_documentation_kind_skips_wikidata():
    fake = Fake(
        {"Q1": _entity("Kconfig", "language", p856=["https://k.example/"])},
        repos=[_repo("a/kconfig", stars=3000)],
    )
    look, _ = _lookup(fake)
    out = await look.find("Kconfig", "documentation")
    assert [p.url for p in out] == ["https://github.com/a/kconfig"]
    assert all(u == GH for u in fake.hosts())


async def test_github_needs_owner_wikidata_url_or_dominance():
    # neither the owner, nor Wikidata, nor dominance: nothing
    fake = Fake(repos=[_repo("a/zorp", stars=5000), _repo("b/zorp", stars=3000)])
    look, _ = _lookup(fake)
    assert await look.find("zorp", "software") == []
    # dominance: >= 1000 stars and 10x the next
    fake = Fake(repos=[_repo("a/zorp", stars=5000), _repo("b/zorp", stars=400)])
    look, _ = _lookup(fake)
    assert [p.url for p in await look.find("zorp", "software")] == [
        "https://github.com/a/zorp"
    ]
    # under 1000 stars, not owned: nothing
    fake = Fake(repos=[_repo("a/zorp", stars=900)])
    look, _ = _lookup(fake)
    assert await look.find("zorp", "software") == []
    # Wikidata's repository url qualifies a small repository
    fake = Fake(
        {"Q1": _entity("Zorp", "tool", p1324=["https://github.com/a/zorp"])},
        repos=[_repo("a/zorp", stars=150), _repo("b/zorp", stars=140)],
    )
    look, _ = _lookup(fake)
    out = await look.find("zorp", "software")
    assert [p.url for p in out] == [
        "https://github.com/a/zorp"
    ]  # one page: wikidata's repo


async def test_archived_and_fork_ignored_and_one_repository_only():
    fake = Fake(
        repos=[
            _repo("zorp/zorp", stars=900, archived=True),
            _repo("x/zorp", stars=9000, fork=True),
            _repo("zorp/zorp", stars=500),
        ]
    )
    look, _ = _lookup(fake)
    out = await look.find("zorp", "software")
    assert len(out) == 1 and out[0].raw_reference == "GitHub repository, 500 stars"


async def test_wikidata_and_github_repository_disagree_keeps_wikidata():
    fake = Fake(
        {
            "Q1": _entity(
                "Redis",
                "database",
                p856=["https://redis.io/"],
                p1324=["https://github.com/other/redis"],
            )
        },
        repos=[_repo("redis/redis")],
    )
    look, _ = _lookup(fake)
    out = await look.find("redis", "software")
    assert [p.url for p in out] == ["https://redis.io/"]


@pytest.mark.parametrize(
    "url",
    [
        "https://x.org/a}b",
        "https://x.org/a b",
        "https://x.org/a\nb",
        "ftp://x.org/",
        "https://x.org/\\x",
        "javascript:alert(1)",
        "https:///nohost",
    ],
)
async def test_invalid_urls_dropped(url):
    fake = Fake(
        {"Q1": _entity("Zorp", "tool", p856=[url])}, repos=[_repo("zorp/zorp", url=url)]
    )
    look, _ = _lookup(fake)
    assert await look.find("zorp", "software") == []


async def test_bibtex_text_is_fully_escaped_and_capped():
    desc = "50% of a_b & #c $d ^e ~f \\g {h}\nnext " + "x" * 400
    fake = Fake({"Q1": _entity("Zorp", desc, p856=["https://zorp.io/a_b%20c"])})
    look, _ = _lookup(fake)
    (p,) = await look.find("zorp", "software")
    title_line = next(x for x in p.bibtex.splitlines() if x.strip().startswith("title"))
    for bad in ("50% ", " a_b", " & ", " #c", " $d", " ^e", " ~f", "\\g ", "\n"):
        assert bad not in title_line
    for good in (
        "\\%",
        "a\\_b",
        "\\&",
        "\\#c",
        "\\$d",
        "\\textasciicircum{}e",
        "\\textasciitilde{}f",
        "\\textbackslash{}g",
        "\\{h\\}",
    ):
        assert good in title_line
    assert len(p.title) <= 200 and "\n" not in p.title
    assert "\\url{https://zorp.io/a_b%20c}" in p.bibtex  # the url is unescaped


async def test_concurrent_lookups_share_requests():
    import asyncio

    fake = Fake({"Q1": _entity("Zorp", "tool", p856=["https://zorp.io/"])})
    look, _ = _lookup(fake)
    a, b = await asyncio.gather(
        look.find("zorp", "software"), look.find("Zorp", "software")
    )
    single = Fake({"Q1": _entity("Zorp", "tool", p856=["https://zorp.io/"])})
    one, _ = _lookup(single)
    await one.find("zorp", "software")
    assert a == b and len(fake.calls) == len(single.calls)


async def test_cache_is_bounded_oldest_dropped(monkeypatch):
    monkeypatch.setattr("citescout.sources.tools.CACHE_MAX", 2)
    look, _ = _lookup(Fake())
    for n in ("aaa", "bbb", "ccc"):
        await look.find(n, "software")
    assert list(look._cache) == ["bbb", "ccc"]


async def test_results_cached_per_name():
    fake = Fake(repos=[_repo("redis/redis")])
    look, _ = _lookup(fake)
    a = await look.find("Redis", "software")
    n = len(fake.calls)
    b = await look.find("redis", "documentation")
    assert a == b and len(fake.calls) == n


async def test_failure_is_not_cached():
    fake = Fake(gh_error=SourceError("api.github.com", 500))
    look, _ = _lookup(fake)
    await look.find("zorp", "software")
    n = len(fake.calls)
    await look.find("zorp", "software")
    assert len(fake.calls) > n


async def test_one_request_per_second_per_host():
    fake = Fake(
        {"Q1": _entity("Zorp", p856=["https://zorp.io/"])}, repos=[_repo("a/zorp")]
    )
    stamps = []
    now = [0.0]

    async def sleep(s):
        now[0] += s

    inner = fake.__call__

    async def timed(url, params):
        stamps.append((url, now[0]))
        return await inner(url, params)

    look = ToolLookup(timed, clock=lambda: now[0], sleep=sleep)
    await look.find("zorp", "software")
    await look.find("zorp2", "software")
    for host in (WD, GH):
        ts = [t for u, t in stamps if u == host]
        assert len(ts) >= 2
        assert all(b - a >= 1.0 for a, b in itertools.pairwise(ts))


@pytest.mark.parametrize("status", [403, 429])
async def test_github_rate_limit_stops_github_for_the_process(status, caplog):
    fake = Fake(gh_error=SourceError("api.github.com", status))
    look, _ = _lookup(fake)
    with caplog.at_level("WARNING"):
        await look.find("aaa", "software")
        n = sum(1 for u in fake.hosts() if u == GH)
        await look.find("bbb", "software")
        await look.find("ccc", "software")
    assert n == 1 and sum(1 for u in fake.hosts() if u == GH) == 1
    assert sum("rate" in r.message.lower() for r in caplog.records) == 1


async def test_empty_name():
    fake = Fake()
    look, _ = _lookup(fake)
    assert await look.find("  ", "software") == []
    assert fake.calls == []


async def test_user_agent_has_no_personal_data():
    from citescout.sources.tools import USER_AGENT

    assert "github.com/LegendTql/citescout" in USER_AGENT and "mailto" not in USER_AGENT
