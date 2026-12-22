"""LLM and embedding clients for OpenAI-compatible endpoints."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import os
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Protocol, TypeVar

import openai
from pydantic import BaseModel, ValidationError

from citescout.cache import Cache
from citescout.config import LLMConfig

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_FENCE = re.compile(
    r"^\s*```(?:json)?\s*\n?(.*?)\n?\s*```\s*$", re.DOTALL | re.IGNORECASE
)
_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_THINK_OPEN = re.compile(r"^\s*<think>[^{]*", re.IGNORECASE)


class LLMOutputError(Exception):
    """The model's output failed schema validation after the corrective retry."""


# Errors a pipeline stage may swallow (falling back or skipping a batch). Anything
# else from the API (bad key, no balance, bad request, unknown model) is fatal.
TRANSIENT_LLM_ERRORS: tuple[type[Exception], ...] = (
    LLMOutputError,
    openai.APIConnectionError,
    openai.APITimeoutError,
    openai.RateLimitError,
    openai.InternalServerError,
)


# the service failed, not the request or the model's reply
SERVICE_ERRORS: tuple[type[Exception], ...] = (
    openai.APIConnectionError,  # includes APITimeoutError
    openai.RateLimitError,
    openai.InternalServerError,
)


def is_fatal_llm_error(e: BaseException) -> bool:
    """An API error that no retry or fallback fixes (bad key, no balance, no
    permission, unknown model, bad request): every API error that is not in
    TRANSIENT_LLM_ERRORS. Such errors must reach the user, never be isolated."""
    return isinstance(e, openai.APIError) and not isinstance(e, TRANSIENT_LLM_ERRORS)


class TokenCounter:
    """Tokens spent in one context (e.g. one claim), whichever LLM client spent them.
    `cache_hit` / `cache_miss`: prompt tokens the provider served from its prefix cache
    or not (DeepSeek's `prompt_cache_hit_tokens` / `_miss_tokens`; 0 when unreported)."""

    def __init__(self, parent: TokenCounter | None = None) -> None:
        self.tokens = 0
        self.cache_hit = 0
        self.cache_miss = 0
        self.compactions = 0  # prompts shrunk to fit the model's budget
        # model calls that failed although the request was fine (unreachable, timed
        # out, rate-limited, server error): what was made here is not a final result
        self.failures = 0
        self.parent = parent


_COUNTER: ContextVar[TokenCounter | None] = ContextVar(
    "citescout_token_counter", default=None
)


@contextmanager
def count_tokens() -> Iterator[TokenCounter]:
    """Count the LLM tokens spent in this context from now on.

    The counter lives in a ContextVar: asyncio tasks copy the context, so concurrent
    claims each see only their own calls (unlike the shared `tokens_used`). Counters
    nest: tokens also go to every enclosing counter.
    """
    counter = TokenCounter(_COUNTER.get())
    reset = _COUNTER.set(counter)
    try:
        yield counter
    finally:
        _COUNTER.reset(reset)


def record_tokens(n: int, cache_hit: int = 0, cache_miss: int = 0) -> None:
    """Add `n` tokens (and the prompt-cache hit / miss split, when the provider reports
    it) to the current context's counters (LLM clients call this)."""
    c = _COUNTER.get()
    while c is not None:
        c.tokens += n
        c.cache_hit += cache_hit
        c.cache_miss += cache_miss
        c = c.parent


def record_llm_failure() -> None:
    """Note in the current context's counters that a model call failed for a reason
    that is not the request's fault (see `TokenCounter.failures`)."""
    c = _COUNTER.get()
    while c is not None:
        c.failures += 1
        c = c.parent


def _record_usage(usage: object) -> int:
    """Record a response's usage; returns its total tokens."""
    spent = getattr(usage, "total_tokens", 0) or 0
    record_tokens(
        spent,
        getattr(usage, "prompt_cache_hit_tokens", 0) or 0,
        getattr(usage, "prompt_cache_miss_tokens", 0) or 0,
    )
    return spent


# The paper context put first in every system prompt of a request (`paper_memory`):
# identical across a paper's calls, so the provider's prefix cache serves it.
_PAPER_PREFIX: ContextVar[str] = ContextVar("citescout_paper_prefix", default="")
# What changed in the paper since that prefix was written (`paper_memory.frozen`): put
# last in the system prompt, behind the call's own instructions, so a change (a newly
# inserted reference) costs only these lines and not the cached text before them.
_PAPER_DELTA: ContextVar[str] = ContextVar("citescout_paper_delta", default="")


