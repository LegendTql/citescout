from types import SimpleNamespace

from citescout.config import LLMConfig
from citescout.llm import (
    TASK_HEAD,
    VIEW_HEAD,
    OpenAICompatLLM,
    count_tokens,
    estimate_tokens,
    fit_messages,
    paper_prefix,
    task_context,
)
from citescout.models import QueryPlan

SYSTEM = (
    "# The paper being written\nTitle: LLM-42\n"
    + "".join(
        f"- [k{i}] Unrelated topic number {i} about gardening\n" for i in range(200)
    )
    + "- [vllm] vLLM: Efficient Memory Management for LLM Serving (2023)\n"
    + "Instructions: judge the papers."
)
VIEW = f'{VIEW_HEAD}\nSummary of earlier spots: serving cited.\nRecent spots in this section:\n- "x": y'


def msgs(user):
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def test_nothing_changes_within_the_budget():
    m = msgs("short task about LLM serving")
    out, steps = fit_messages(m, 1_000_000)
    assert out == m and steps == 0


def test_steps_run_in_order_only_while_over_budget():
    user = (
        f"{VIEW}\n\n{TASK_HEAD}\n"
        + "LLM serving memory " * 10
        + "\n"
        + "abstract " * 400
    )
    m = msgs(user)
    # just over: shortening the long line is enough
    out, steps = fit_messages(m, estimate_tokens(m) - 100)
    assert steps == 1 and "gardening" in out[0]["content"]
    assert out[1]["content"].count("abstract") < 400
    # tighter: the bibliography list narrows to related entries (step 3) ...
    out3, steps3 = fit_messages(m, 400)
    assert steps3 == 2 and "gardening" not in out3[0]["content"]
    assert "Recent spots" in out3[1]["content"]  # step 4 not needed yet
    # ... tighter still: the view also drops its recent spots (step 4)
    out, steps = fit_messages(m, 150)
    sys_text = out[0]["content"]
    assert "gardening" not in sys_text and "[vllm]" in sys_text
    assert "Instructions: judge the papers." in sys_text and "Title: LLM-42" in sys_text
    assert (
        "Summary of earlier spots" in out[1]["content"]
        and "Recent spots" not in out[1]["content"]
    )
    assert (
        out[1]["content"].endswith("abstract …")
        or "LLM serving memory" in out[1]["content"]
    )


def test_old_tool_results_are_cleared_first_and_the_last_kept():
    m = [{"role": "system", "content": "agent"}, {"role": "user", "content": "go"}]
    for i in range(5):
        m.append(
            {
                "role": "tool",
                "tool_call_id": str(i),
                "content": f"result {i} " + "x" * 2000,
            }
        )
    out, steps = fit_messages(m, estimate_tokens(m) - 500)
    tools = [x["content"] for x in out if x["role"] == "tool"]
    assert all(t.startswith("[cleared") for t in tools[:3])
    assert tools[3].startswith("result 3") and tools[4].startswith("result 4")
    assert steps == 1


async def test_the_client_puts_the_view_after_the_instructions_and_counts_compactions():
    seen = []

    async def create(**kw):
        seen.append(kw["messages"])
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content='{"queries": ["a"], "hypothetical_abstract": "b"}'
                    )
                )
            ],
            usage=SimpleNamespace(total_tokens=10),
        )

    client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    cfg = LLMConfig(
        base_url="http://x",
        model="m",
        api_key_env="K",
        max_context_tokens=60,
        reserve_output_tokens=10,
    )
    llm = OpenAICompatLLM(cfg, client=client)
    with count_tokens() as c, paper_prefix("PAPER: LLM-42"), task_context(VIEW):
        await llm.complete_json(
            "Plan queries.", "the claim " + "word " * 100, QueryPlan
        )
    system, user = (m["content"] for m in seen[0])
    assert system.startswith("PAPER: LLM-42\n\nPlan queries.")
    assert user.startswith(VIEW_HEAD) and TASK_HEAD in user
    assert c.compactions >= 1


def _client(seen, delay=0.0, active=None):
    import asyncio

    async def create(**kw):
        if active is not None:
            active[0] += 1
            active[1] = max(active[1], active[0])
        seen.append(kw["messages"])
        await asyncio.sleep(delay)
        if active is not None:
            active[0] -= 1
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))],
            usage=SimpleNamespace(total_tokens=5),
        )

    return SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )


async def test_warm_prefix_sends_one_call_with_the_paper_prefix_only_when_there_is_one():
    from citescout.llm import warm_prefix

    seen = []
    llm = OpenAICompatLLM(
        LLMConfig(base_url="http://x", model="m", api_key_env="K"), client=_client(seen)
    )
    assert not await warm_prefix(llm)  # no paper prefix: nothing to warm
    with paper_prefix("PAPER: LLM-42"):
        assert await warm_prefix(llm)
        assert not await warm_prefix(object())  # not an API client
    assert len(seen) == 1 and seen[0][0]["content"].startswith("PAPER: LLM-42")


async def test_requests_in_flight_are_capped():
    import asyncio

    from citescout.llm import _Ok

    seen, active = [], [0, 0]
    cfg = LLMConfig(base_url="http://x", model="m", api_key_env="K", max_concurrency=3)
    llm = OpenAICompatLLM(cfg, client=_client(seen, delay=0.02, active=active))
    await asyncio.gather(*(llm.complete_json("s", f"u{i}", _Ok) for i in range(10)))
    assert len(seen) >= 10 and active[1] == 3


def test_the_authors_decisions_survive_compaction():
    view = (
        f'{VIEW_HEAD}\nSummary of earlier spots: s.\nRecent spots in this section:\n- "x": y\n'
        "The author's decisions about this phrase:\n- rejected: h2o: H2O"
    )
    m = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": f"{view}\n\n{TASK_HEAD}\n" + "t " * 400},
    ]
    out, _ = fit_messages(m, 20)
    assert (
        "- rejected: h2o: H2O" in out[1]["content"]
        and "Recent spots" not in out[1]["content"]
    )
