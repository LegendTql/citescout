"""The content check: does the paper found fit what the sentence says about it."""

import httpx
import openai
import pytest
from fakes import FakeLLM

from citescout.models import Paper
from citescout.pipeline.content_check import MISMATCH_NOTE, content_fit
from citescout.slot_models import CiteSlot

SENT = "We store our logs in Zorp, a log-structured store."


def slot(**kw):
    base = dict(  # noqa: C408
        id="s", anchor_text="Zorp", span=(0, 4), attaches_to="name", role="use",
        thing="Zorp", property="a log-structured store", form="single",
    )  # fmt: skip
    return CiteSlot(**{**base, **kw})


def paper(abstract="We present Zorp, a log system."):
    return Paper(
        title="Zorp: a fast system for logs",
        year=2020,
        venue="OSDI",
        abstract=abstract,
    )


def fake(reply):
    return FakeLLM(lambda system, user, schema: reply)


async def test_yes_no_unsure_are_passed_through():
    for fit in ("yes", "no", "unsure"):
        llm = fake(f'{{"fit": "{fit}", "why": "w"}}')
        assert await content_fit(slot(), SENT, paper(), llm) == fit


async def test_unparseable_or_unknown_reply_is_unsure():
    assert await content_fit(slot(), SENT, paper(), fake("not json")) == "unsure"
    assert (
        await content_fit(slot(), SENT, paper(), fake('{"fit": "maybe"}')) == "unsure"
    )


async def test_non_fatal_error_is_unsure():
    def boom(system, user, schema):
        raise openai.APIConnectionError(request=httpx.Request("POST", "http://x"))

    assert await content_fit(slot(), SENT, paper(), FakeLLM(boom)) == "unsure"


async def test_fatal_error_propagates():
    def boom(system, user, schema):
        raise openai.AuthenticationError(
            "bad key",
            response=httpx.Response(401, request=httpx.Request("POST", "http://x")),
            body=None,
        )

    with pytest.raises(openai.AuthenticationError):
        await content_fit(slot(), SENT, paper(), FakeLLM(boom))


async def test_prompt_shows_sentence_property_title_and_cut_abstract():
    llm = fake('{"fit": "yes", "why": ""}')
    long_abstract = "start " + "x" * 3000 + " END"
    await content_fit(slot(), SENT, paper(long_abstract), llm)
    ((system, user, _),) = llm.calls
    assert SENT in user and "a log-structured store" in user
    assert "Zorp: a fast system for logs" in user and "OSDI" in user and "2020" in user
    assert "start " + "x" * 100 in user
    assert "END" not in user and "x" * 1200 not in user
    assert '"no"' in system and '"unsure"' in system


def test_mismatch_note_is_a_check_note():
    assert MISMATCH_NOTE.startswith("check:")


async def test_a_prompt_building_error_raises_not_unsure():
    bad = Paper.model_construct(title="t", abstract=123)  # abstract.strip() fails
    with pytest.raises(AttributeError):
        await content_fit(slot(), SENT, bad, fake('{"fit": "yes"}'))
