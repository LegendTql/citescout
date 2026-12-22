import httpx
import pytest
import respx

from citescout.cache import Cache
from citescout.config import WebSearchConfig
from citescout.http import HttpClient
from citescout.sources.base import SourceError
from citescout.sources.websearch import (
    DeepSeekSearch,
    WebResult,
    canonical_url,
    clean,
    host_of,
    make_web_search,
)

SEARCH = "https://api.deepseek.com/v1/tools/search"


@pytest.fixture
def http(tmp_path):
    return HttpClient(Cache(tmp_path / "c.db"), None, max_retries=0)


@pytest.mark.parametrize(
    ("url", "want"),
    [
        # what the search engine really returns
        ("https://xxhash.com/#1", "https://xxhash.com/"),
        (
            "https://huggingface.co/blog/xet-on-the-hub?trk=public_post_comment",
            "https://huggingface.co/blog/xet-on-the-hub",
        ),
        ("https://www.gurobi.com/?_gl=1%2Aegge&gbraid=x", "https://www.gurobi.com/"),
        ("https://example.org/p?id=7&utm_source=x", "https://example.org/p?id=7"),
        # a file, a branch or a commit of a repository stands for the repository
        (
            "https://github.com/git-lfs/git-lfs/blob/a662a6dbfe/README.md",
            "https://github.com/git-lfs/git-lfs",
        ),
        (
            "https://github.com/meta-llama/llama-models/tree/main/models/",
            "https://github.com/meta-llama/llama-models",
        ),
        (
            "https://raw.githubusercontent.com/yudhajaya/git-lfs/refs/heads/main/README.md",
            "https://github.com/yudhajaya/git-lfs",
        ),
        # the same for a file view on Hugging Face (models, datasets, spaces)
        (
            "https://huggingface.co/meta-llama/Llama-3.1-70B/blob/main/README.md",
            "https://huggingface.co/meta-llama/Llama-3.1-70B",
        ),
        (
            "https://huggingface.co/datasets/org/name/tree/main/data",
            "https://huggingface.co/datasets/org/name",
        ),
        (
            "https://huggingface.co/docs/hub/en/model-cards",
            "https://huggingface.co/docs/hub/en/model-cards",
        ),
        (
            "https://huggingface.co/blog/from-files-to-chunks",
            "https://huggingface.co/blog/from-files-to-chunks",
        ),
        # ... but an issue or the wiki is a page of its own
        (
            "https://github.com/huggingface/peft/issues/938",
            "https://github.com/huggingface/peft/issues/938",
        ),
        ("https://github.com/git-lfs/git-lfs", "https://github.com/git-lfs/git-lfs"),
        # not a page to cite
        ("ftp://example.org/x", ""),
        ("javascript:alert(1)", ""),
        ("not a url", ""),
        ("", ""),
    ],
)
def test_canonical_url(url, want):
    assert canonical_url(url) == want


def test_host_of():
    assert host_of("https://www.PostgreSQL.org/docs/") == "postgresql.org"
    assert host_of("nonsense") == ""


def test_clean_keeps_the_first_of_each_address_and_can_drop_pages_of_papers():
    rs = [
        WebResult(title="xxHash", url="https://xxhash.com/#1"),
        WebResult(title="xxHash again", url="https://xxhash.com/"),
        WebResult(title="A paper", url="https://arxiv.org/abs/2604.17104"),
        WebResult(title="   ", url="https://example.org/untitled"),
        WebResult(title="bad", url="mailto:x@example.org"),
    ]
    assert [r.url for r in clean(rs)] == [
        "https://xxhash.com/",
        "https://arxiv.org/abs/2604.17104",
    ]
    assert [r.title for r in clean(rs, papers=False)] == ["xxHash"]