@contextmanager
def paper_prefix(text: str, delta: str = "") -> Iterator[None]:
    """Put `text` first in the system prompt of every LLM call made in this context,
    and `delta` (what changed since `text` was written) last in it."""
    reset = _PAPER_PREFIX.set(text.strip())
    reset_delta = _PAPER_DELTA.set(delta.strip() if text.strip() else "")
    try:
        yield
    finally:
        _PAPER_DELTA.reset(reset_delta)
        _PAPER_PREFIX.reset(reset)


def current_prefix() -> str:
    return _PAPER_PREFIX.get()


def with_prefix(system: str) -> str:
    """`system` behind the current paper prefix (unchanged without one)."""
    prefix = _PAPER_PREFIX.get()
    return f"{prefix}\n\n{system}" if prefix else system


def with_delta(system: str) -> str:
    """The finished system prompt followed by the paper's changes since its prefix was
    written (unchanged when there are none)."""
    delta = _PAPER_DELTA.get()
    return f"{system}\n\n{delta}" if delta else system


# The worker's view of its paper session (`session_run`): put at the start of the user
# message, after the call's instructions, so each call type's prefix stays cacheable.
_TASK_CONTEXT: ContextVar[str] = ContextVar("citescout_task_context", default="")
VIEW_HEAD = "# What this paper's session already holds"
TASK_HEAD = "# The task"


@contextmanager
def task_context(text: str) -> Iterator[None]:
    reset = _TASK_CONTEXT.set(text.strip())
    try:
        yield
    finally:
        _TASK_CONTEXT.reset(reset)


def with_task(user: str) -> str:
    """`user` behind the current session view (unchanged without one)."""
    view = _TASK_CONTEXT.get()
    return f"{view}\n\n{TASK_HEAD}\n{user}" if view else user


# -- fitting a prompt into the model's budget --------------------------------------------

CHARS_PER_TOKEN = 3.5
_VIEW_KEEP = (
    "# ",
    "Summary of earlier",
    "The author's decisions",
    "- rejected:",
    "- inserted:",
)
LONG_LINE = 600  # characters kept of a long line when shortening
KEEP_TOOL_TURNS = 2  # the last tool results always kept verbatim


def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    return int(
        sum(len(str(m.get("content") or "")) for m in messages) / CHARS_PER_TOKEN
    )


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9][a-z0-9\-]{3,}", text.lower())}


def fit_messages(
    messages: list[dict[str, Any]], budget: int
) -> tuple[list[dict[str, Any]], int]:
    """`messages` shrunk to fit `budget` prompt tokens, and how many compaction steps
    ran. In order, each only while still over the budget: (1) older tool results
    cleared (the last KEEP_TOOL_TURNS kept), (2) long lines outside the system
    prompt shortened, (3) the system prompt's bibliography list narrowed to entries
    sharing words with the rest, (4) the session view's recent spots dropped (its
    summary kept). The call's instructions, the paper title/abstract and the last
    user message's task are never cut."""
    msgs = [dict(m) for m in messages]
    steps = 0
    if estimate_tokens(msgs) <= budget:
        return msgs, 0
    # 1. older tool results
    tools = [i for i, m in enumerate(msgs) if m.get("role") == "tool"]
    for i in tools[:-KEEP_TOOL_TURNS] if KEEP_TOOL_TURNS else tools:
        text = str(msgs[i].get("content") or "")
        msgs[i]["content"] = "[cleared earlier tool result] " + text[:120]
    steps += bool(tools[:-KEEP_TOOL_TURNS])
    if estimate_tokens(msgs) <= budget:
        return msgs, steps
    # 2. long lines outside the system prompt
    for m in msgs:
        if m.get("role") == "system" or not isinstance(m.get("content"), str):
            continue
        lines = m["content"].split("\n")
        m["content"] = "\n".join(
            ln if len(ln) <= LONG_LINE else ln[:LONG_LINE] + " …" for ln in lines
        )
    steps += 1
    if estimate_tokens(msgs) <= budget:
        return msgs, steps
    # 3. the bibliography list in the system prompt
    rest = " ".join(
        str(m.get("content") or "") for m in msgs if m.get("role") != "system"
    )
    want = _words(rest)
    for m in msgs:
        if m.get("role") != "system":
            continue
        out = []
        for ln in str(m.get("content") or "").split("\n"):
            if ln.startswith("- [") and not (_words(ln) & want):
                continue
            out.append(ln)
        m["content"] = "\n".join(out)
    steps += 1
    if estimate_tokens(msgs) <= budget:
        return msgs, steps
    # 4. the session view's recent spots (keep its summary)
    for m in msgs:
        text = str(m.get("content") or "")
        if VIEW_HEAD not in text or m.get("role") != "user":
            continue
        head, _, task = text.partition(TASK_HEAD)
        keep = [  # the summary and the author's decisions are never cut
            ln for ln in head.split("\n") if ln.startswith(_VIEW_KEEP)
        ]
        m["content"] = "\n".join(keep) + "\n\n" + TASK_HEAD + task
    steps += 1
    return msgs, steps


