import asyncio

import httpx
import openai
import pytest
from fakes import FakeLLM

from citescout.slot_models import PageSuggestion
from citescout.sources.pages import SELECT_SYSTEM, PageFinder, names_it
from citescout.sources.websearch import WebResult

DEBIAN = WebResult(
    title="git-lfs(1) — git-lfs — Debian testing",
    url="https://manpages.debian.org/testing/git-lfs/git-lfs.1.en.html#1",
    text="git-lfs - Work with large files in Git repositories",
)
REPO = WebResult(
    title="Git Large File Storage",
    url="https://github.com/git-lfs/git-lfs/blob/a662a6dbfe/README.md",
    text="Git LFS is a command line extension for managing large files with Git.",
)
PAPER = WebResult(title="Git LFS paper", url="https://arxiv.org/abs/1234.5678")


class Lookup:
    def __init__(self, pages=None):
        self.pages, self.calls = pages or [], []

    async def find(self, name, kind):
        self.calls.append((name, kind))
        return list(self.pages)


class Web:
    name = "fake"

    def __init__(self, results=None, error=None, delay=0.0):
        self.results, self.error, self.delay = results or [], error, delay
        self.queries = []

    async def search(self, query, count=10, *, fresh=False):
        self.queries.append((query, count))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return list(self.results)


def picker(answer):
    return FakeLLM(lambda system, user, schema: answer)


def finder(web, llm, lookup=None, **kw):
    return PageFinder(lookup, web, llm, **kw)


@pytest.mark.parametrize(
    ("name", "title", "url", "text", "want"),
    [
        (
            "Git LFS",
            "Git Large File Storage",
            "https://github.com/git-lfs/git-lfs",
            "",
            True,
        ),
        ("NetApp ONTAP", "ONTAP software", "https://www.netapp.com/ontap/", "", True),
        ("PostgreSQL", "The database", "https://www.postgresql.org/", "", True),
        # one word of a longer name may be missing (Dell dropped "EMC")
        (
            "Dell EMC Data Domain",
            "PowerProtect Data Domain",
            "https://www.dell.com/x",
            "",
            True,
        ),
        # a page about something else
        ("PostgreSQL", "MySQL: the database", "https://www.mysql.com/", "", False),
        (
            "Git LFS",
            "Git - git-ls-files Documentation",
            "https://git-scm.com/docs/git-ls-files",
            "",
            False,
        ),
        ("!!", "anything", "https://example.org", "", False),
        # versions, sizes and coded names must stand as a whole in the title or address
        (
            "Llama 3.1",
            "Introducing Llama 3.1",
            "https://ai.meta.com/blog/meta-llama-3-1/",
            "",
            True,
        ),
        (
            "Llama 3.2",
            "Model cards",
            "https://llama.com/docs/model-cards/llama3_2",
            "",
            True,
        ),
        (
            "Llama 3.1 8B",
            "meta-llama/Llama-3.1-8B",
            "https://huggingface.co/meta-llama/Llama-3.1-8B",
            "",
            True,
        ),
        (
            "Amazon EC2",
            "Amazon EC2 - Cloud Compute",
            "https://aws.amazon.com/ec2/",
            "",
            True,
        ),
        ("Amazon S3", "Cloud Object Storage", "https://aws.amazon.com/s3/", "", True),
        # ... the extract of a family page mentions every version: not enough
        (
            "Llama 4",
            "meta-llama/llama-models",
            "https://github.com/meta-llama/llama-models",
            "Llama 4 is here",
            False,
        ),
        (
            "Llama 3.1 8B",
            "llama-models",
            "https://github.com/meta-llama/llama-models",
            "Llama 3.1 8B",
            False,
        ),
        # ... and a part of another number or name does not count
        ("Llama 4", "Llama in 2024", "https://llama.example/2024", "", False),
        ("Llama 4", "Llama 4.1 released", "https://llama.example/llama-4-1", "", False),
        ("Llama 3.1", "Llama 3.11", "https://llama.example/3.11", "", False),
        ("Llama 3.2", "Llama 2", "https://llama.example/2", "the second model", False),
        (
            "Amazon EC2",
            "Compute guide",
            "https://docs.example/AWSEC2/latest/",
            "",
            False,
        ),
    ],
)
def test_names_it(name, title, url, text, want):
    assert names_it(name, WebResult(title=title, url=url, text=text)) is want


