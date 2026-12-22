from types import SimpleNamespace

import httpx
import openai
import pytest
from fakes import FakeLLM

from citescout.config import LLMConfig
from citescout.llm import (
    OpenAICompatLLM,
    ToolCall,
    ToolsUnsupported,
    ToolTurn,
    _says_tools_unsupported,
    count_tokens,
    is_fatal_llm_error,
)

CFG = LLMConfig(base_url="http://x", model="m", api_key_env="DEEPSEEK_API_KEY")
TOOLS = [{"type": "function", "function": {"name": "f", "parameters": {}}}]
MSGS = [{"role": "user", "content": "hi"}]


def _call(id_, name, args):
    return SimpleNamespace(id=id_, function=SimpleNamespace(name=name, arguments=args))


class StubTools:
    def __init__(self, content=None, tool_calls=None, error=None, tokens=9):
        self.content, self.tool_calls = content, tool_calls
        self.error, self.tokens = error, tokens
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def create(self, **kw):
        self.requests.append(kw)
        if self.error:
            raise self.error
        msg = SimpleNamespace(content=self.content, tool_calls=self.tool_calls)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=msg)],
            usage=SimpleNamespace(total_tokens=self.tokens),
        )


def _status_error(cls, status, message):
    req = httpx.Request("POST", "http://x")
    return cls(message, response=httpx.Response(status, request=req), body=None)


async def test_two_tool_calls_parsed():
    c = StubTools(
        content=None,
        tool_calls=[_call("a", "f", '{"q": 1}'), _call("b", "g", '{"x": "y"}')],
    )
    turn = await OpenAICompatLLM(CFG, client=c).complete_tools(MSGS, TOOLS)
    assert turn.text == ""
    assert [(t.id, t.name, t.args) for t in turn.calls] == [
        ("a", "f", {"q": 1}),
        ("b", "g", {"x": "y"}),
    ]
    req = c.requests[0]
    assert req["tools"] == TOOLS and req["messages"] == MSGS
    assert req["temperature"] == 0 and "response_format" not in req


async def test_invalid_json_arguments():
    c = StubTools(tool_calls=[_call("a", "f", "{not json")])
    turn = await OpenAICompatLLM(CFG, client=c).complete_tools(MSGS, TOOLS)
    assert turn.calls[0].args == {} and turn.calls[0].bad_args == "{not json"


async def test_plain_text_reply():
    c = StubTools(content="done", tool_calls=None)
    turn = await OpenAICompatLLM(CFG, client=c).complete_tools(MSGS, TOOLS)
    assert turn.text == "done" and turn.calls == []


async def test_tokens_recorded():
    c = StubTools(content="x", tokens=11)
    llm = OpenAICompatLLM(CFG, client=c)
    with count_tokens() as counter:
        await llm.complete_tools(MSGS, TOOLS)
    assert llm.tokens_used == 11 and counter.tokens == 11


@pytest.mark.parametrize(
    "cls,status", [(openai.BadRequestError, 400), (openai.NotFoundError, 404)]
)
async def test_tools_unsupported(cls, status):
    err = _status_error(cls, status, "This model does not support tools")
    llm = OpenAICompatLLM(CFG, client=StubTools(error=err))
    with pytest.raises(ToolsUnsupported):
        await llm.complete_tools(MSGS, TOOLS)


async def test_other_bad_request_propagates():
    err = _status_error(openai.BadRequestError, 400, "context too long")
    llm = OpenAICompatLLM(CFG, client=StubTools(error=err))
    with pytest.raises(openai.BadRequestError):
        await llm.complete_tools(MSGS, TOOLS)


async def test_fatal_error_propagates():
    err = _status_error(openai.AuthenticationError, 401, "bad key")
    llm = OpenAICompatLLM(CFG, client=StubTools(error=err))
    with pytest.raises(openai.AuthenticationError) as ei:
        await llm.complete_tools(MSGS, TOOLS)
    assert is_fatal_llm_error(ei.value)


async def test_fake_llm_scripted_tool_turns():
    boom = RuntimeError("boom")
    t1 = ToolTurn(text="a", calls=[ToolCall(id="1", name="f")])
    fake = FakeLLM(lambda s, u, sc: "", tool_turns=[t1, boom])
    assert await fake.complete_tools(MSGS, TOOLS) is t1
    with pytest.raises(RuntimeError, match="boom"):
        await fake.complete_tools(MSGS, TOOLS)
    with pytest.raises(AssertionError, match="exhausted"):
        await fake.complete_tools(MSGS, TOOLS)
    assert len(fake.tool_calls_seen) == 3
    assert fake.tool_calls_seen[0] == MSGS


@pytest.mark.parametrize(
    "cls,status,message",
    [
        (openai.BadRequestError, 400, "Unknown parameter: 'tools'"),
        (
            openai.BadRequestError,
            400,
            "function calling is not supported for this model",
        ),
        (openai.UnprocessableEntityError, 422, "Extra inputs are not permitted: tools"),
    ],
)
async def test_tools_unsupported_messages(cls, status, message):
    llm = OpenAICompatLLM(
        CFG, client=StubTools(error=_status_error(cls, status, message))
    )
    with pytest.raises(ToolsUnsupported):
        await llm.complete_tools(MSGS, TOOLS)


@pytest.mark.parametrize(
    "cls,status,message",
    [
        (
            openai.BadRequestError,
            400,
            (
                "messages with role 'tool' must be a response to a preceding "
                "message with 'tool_calls'"
            ),
        ),
        (openai.BadRequestError, 400, "tools[0].function.parameters invalid"),
        (openai.NotFoundError, 404, "model not found"),
    ],
)
async def test_own_request_errors_propagate(cls, status, message):
    llm = OpenAICompatLLM(
        CFG, client=StubTools(error=_status_error(cls, status, message))
    )
    with pytest.raises(cls) as ei:
        await llm.complete_tools(MSGS, TOOLS)
    assert is_fatal_llm_error(ei.value)


@pytest.mark.parametrize(
    "message,expected",
    [
        ("This model does not support tools", True),
        ("tool_choice is not available", True),
        ("Tools are unsupported here", True),
        ("The functions field doesn't support this", True),
        ("model not found", False),
        ("tools[0].function.parameters invalid", False),
        ("tool arguments not supported as string", False),
        ("tool schema unsupported", False),
        ("tool_call_id not supported", False),
        ("context too long", False),
        ("a tooling issue is unsupported", False),
    ],
)
def test_says_tools_unsupported(message, expected):
    assert _says_tools_unsupported(message) is expected