class _Ok(BaseModel):
    ok: bool = True


WARM_SYSTEM = 'Reply with {"ok": true}.'


async def warm_prefix(llm: object) -> bool:
    """One small call carrying the current paper prefix, before a fan-out of parallel
    calls: the provider caches the prefix from it, so the parallel calls hit that
    cache. Only for a real API client; failures are ignored."""
    if not current_prefix() or not isinstance(llm, OpenAICompatLLM):
        return False
    if llm.replies is not None and llm.replies.reuse:
        return False  # experiments: a replay asks little, and this call never repeats
    try:
        await llm.complete_json(WARM_SYSTEM, f"warm-up {time.time_ns()}", _Ok)
    except Exception as e:  # noqa: BLE001 - only an optimisation
        log.info("prefix warm-up failed: %s", type(e).__name__)
        return False
    return True


def record_compactions(n: int) -> None:
    c = _COUNTER.get()
    while c is not None:
        c.compactions += n
        c = c.parent


class ToolCall(BaseModel):
    id: str
    name: str
    args: dict[str, Any] = {}  # {} when the arguments are not valid JSON
    bad_args: str | None = None  # the raw text when they were not valid JSON


class ToolTurn(BaseModel):
    text: str = ""
    calls: list[ToolCall] = []


class ToolsUnsupported(Exception):
    """The endpoint or model does not support tool calling."""


_TOOL_WORD = re.compile(
    r"\b(tools?|tool_choice|functions?|function calls?|function calling)\b"
)
_UNSUPPORTED_PHRASES = (
    "not support",
    "n't support",
    "unsupported",
    "not available",
    "not enabled",
    "unknown parameter",
    "unrecognized",
    "unexpected keyword",
    "extra inputs are not permitted",
    "extra fields not permitted",
)
_OWN_REQUEST_BUGS = (
    "role",
    "tool_call_id",
    "tool_calls",
    "parameters",
    "arguments",
    "schema",
)


def _says_tools_unsupported(message: str) -> bool:
    """True when a 400/404/422 message says the tool feature itself is unsupported:
    it names tools/functions together with a "not supported"-style phrase, and none
    of the markers of a malformed request of ours (role, tool_calls, parameters...),
    which must propagate as the original error."""
    low = message.lower()
    if not _TOOL_WORD.search(low):
        return False
    if any(m in low for m in _OWN_REQUEST_BUGS):
        return False
    return any(p in low for p in _UNSUPPORTED_PHRASES)


class LLM(Protocol):
    """`complete_tools(messages, tools) -> ToolTurn` is an optional extra method
    (not a member here: callers check `hasattr(llm, "complete_tools")`)."""

    tokens_used: int

    async def complete_json(self, system: str, user: str, schema: type[T]) -> T: ...