async def test_a_curated_page_is_taken_as_it_is_and_nothing_is_searched():
    known = PageSuggestion(
        title="Nginx", url="https://nginx.org/", raw_reference="Wikidata",
        times_cited=0, bibtex="@misc{nginxpage,\n}",
    )  # fmt: skip
    web, llm, look = Web([REPO]), picker('{"pick": 1, "exact": true}'), Lookup([known])
    f = finder(web, llm, look)
    assert await f.find("Nginx", "software") == [known]
    assert look.calls == [("Nginx", "software")]
    assert web.queries == [] and llm.calls == [] and f.searches == 0
    assert known.verified and known.found_by == ""  # the defaults of curated pages


async def test_the_web_page_is_selected_cleaned_checked_and_dated():
    web = Web([DEBIAN, PAPER, REPO])
    llm = picker('{"pick": 2, "exact": true, "why": "Official  git-lfs repository"}')
    f = finder(web, llm, Lookup())
    pages = await f.find("  Git   LFS ", "software")
    # only the name goes out, in a fixed query
    assert web.queries == [("Git LFS official site", 10)]
    system, user, _ = llm.calls[0]
    assert system == SELECT_SYSTEM and user.startswith("Name: Git LFS\n\nResults:\n")
    # the page of a paper is not offered; addresses are the ones to cite
    assert "arxiv.org" not in user
    assert "1. git-lfs(1)" in user and "html#1" not in user
    assert "2. Git Large File Storage\n   https://github.com/git-lfs/git-lfs\n" in user
    [p] = pages
    assert p.url == "https://github.com/git-lfs/git-lfs"
    assert p.found_by == "web search" and p.verified
    assert p.raw_reference == "web search: Official git-lfs repository"
    assert p.times_cited == 0
    assert p.bibtex == (
        "@misc{gitlfspage,\n"
        "  title = {{Git Large File Storage}},\n"
        "  key = {Git Large File Storage},\n"
        "  howpublished = {\\url{https://github.com/git-lfs/git-lfs}}\n"
        "}"  # the page was not opened: no access date is claimed
    )
    # asked again: no new search, no new model call
    assert await f.find("Git LFS") == pages
    assert f.searches == 1 and len(llm.calls) == 1


@pytest.mark.parametrize(
    "reply", ['{"pick": null}', '{"pick": 0}', '{"pick": 9}', "{}"]
)
async def test_no_page_when_the_model_chooses_none_or_an_impossible_number(reply):
    web, llm = Web([DEBIAN, REPO]), picker(reply)
    f = finder(web, llm)
    assert await f.find("Git LFS") == []
    assert await f.find("Git LFS") == []  # "none" is remembered too
    assert f.searches == 1


async def test_a_page_is_confirmed_only_when_it_is_exact_and_carries_the_name():
    other = WebResult(title="MySQL", url="https://www.mysql.com/", text="A database")
    f = finder(Web([other]), picker('{"pick": 1, "exact": true}'))
    [p] = await f.find("PostgreSQL")
    assert p.url == "https://www.mysql.com/" and p.verified is False
    # the right thing, but the model calls it a family page, a regional copy or
    # another variant (or does not say): listed, never written
    for reply in ('{"pick": 1, "exact": false}', '{"pick": 1}'):
        [p] = await finder(Web([REPO]), picker(reply)).find("Git LFS")
        assert p.url == "https://github.com/git-lfs/git-lfs" and p.verified is False
    [p] = await finder(Web([REPO]), picker('{"pick": 1, "exact": true}')).find(
        "Git LFS"
    )
    assert p.verified is True


async def test_translated_copies_are_not_offered_when_english_pages_are_asked_for():
    ja = WebResult(title="Git LFS", url="https://docs.github.com/ja_jp/lfs")
    ro = WebResult(title="Git LFS", url="https://learn.microsoft.com/ro-ro/git/lfs")
    en = WebResult(title="Git LFS", url="https://docs.github.com/en-us/lfs")
    web, llm = Web([ja, ro, en]), picker('{"pick": 1, "exact": true}')
    web.lang = "en"
    [p] = await finder(web, llm).find("Git LFS")
    assert p.url == "https://docs.github.com/en-us/lfs"
    assert "ja_jp" not in llm.calls[0][1] and "ro-ro" not in llm.calls[0][1]
    # a provider asked for any language keeps them
    web2, llm2 = Web([ja, en]), picker('{"pick": 1, "exact": true}')
    await finder(web2, llm2).find("Git LFS")
    assert "ja_jp" in llm2.calls[0][1]


async def test_nothing_is_trusted_without_a_model_and_short_names_are_not_searched():
    web = Web([REPO])
    assert await finder(web, None).find("Git LFS") == []
    assert (
        await finder(None, picker('{"pick": 1, "exact": true}')).find("Git LFS") == []
    )
    assert await finder(web, picker('{"pick": 1, "exact": true}')).find("R") == []
    assert web.queries == []


