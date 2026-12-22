import asyncio

import pytest

from citescout.api.jobs import JobStore
from citescout.api.schema import Cost, FindResult
from citescout.pipeline.run import PaidClaimsCapError


def result() -> FindResult:
    return FindResult(
        sentence="x", slots=[], cite_command="", cost=Cost(tokens=0, seconds=0.0)
    )


class Gate:
    """Fake work that reports it started, then waits until released."""

    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def __call__(self, progress):
        self.started.set()
        progress("work", 0, 1)
        await self.release.wait()
        progress("work", 1, 1)
        return result()


async def settle(store: JobStore, job_id: str, timeout: float = 5.0):
    async def poll():
        while store.get(job_id).status in ("queued", "running"):
            await asyncio.sleep(0)

    await asyncio.wait_for(poll(), timeout)
    return store.get(job_id)


async def test_job_runs_to_done_with_progress():
    store = JobStore()
    gate = Gate()
    jid = store.submit("find", gate)
    await asyncio.wait_for(gate.started.wait(), 5)
    st = store.get(jid)
    assert st.status == "running" and st.kind == "find"
    assert st.progress.stage == "work" and st.progress.total == 1
    gate.release.set()
    st = await settle(store, jid)
    assert st.status == "done" and isinstance(st.result, FindResult)
    assert st.error is None and st.progress.done == 1


async def test_job_limits_queue():
    store = JobStore()
    gates = [Gate() for _ in range(3)]
    ids = [store.submit("find", g) for g in gates]
    await asyncio.wait_for(gates[0].started.wait(), 5)
    await asyncio.wait_for(gates[1].started.wait(), 5)
    for _ in range(10):
        await asyncio.sleep(0)
    assert [store.get(i).status for i in ids] == ["running", "running", "queued"]
    assert not gates[2].started.is_set()
    gates[0].release.set()
    await settle(store, ids[0])
    await asyncio.wait_for(gates[2].started.wait(), 5)
    assert store.get(ids[2]).status == "running"
    gates[1].release.set()
    gates[2].release.set()
    assert (await settle(store, ids[2])).status == "done"


async def test_scan_limit_is_one_and_kinds_are_independent():
    store = JobStore()
    s1, s2, f1 = Gate(), Gate(), Gate()
    a = store.submit("scan", s1)
    b = store.submit("scan", s2)
    c = store.submit("find", f1)
    await asyncio.wait_for(s1.started.wait(), 5)
    await asyncio.wait_for(f1.started.wait(), 5)
    assert store.get(b).status == "queued"
    for g in (s1, s2, f1):
        g.release.set()
    for j in (a, b, c):
        assert (await settle(store, j)).status == "done"


async def test_cancel_queued_job():
    store = JobStore(limits={"find": 1, "scan": 1})
    g1, g2 = Gate(), Gate()
    first = store.submit("find", g1)
    second = store.submit("find", g2)
    await asyncio.wait_for(g1.started.wait(), 5)
    assert store.get(second).status == "queued"
    assert store.cancel(second) is True
    assert store.get(second).status == "cancelled"
    assert store.cancel(second) is False  # already finished
    g1.release.set()
    assert (await settle(store, first)).status == "done"
    for _ in range(10):
        await asyncio.sleep(0)
    assert not g2.started.is_set()


async def test_cancel_running_job_frees_the_slot():
    store = JobStore(limits={"find": 1, "scan": 1})
    g1, g2 = Gate(), Gate()
    first = store.submit("find", g1)
    second = store.submit("find", g2)
    await asyncio.wait_for(g1.started.wait(), 5)
    assert store.cancel(first) is True
    assert (await settle(store, first)).status == "cancelled"
    await asyncio.wait_for(g2.started.wait(), 5)
    g2.release.set()
    assert (await settle(store, second)).status == "done"


async def test_cancel_unknown_job():
    assert JobStore().cancel("nope") is False
    assert JobStore().get("nope") is None


@pytest.mark.parametrize(
    "exc, code, message",
    [
        (PaidClaimsCapError("5 claims exceed max_paid_claims=1"), "over_cap", "5 claims exceed max_paid_claims=1"),
        (ValueError("k must be at least 1"), "bad_request", "k must be at least 1"),
        (RuntimeError("https://x?api_key=SECRET"), "internal", "RuntimeError"),
        (KeyError("SECRET"), "internal", "KeyError"),
    ],
)  # fmt: skip
async def test_failures_map_to_codes(exc, code, message):
    store = JobStore()

    async def boom(progress):
        raise exc

    st = await settle(store, store.submit("scan", boom))
    assert st.status == "failed" and st.result is None
    assert st.error.code == code and st.error.message == message


async def test_unknown_error_hides_message():
    store = JobStore()

    async def boom(progress):
        raise RuntimeError("https://x?api_key=SECRET")

    st = await settle(store, store.submit("find", boom))
    assert st.error.code == "internal" and st.error.message == "RuntimeError"
    assert "SECRET" not in st.model_dump_json()


async def test_finished_jobs_expire_after_ttl():
    now = [0.0]
    store = JobStore(ttl_s=10, clock=lambda: now[0])

    async def quick(progress):
        return result()

    jid = store.submit("find", quick)
    await settle(store, jid)
    now[0] = 9.0
    assert store.get(jid) is not None
    now[0] = 10.5
    assert store.get(jid) is None


async def test_unknown_kind_rejected():
    async def quick(progress):
        return result()

    with pytest.raises(ValueError):
        JobStore().submit("bogus", quick)


async def test_queue_cap_per_kind():
    from citescout.api.jobs import JobQueueFull

    store = JobStore(limits={"find": 1, "scan": 1}, max_queued={"find": 2, "scan": 0})
    gates = [Gate() for _ in range(4)]
    ids = [store.submit("find", g) for g in gates[:3]]  # 1 running + 2 queued
    with pytest.raises(JobQueueFull) as e:
        store.submit("find", gates[3])
    assert e.value.kind == "find"
    scan_gate = Gate()
    store.submit("scan", scan_gate)  # runs at once: the queue cap is for waiting jobs
    with pytest.raises(JobQueueFull):
        store.submit("scan", Gate())
    assert store.cancel(ids[2])
    jid = store.submit("find", gates[3])  # a freed place can be used again
    for g in [*gates, scan_gate]:
        g.release.set()
    assert (await settle(store, jid)).status == "done"


def test_default_queue_caps():
    store = JobStore()
    assert store._max_queued == {"find": 8, "scan": 2}


async def test_partial_result_shows_while_running_and_goes_when_done():
    store = JobStore()
    early = FindResult(
        sentence="early", slots=[], cite_command="", cost=Cost(tokens=0, seconds=0.0)
    )
    release = asyncio.Event()
    shown = asyncio.Event()

    async def work(progress):
        progress.partial(early)
        shown.set()
        await release.wait()
        return result()

    jid = store.submit("find", work)
    await asyncio.wait_for(shown.wait(), 5)
    st = store.get(jid)
    assert (
        st.status == "running" and st.partial.sentence == "early" and st.result is None
    )
    release.set()
    st = await settle(store, jid)
    assert st.status == "done" and st.partial is None and st.result.sentence == "x"
