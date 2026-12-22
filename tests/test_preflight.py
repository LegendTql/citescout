import asyncio
from types import SimpleNamespace

from citescout.preflight import check_embedder, check_sources
from citescout.sources.base import SourceError


class Src:
    def __init__(self, name, behave):
        self.name, self.behave = name, behave

    async def search(self, query, k):
        return await self.behave()


async def test_sources_that_fail_or_are_slow_are_left_out_of_the_run():
    async def ok():
        return []

    async def refuse():
        raise SourceError("openalex", 429)

    async def hang():
        await asyncio.sleep(5)

    deps = SimpleNamespace(
        sources=[Src("arxiv", ok), Src("openalex", refuse), Src("s2", hang)]
    )
    lines = await check_sources(deps, seconds=0.05)
    assert [s.name for s in deps.sources] == ["arxiv"]
    assert lines[0].startswith("arxiv: ok (")
    assert lines[1].startswith("openalex: OFF for this run (") and "429" in lines[1]
    assert lines[2] == "s2: OFF for this run (no answer in time)"


async def test_embedder_check():
    class Up:
        async def embed_query(self, texts):
            return [[0.0]]

    class Down:
        async def embed_query(self, texts):
            raise ConnectionError("refused")

    class Hang:
        async def embed_query(self, texts):
            await asyncio.sleep(5)

    assert await check_embedder(SimpleNamespace(embedder=Up())) is None
    assert await check_embedder(SimpleNamespace(embedder=Down())) == "ConnectionError"
    assert (
        await check_embedder(SimpleNamespace(embedder=Hang()), seconds=0.05)
        == "no answer in time"
    )
    assert await check_embedder(SimpleNamespace(embedder=None)) is None


async def test_the_web_search_is_checked_and_switched_off_when_it_fails():
    from citescout.preflight import check_web_search

    class Web:
        name = "deepseek"

        def __init__(self, behave):
            self.behave, self.asked = behave, []

        async def search(self, query, count=10, *, fresh=False):
            self.asked.append((query, count, fresh))
            return await self.behave()

    async def ok():
        return ["a page"]

    async def nothing():
        return []

    async def refuse():
        raise SourceError("api.deepseek.com", 402)

    async def hang():
        await asyncio.sleep(5)

    # not configured: nothing to say
    assert await check_web_search(SimpleNamespace(tools=None)) is None
    assert (
        await check_web_search(SimpleNamespace(tools=SimpleNamespace(web=None))) is None
    )
    web = Web(ok)
    finder = SimpleNamespace(web=web)
    line = await check_web_search(SimpleNamespace(tools=finder))
    assert line.startswith("web search (deepseek): ok (") and finder.web is web
    assert web.asked == [("PostgreSQL", 1, True)]  # asked past the cache
    for behave, why in (
        (refuse, "402"),
        (hang, "no answer in time"),
        (nothing, "nothing"),
    ):
        finder = SimpleNamespace(web=Web(behave))
        line = await check_web_search(SimpleNamespace(tools=finder), seconds=0.05)
        assert "OFF for this run" in line and why in line
        assert finder.web is None


async def test_the_web_search_line_names_a_provider_that_stood_in():
    from types import SimpleNamespace

    from citescout.preflight import check_web_search
    from citescout.sources.websearch import FailoverSearch, WebResult

    class P:
        def __init__(self, name, fail):
            self.name, self.fail = name, fail

        async def search(self, query, count=10, *, fresh=False):
            if self.fail:
                from citescout.sources.base import SourceError

                raise SourceError(self.name, 401)
            return [WebResult(title="PostgreSQL", url="https://www.postgresql.org/")]

    web = FailoverSearch([P("deepseek", True), P("tavily", False)])
    deps = SimpleNamespace(tools=SimpleNamespace(web=web))
    line = await check_web_search(deps)
    assert line.startswith("web search (deepseek, then tavily): ok")
    assert "answered by tavily" in line
    ok = FailoverSearch([P("deepseek", False), P("tavily", False)])
    line = await check_web_search(SimpleNamespace(tools=SimpleNamespace(web=ok)))
    assert "answered by" not in line