async def test_a_failing_search_or_selection_gives_nothing_and_is_tried_again():
    web = Web(error=RuntimeError("HTTP 504"))
    f = finder(web, picker('{"pick": 1, "exact": true}'))
    assert await f.find("Git LFS") == []
    web.error, web.results = None, [REPO]
    assert [p.url for p in await f.find("Git LFS")] == [
        "https://github.com/git-lfs/git-lfs"
    ]
    assert f.searches == 2
    # the model answers nonsense: nothing, and nothing remembered
    f2 = finder(Web([REPO]), picker("not json"))
    assert await f2.find("Git LFS") == []
    f2.llm = picker('{"pick": 1, "exact": true}')
    assert len(await f2.find("Git LFS")) == 1


async def test_a_fatal_model_error_is_not_swallowed():
    def boom(system, user, schema):
        raise openai.AuthenticationError(
            "bad key",
            response=httpx.Response(401, request=httpx.Request("POST", "http://x")),
            body=None,
        )

    with pytest.raises(openai.AuthenticationError):
        await finder(Web([REPO]), FakeLLM(boom)).find("Git LFS")


async def test_no_results_or_only_papers_means_no_model_call():
    llm = picker('{"pick": 1, "exact": true}')
    f = finder(Web([PAPER]), llm)
    assert await f.find("Git LFS") == [] and llm.calls == []


async def test_concurrent_requests_for_one_name_share_one_search():
    web, llm = Web([REPO], delay=0.02), picker('{"pick": 1, "exact": true}')
    f = finder(web, llm)
    a, b, c = await asyncio.gather(
        f.find("Git LFS"), f.find("git-lfs"), f.find("Git  LFS")
    )
    assert a == b == c and len(a) == 1
    assert len(web.queries) == 1 and len(llm.calls) == 1


async def test_the_run_has_a_limit_of_searches(caplog):
    web = Web([REPO])
    f = finder(web, picker('{"pick": 1, "exact": true}'), max_searches=2)
    assert len(await f.find("Git LFS")) == 1
    assert len(await f.search("xet storage blog")) == 1
    assert await f.find("PostgreSQL") == [] and await f.search("more") == []
    assert f.searches == 2 and len(web.queries) == 2
    assert caplog.text.count("limit of 2 searches") == 1


async def test_general_search_returns_cleaned_results_and_never_raises():
    web = Web([DEBIAN, PAPER, REPO, REPO])
    f = finder(web, None)
    got = await f.search("git lfs", 5)
    # a general search may return a paper's page; only the copy is dropped
    assert [r.url for r in got] == [
        "https://manpages.debian.org/testing/git-lfs/git-lfs.1.en.html",
        "https://arxiv.org/abs/1234.5678",
        "https://github.com/git-lfs/git-lfs",
    ]
    assert await f.search("   ") == []
    web.error = RuntimeError("down")
    assert await f.search("git lfs") == []
    assert finder(None, None).web_on is False and f.web_on is True
    assert await finder(None, None).search("x") == []


async def test_an_encyclopedia_is_never_offered_and_addresses_lose_view_parameters():
    wiki = WebResult(
        title="Rolling hash - Wikipedia",
        url="https://en.wikipedia.org/wiki/Rolling_hash",
    )
    model = WebResult(
        title="Qwen/Qwen2.5-3B-Instruct · Hugging Face",
        url="https://huggingface.co/Qwen/Qwen2.5-3B-Instruct?inference_provider=featherless-ai",
        text="Qwen2.5-3B-Instruct",
    )
    web = Web([wiki, model])
    llm = picker('{"pick": 1, "exact": true, "why": "the model page"}')
    [p] = await finder(web, llm, Lookup()).find("Qwen2.5-3B-Instruct", "software")
    _, user, _ = llm.calls[0]
    assert "wikipedia" not in user.lower()
    assert p.url == "https://huggingface.co/Qwen/Qwen2.5-3B-Instruct"
    assert "inference_provider" not in p.bibtex
    # only an encyclopedia found: nothing to choose from, no model call
    llm2 = picker('{"pick": 1, "exact": true}')
    assert await finder(Web([wiki]), llm2).find("rolling hash") == []
    assert llm2.calls == []
    # the general search drops it too
    got = await finder(Web([wiki, model]), None).search("rolling hash")
    assert [r.url for r in got] == ["https://huggingface.co/Qwen/Qwen2.5-3B-Instruct"]