@respx.mock
async def test_deepseek_search_sends_the_query_and_reads_the_results(http):
    route = respx.post(SEARCH).mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Git  Large File\nStorage",
                        "url": "https://git-lfs.com/#1",
                        "snippet": "short",
                        "summary": "An open source Git extension " + "x" * 2000,
                        "site_name": "git-lfs.com",
                        "date": "2026-10-20T16:00:00+00:00",
                        "authority": 3,
                    },
                    {"title": "no date", "url": "https://a.example/", "snippet": "s"},
                    {"title": 5, "url": "https://bad.example/"},  # malformed: skipped
                    "junk",
                ]
            },
        )
    )
    s = DeepSeekSearch(http, "https://api.deepseek.com/", "sk-secret")
    got = await s.search("  Git   LFS official site ", 7)
    sent = route.calls[0].request
    import json

    assert json.loads(sent.content) == {
        "query": "Git LFS official site lang:en",
        "count": 7,
    }
    assert sent.headers["Authorization"] == "Bearer sk-secret"
    assert [r.title for r in got] == ["Git Large File Storage", "no date"]
    assert got[0].url == "https://git-lfs.com/#1"  # cleaning is the caller's step
    assert got[0].text.startswith("An open source") and len(got[0].text) == 600
    assert got[0].date == "2026-10-20T16:00:00+00:00" and got[1].date is None
    assert got[1].text == "s"
    # the same search again is answered from the cache; `fresh` asks again
    await s.search("Git LFS official site", 7)
    assert route.call_count == 1
    await s.search("Git LFS official site", 7, fresh=True)
    assert route.call_count == 2
    await http.aclose()


@respx.mock
async def test_the_key_is_not_part_of_what_is_cached(http, tmp_path):
    respx.post(SEARCH).mock(return_value=httpx.Response(200, json={"results": []}))
    await DeepSeekSearch(http, "https://api.deepseek.com", "sk-one").search("q")
    raw = (tmp_path / "c.db").read_bytes()
    assert b"sk-one" not in raw
    await http.aclose()


@respx.mock
async def test_a_failing_provider_raises_and_an_empty_answer_does_not(http):
    respx.post(SEARCH).mock(return_value=httpx.Response(402, json={"error": {}}))
    s = DeepSeekSearch(http, "https://api.deepseek.com", "k", lang="")
    with pytest.raises(SourceError):
        await s.search("anything")
    respx.post(SEARCH).mock(return_value=httpx.Response(200, json={"results": []}))
    assert await s.search("something else") == []
    respx.post(SEARCH).mock(return_value=httpx.Response(200, json=["odd"]))
    assert await s.search("odd answer") == []
    await http.aclose()


def test_make_web_search_is_off_without_a_provider_or_a_key(http, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    on = WebSearchConfig()
    assert on.provider == "deepseek"  # the default models' provider
    assert make_web_search(on, http) is None  # no key: off
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    assert make_web_search(WebSearchConfig(provider="off"), http) is None
    s = make_web_search(on, http)
    assert isinstance(s, DeepSeekSearch) and s.name == "deepseek"
    assert s.url == "https://api.deepseek.com/v1/tools/search"


# -- a second provider and failover ------------------------------------------------

TAVILY = "https://api.tavily.com/search"


@respx.mock
async def test_tavily_search_sends_the_query_and_reads_the_results(http):
    import json

    from citescout.sources.websearch import TavilySearch

    route = respx.post(TAVILY).mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Git  Large File\nStorage",
                        "url": "https://git-lfs.com/",
                        "content": "An open source Git extension " + "x" * 2000,
                        "score": 0.9,
                    },
                    {"title": 5, "url": "https://bad.example/"},  # malformed: skipped
                ]
            },
        )
    )
    out = await TavilySearch(http, "tv-key", "en").search("git  lfs", 50)
    assert [(r.title, r.url, r.site) for r in out] == [
        ("Git Large File Storage", "https://git-lfs.com/", "git-lfs.com")
    ]
    assert len(out[0].text) == 600
    req = route.calls[0].request
    assert req.headers["Authorization"] == "Bearer tv-key"
    # no language operator (that is DeepSeek's), at most 20 results, the plain search
    assert json.loads(req.content) == {
        "query": "git lfs",
        "max_results": 20,
        "search_depth": "basic",
    }


class _Provider:
    def __init__(self, name, script):
        self.name, self.script, self.calls = name, list(script), 0

    async def search(self, query, count=10, *, fresh=False):
        self.calls += 1
        r = self.script.pop(0) if self.script else []
        if isinstance(r, Exception):
            raise r
        return r


def _page(site):
    return [WebResult(title=site, url=f"https://{site}/")]