class Embedder(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_query(self, texts: list[str]) -> list[list[float]]: ...


class FallbackEmbedder:
    """Search queries are embedded by `primary`; while it cannot be reached, by
    `fallback`, which must serve the same model (their vectors are then the same, so
    a search does not notice). The API is called only when the GPU cannot be used:
    after a failure the primary is left alone for RETRY_PRIMARY seconds, then tried
    again, and used again as soon as it answers.

    Papers (`embed`) always go to the primary: building the index is a bulk job that
    must not move to a paid API by itself."""

    RETRY_PRIMARY = 60.0

    def __init__(self, primary: Embedder, fallback: Embedder) -> None:
        self.primary, self.fallback = primary, fallback
        self.cfg = getattr(
            primary, "cfg", None
        )  # the model the index is checked against
        self._down_until = 0.0
        self.fallback_calls = 0

    @property
    def on_fallback(self) -> bool:
        return time.monotonic() < self._down_until

    async def aclose(self) -> None:
        for e in (self.primary, self.fallback):
            close = getattr(e, "aclose", None)
            if close is not None:
                await close()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return await self.primary.embed(texts)

    async def embed_query(self, texts: list[str]) -> list[list[float]]:
        if not self.on_fallback:
            was_down = self._down_until > 0
            try:
                out = await self.primary.embed_query(texts)
            except openai.APIConnectionError as e:
                if self._down_until == 0:
                    log.warning(
                        "The embedding server cannot be reached (%s): search queries "
                        "go to the fallback API until it is back.",
                        type(e).__name__,
                    )
                self._down_until = time.monotonic() + self.RETRY_PRIMARY
            else:
                if was_down:
                    log.warning("The embedding server is back: it is used again.")
                    self._down_until = 0.0
                return out
        self.fallback_calls += 1
        return await self.fallback.embed_query(texts)


def embedder_model(embedder: object) -> str | None:
    """The model name an embedder uses (`LocalEmbedder.model`, `.cfg.model`), if any."""
    model = getattr(embedder, "model", None) or getattr(
        getattr(embedder, "cfg", None), "model", None
    )
    return model if isinstance(model, str) and model else None


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _make_client(cfg: LLMConfig, client: openai.AsyncOpenAI | None):
    if client is not None:
        return client
    if cfg.api_key_env:
        key = os.environ.get(cfg.api_key_env, "")
        if not key:
            raise RuntimeError(
                f"Environment variable {cfg.api_key_env} is not set or empty"
            )
    else:
        key = "not-needed"  # keyless local server; the SDK still wants a string
    return openai.AsyncOpenAI(
        base_url=cfg.base_url, api_key=key, timeout=90.0, max_retries=2
    )


def _strip_fence(text: str) -> str:
    text = _THINK_BLOCK.sub("", text)
    text = _THINK_OPEN.sub("", text)  # unterminated reasoning before the JSON
    m = _FENCE.match(text)
    return m.group(1) if m else text.strip()


class ReplyLog:
    """Model replies saved by one test run of a paper and reused by later runs of it
    (experiments: `cite --record` / `--replay`). A reused reply costs nothing; a
    prompt that changed is asked and added, so a run after a code change pays only for
    what the change altered.

    The key is the call itself (model, paper context, instructions, task, schema or
    tools) without the parts that depend on the order in which spots finish: the
    session view (`with_task`) and the bibliography delta (`with_delta`). With them in
    the key a rerun of unchanged code would find almost nothing again.

    `reuse` False records only: the run's cost and time stay those of a first run."""

    def __init__(self, path: Path, reuse: bool) -> None:
        self.store = Cache(path)
        self.reuse = reuse
        self.reused = 0  # replies taken from the store
        self.asked = 0  # replies the model gave (and the store kept)

    def get(self, key: str) -> Any | None:
        return self.store.get(key) if self.reuse else None

    def put(self, key: str, value: Any) -> None:
        self.asked += 1
        self.store.set(key, value)

    def keep(self, key: str, value: Any) -> None:
        """Store a part of a reply under its own key (not counted as asked): the
        judge's verdict on one paper (`relevance._judge_batch`)."""
        self.store.set(key, value)

    def summary(self) -> str:
        return f"model replies: {self.reused:,} reused, {self.asked:,} asked"

    def close(self) -> None:
        self.store.close()


class RecordedEmbedder:
    """Search-query vectors of an experiment (`cite --record` / `--replay`), kept in
    the reply log next to the model replies. The provider returns slightly different
    vectors for the same text from call to call (up to 0.002 in a dimension), enough
    to move the papers at the edge of a search's top results, and with them the judge
    batches after; a replay takes the recorded vector, so the same code finds the same
    papers and its model calls are found again. Paper vectors (`embed`) are not kept."""

    def __init__(self, inner: Embedder, replies: ReplyLog) -> None:
        self.inner, self.replies = inner, replies
        self.cfg = getattr(inner, "cfg", None)

    def __getattr__(self, name: str) -> Any:  # model, on_fallback, aclose, ...
        return getattr(self.inner, name)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return await self.inner.embed(texts)

    async def embed_query(self, texts: list[str]) -> list[list[float]]:
        model = embedder_model(self.inner) or ""
        keys = [
            "emb:" + hashlib.sha256(json.dumps([model, t]).encode()).hexdigest()
            for t in texts
        ]
        out: list[list[float] | None] = [self.replies.get(k) for k in keys]
        todo = [i for i, v in enumerate(out) if v is None]
        if todo:
            new = await self.inner.embed_query([texts[i] for i in todo])
            for i, vec in zip(todo, new, strict=True):
                out[i] = [round(x, 6) for x in vec]  # the same in both modes
                self.replies.keep(keys[i], out[i])
        return [v for v in out if v is not None]


class OpenAICompatLLM:
    def __init__(
        self,
        cfg: LLMConfig,
        client: openai.AsyncOpenAI | None = None,
        cache: Cache | None = None,
    ) -> None:
        self.cfg = cfg
        self.client = _make_client(cfg, client)
        self.cache = cache
        self.replies: ReplyLog | None = None  # experiments only (`ReplyLog`)
        self.tokens_used = 0
        self._limit: tuple[object, asyncio.Semaphore] | None = None

    def _slots(self) -> asyncio.Semaphore:
        """At most `cfg.max_concurrency` requests in flight (per event loop)."""
        loop = asyncio.get_running_loop()
        if self._limit is None or self._limit[0] is not loop:
            self._limit = (loop, asyncio.Semaphore(self.cfg.max_concurrency))
        return self._limit[1]

    async def aclose(self) -> None:
        await self.client.close()

    async def _create(self, **kw: Any):
        """One chat request. While the model's host cannot be reached, a batch run
        (`wait_seconds` > 0) waits for it instead of going on with weaker answers; a
        failure that is not the request's fault is noted (`record_llm_failure`)."""
        try:
            return await _wait_for_server(
                lambda: self.client.chat.completions.create(**kw),
                self.cfg.wait_seconds,
                service=f"the model server ({self.cfg.model})",
                key=f"llm:{self.cfg.base_url}",
                timeouts=False,
            )
        except SERVICE_ERRORS:
            record_llm_failure()
            raise

    async def _chat(self, messages: list[dict[str, str]]) -> str:
        async with self._slots():
            resp = await self._create(
                model=self.cfg.model,
                messages=messages,
                temperature=0,
                response_format={"type": "json_object"},
            )
        self.tokens_used += _record_usage(getattr(resp, "usage", None))
        return resp.choices[0].message.content or ""

    async def complete_tools(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> ToolTurn:
        """One tool-calling turn (OpenAI chat format). Not cached (only kept in a
        `ReplyLog` during experiments). Errors propagate as in `complete_json`, except
        an API error saying tools are unsupported. The paper prefix (if any) goes first
        in the first system message."""
        rkey = self._reply_key("tools", messages, tools) if self.replies else None
        if self.replies is not None and rkey is not None:
            hit = self.replies.get(rkey)
            if isinstance(hit, str):
                try:
                    turn = ToolTurn.model_validate_json(hit)
                except ValidationError:
                    pass
                else:
                    self.replies.reused += 1
                    return turn
        turn = await self._tool_turn(messages, tools)
        if self.replies is not None and rkey is not None:
            self.replies.put(rkey, turn.model_dump_json())
        return turn

    async def _tool_turn(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> ToolTurn:
        if current_prefix() and messages and messages[0].get("role") == "system":
            messages = [
                {
                    **messages[0],
                    "content": with_delta(with_prefix(str(messages[0]["content"]))),
                },
                *messages[1:],
            ]
        if _TASK_CONTEXT.get():  # the session view goes before the first user turn
            first = next(
                (i for i, m in enumerate(messages) if m.get("role") == "user"), None
            )
            if first is not None:
                messages = list(messages)
                messages[first] = {
                    **messages[first],
                    "content": with_task(str(messages[first].get("content") or "")),
                }
        messages, shrunk = fit_messages(messages, self.cfg.prompt_budget)
        record_compactions(shrunk)
        try:
            async with self._slots():
                resp = await self._create(
                    model=self.cfg.model,
                    messages=messages,
                    tools=tools,
                    temperature=0,
                )
        except (
            openai.BadRequestError,
            openai.NotFoundError,
            openai.UnprocessableEntityError,
        ) as e:
            if _says_tools_unsupported(str(e)):
                raise ToolsUnsupported(str(e)) from e
            raise
        self.tokens_used += _record_usage(getattr(resp, "usage", None))
        msg = resp.choices[0].message
        calls = []
        for i, tc in enumerate(getattr(msg, "tool_calls", None) or []):
            raw = tc.function.arguments or ""
            args: dict[str, Any] = {}
            bad: str | None = None
            try:
                parsed = json.loads(raw) if raw.strip() else {}
                if isinstance(parsed, dict):
                    args = parsed
                else:
                    bad = raw
            except ValueError:
                bad = raw
            calls.append(
                ToolCall(
                    id=tc.id or f"call_{i}",
                    name=tc.function.name,
                    args=args,
                    bad_args=bad,
                )
            )
        return ToolTurn(text=msg.content or "", calls=calls)

    def _cache_key(self, system: str, user: str, schema: type[BaseModel]) -> str:
        raw = json.dumps(
            [
                self.cfg.base_url,
                self.cfg.model,
                with_delta(with_prefix(system)),
                with_task(user),
                schema.__name__,
                schema.model_json_schema(),
            ],
            sort_keys=True,
        )
        return "llm:" + hashlib.sha256(raw.encode()).hexdigest()

    def _reply_key(self, kind: str, *parts: Any) -> str:
        """`ReplyLog` key: the call without the session view and the bibliography
        delta (see there); the paper context is in it."""
        raw = json.dumps(
            [kind, self.cfg.base_url, self.cfg.model, current_prefix(), *parts],
            sort_keys=True,
            default=str,
        )
        return "reply:" + hashlib.sha256(raw.encode()).hexdigest()

    async def complete_json(self, system: str, user: str, schema: type[T]) -> T:
        rkey = (
            self._reply_key(
                "json", system, user, schema.__name__, schema.model_json_schema()
            )
            if self.replies
            else None
        )
        if self.replies is not None and rkey is not None:
            hit = self.replies.get(rkey)
            if isinstance(hit, str):
                try:
                    got = schema.model_validate_json(hit)
                except ValidationError:
                    pass  # recorded under an older schema: ask the model again
                else:
                    self.replies.reused += 1
                    return got
        key = self._cache_key(system, user, schema) if self.cache else None
        if self.cache is not None and key is not None:
            hit = self.cache.get(key)
            if isinstance(hit, str):
                try:
                    return schema.model_validate_json(hit)
                except ValidationError:
                    pass  # stale entry from an older schema: ask the model again
        result = await self._complete(system, user, schema)
        if self.cache is not None and key is not None:
            self.cache.set(key, result.model_dump_json())
        if self.replies is not None and rkey is not None:
            self.replies.put(rkey, result.model_dump_json())
        return result

    async def _complete(self, system: str, user: str, schema: type[T]) -> T:
        # the paper prefix (identical across a paper's calls) goes first, then the
        # call's own instructions: the provider's prefix cache serves the shared part
        full_system = with_delta(
            f"{with_prefix(system)}\n\nRespond with a single JSON object matching this "
            f"JSON schema:\n{json.dumps(schema.model_json_schema())}"
        )
        messages = [
            {"role": "system", "content": full_system},
            {"role": "user", "content": with_task(user)},
        ]
        messages, shrunk = fit_messages(messages, self.cfg.prompt_budget)
        record_compactions(shrunk)
        reply = await self._chat(messages)
        try:
            return schema.model_validate_json(_strip_fence(reply))
        except ValidationError as first:
            error = str(first)
        messages += [
            {"role": "assistant", "content": reply},
            {
                "role": "user",
                "content": (
                    f"Your previous reply was not valid: {error}\n"
                    "Reply again with only a valid JSON object matching the schema."
                ),
            },
        ]
        reply = await self._chat(messages)
        try:
            return schema.model_validate_json(_strip_fence(reply))
        except ValidationError as e:
            raise LLMOutputError(f"LLM output invalid after retry: {e}") from e


class OpenAICompatEmbedder:
    def __init__(
        self,
        cfg: LLMConfig,
        batch_size: int = 10,
        client: openai.AsyncOpenAI | None = None,
    ) -> None:
        self.cfg = cfg
        self.batch_size = batch_size
        self.client = _make_client(cfg, client)

    async def aclose(self) -> None:
        await self.client.close()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return await self._embed(texts, self.cfg.model)

    async def embed_query(self, texts: list[str]) -> list[list[float]]:
        """Embed search queries with `query_model` (falls back to `model`), each
        preceded by `query_prefix` when set."""
        if self.cfg.query_prefix:
            texts = [self.cfg.query_prefix + t for t in texts]
        return await self._embed(texts, self.cfg.query_model or self.cfg.model)

    async def _create(self, model: str, batch: list[str]):
        return await _wait_for_server(
            lambda: self.client.embeddings.create(
                model=model,
                input=batch,
                **({"dimensions": self.cfg.dimensions} if self.cfg.dimensions else {}),
            ),
            self.cfg.wait_seconds,
            key=f"embed:{self.cfg.base_url}",
        )

    async def _embed(self, texts: list[str], model: str) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i : i + self.batch_size]
            resp = await self._create(model, batch)
            items = sorted(resp.data, key=lambda d: d.index)
            out.extend(list(d.embedding) for d in items)
        return out


EMBED_RETRY_EVERY = 5.0  # seconds between tries while the server is unreachable


class ServiceGone(BaseException):
    """A service a batch run cannot do without did not come back within the wait.

    Not an `Exception` on purpose: the many places that turn a failed search into
    "go on without it" must not swallow it. The run stops; its finished work is kept
    (the journal) and the same command continues it later."""


# service -> [when it was first found unreachable, when it last was]. One clock per
# service for the whole process, not per call: a run stops after `wait_seconds` of
# outage even though each waiting spot is cut off by its own time limit long before,
# and the calls of the next spot go on waiting on the same clock. It is cleared when
# the service answers; an outage nobody looked at for OUTAGE_GAP seconds is over.
_DOWN: dict[str, list[float]] = {}
OUTAGE_GAP = 60.0


async def _sleep(seconds: float) -> None:
    await asyncio.sleep(seconds)


def reset_service_clocks() -> None:
    _DOWN.clear()


async def _wait_for_server(
    create,
    wait_seconds: float,
    sleep=None,
    *,
    service: str = "the embedding server",
    key: str | None = None,
    timeouts: bool = True,
):
    """`await create()`; while the server cannot be reached, try again every
    EMBED_RETRY_EVERY seconds until it has been unreachable for `wait_seconds`
    (0: no waiting), counted from the first failed call of any caller (`key` names the
    service; None: this call only). `timeouts=False`: a request that timed out is not
    "unreachable" and is raised at once (the caller's own time limit handles it)."""
    sleep = sleep or _sleep
    clock: dict[str, list[float]] = _DOWN if key is not None else {}
    k = key or ""
    while True:
        try:
            out = await create()
        except openai.APIConnectionError as e:
            if not timeouts and isinstance(e, openai.APITimeoutError):
                raise
            if wait_seconds <= 0:
                raise
            now = time.monotonic()
            seen = clock.get(k)
            if seen is None or now - seen[1] > OUTAGE_GAP:
                clock[k] = seen = [now, now]
                log.warning(
                    "%s unreachable; waiting up to %.0f s for it", service, wait_seconds
                )
            seen[1] = now
            if now - seen[0] >= wait_seconds:
                clock.pop(k, None)  # the next run starts its own wait
                raise ServiceGone(
                    f"{service} did not answer for {wait_seconds:.0f} s"
                ) from None
            await sleep(EMBED_RETRY_EVERY)
        else:
            if clock.pop(k, None) is not None:
                log.warning("%s is back; going on", service)
            return out


LOCAL_EMBED_MODEL = "BAAI/bge-small-en-v1.5"


class LocalEmbedder:
    """CPU embeddings via fastembed (ONNX); the model downloads once into cache_dir."""

    def __init__(
        self,
        model: str = LOCAL_EMBED_MODEL,
        batch_size: int = 64,
        cache_dir: Path | None = None,
    ) -> None:
        try:
            from fastembed import TextEmbedding
        except ImportError:
            raise RuntimeError(
                "local embeddings need: pip install 'citescout[local]'"
            ) from None
        self.model = model
        self.batch_size = batch_size
        self._te = TextEmbedding(
            model_name=model, cache_dir=str(cache_dir) if cache_dir else None
        )

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        return [
            [float(x) for x in v]
            for v in self._te.embed(texts, batch_size=self.batch_size)
        ]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return await asyncio.to_thread(self._embed_sync, texts)

    async def embed_query(self, texts: list[str]) -> list[list[float]]:
        return await self.embed(texts)

    async def aclose(self) -> None:
        return None