async def test_failover_moves_on_and_lets_a_provider_rest(monkeypatch):
    from citescout.sources import websearch as ws

    now = [0.0]
    monkeypatch.setattr(ws.time, "monotonic", lambda: now[0])
    a = _Provider("a", [SourceError("a", 429), _page("a2")])
    b = _Provider("b", [_page("b1"), _page("b2")])
    f = ws.FailoverSearch([a, b], "en")
    assert f.name == "a, then b" and f.lang == "en"

    assert (await f.search("q"))[0].title == "b1" and f.last == "b"
    # while `a` rests it is not asked at all
    assert (await f.search("q"))[0].title == "b2"
    assert (a.calls, b.calls) == (1, 2) and f.used == {"b": 2}
    # after its rest the first choice is back
    now[0] += ws.COOLDOWN + 1
    assert (await f.search("q"))[0].title == "a2" and f.last == "a"
    assert f.used == {"b": 2, "a": 1}


async def test_failover_rests_longer_after_a_used_up_quota(monkeypatch):
    from citescout.sources import websearch as ws

    now = [0.0]
    monkeypatch.setattr(ws.time, "monotonic", lambda: now[0])
    a = _Provider("a", [SourceError("a", 432)])
    b = _Provider("b", [])
    f = ws.FailoverSearch([a, b])
    await f.search("q")
    now[0] += ws.COOLDOWN + 1
    await f.search("q")
    assert a.calls == 1  # still resting: a quota does not come back in a minute
    now[0] += ws.QUOTA_COOLDOWN
    await f.search("q")
    assert a.calls == 2


async def test_failover_refused_key_is_named_once_and_not_asked_again(caplog):
    import logging

    from citescout.sources import websearch as ws

    a = _Provider("a", [SourceError("a", 401)])
    b = _Provider("b", [_page("b1"), _page("b2")])
    f = ws.FailoverSearch([a, b])
    with caplog.at_level(logging.WARNING, logger="citescout.sources.websearch"):
        await f.search("q")
        await f.search("q")
    assert a.calls == 1 and b.calls == 2
    said = [r.getMessage() for r in caplog.records]
    assert len(said) == 1 and "a refused the key (HTTP 401)" in said[0]


async def test_failover_bad_request_is_not_passed_on_and_all_down_raises():
    from citescout.sources import websearch as ws

    a = _Provider("a", [SourceError("a", 400)])
    b = _Provider("b", [_page("b1")])
    with pytest.raises(SourceError) as e:
        await ws.FailoverSearch([a, b]).search("q")
    assert e.value.status == 400 and b.calls == 0  # our request: nobody else is asked

    a = _Provider("a", [SourceError("a", 503)])
    b = _Provider("b", [SourceError("b", None, "circuit open")])
    f = ws.FailoverSearch([a, b])
    with pytest.raises(SourceError, match="circuit open"):
        await f.search("q")
    with pytest.raises(SourceError, match="resting"):
        await f.search("q")
    assert (a.calls, b.calls) == (1, 1)
    # an empty answer is an answer, not a failure
    c = _Provider("c", [[]])
    assert await ws.FailoverSearch([c, _Provider("d", [_page("d")])]).search("q") == []


def test_make_web_search_builds_the_configured_order(http, monkeypatch):
    from citescout.sources.websearch import FailoverSearch, TavilySearch

    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    cfg = WebSearchConfig(fallback=["tavily", "deepseek"])
    assert cfg.order == ["deepseek", "tavily"]
    # a fallback without its key is left out: one provider, as before
    assert isinstance(make_web_search(cfg, http), DeepSeekSearch)
    monkeypatch.setenv("TAVILY_API_KEY", "t")
    both = make_web_search(cfg, http)
    assert isinstance(both, FailoverSearch) and both.name == "deepseek, then tavily"
    assert both.lang == "en"
    only = make_web_search(WebSearchConfig(provider="tavily"), http)
    assert isinstance(only, TavilySearch) and only.lang == "en"
    assert WebSearchConfig(provider="off", fallback=["tavily"]).order == []
    # the first choice without a key: the fallback serves alone
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    assert isinstance(make_web_search(cfg, http), TavilySearch)


def test_search_fee_prices_each_provider():
    from citescout.sources.websearch import search_fee

    cfg = WebSearchConfig(fallback=["tavily"])
    assert search_fee(object(), 10, cfg) == (pytest.approx(0.0075), "")

    from types import SimpleNamespace

    web = SimpleNamespace(used={"deepseek": 7, "tavily": 3})
    fee, note = search_fee(web, 10, cfg)
    assert fee == pytest.approx(7 * 0.00075 + 3 * 0.008) and note == "3 via tavily"
