"""In-memory job store for the HTTP API: long find/scan runs as pollable jobs.

At most `limits[kind]` jobs of a kind run at once; the others wait in FIFO order,
at most `max_queued[kind]` of them (more: `JobQueueFull`, HTTP 429). Finished jobs are kept `ttl_s` seconds. Must be used from inside a running event
loop (jobs are tasks on it)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
import uuid
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from pydantic import BaseModel

from citescout.api.schema import ErrorInfo, JobStatus, Progress
from citescout.pipeline.run import PaidClaimsCapError
from citescout.runs import OverBudget

log = logging.getLogger(__name__)


class Reporter:
    """What a job's work reports while it runs: `report(stage, done, total)` for
    progress and `report.partial(result)` for an early result."""

    def __init__(self, job: _Job) -> None:
        self._job = job

    def __call__(self, stage: str, done: int, total: int) -> None:
        if self._job.status == "running":
            self._job.progress = Progress(stage=stage, done=done, total=total)

    def partial(self, result: BaseModel) -> None:
        if self._job.status == "running":
            self._job.partial = result


ProgressFn = Callable[[str, int, int], None]
Work = Callable[[Reporter], Awaitable[BaseModel]]

_FINISHED = ("done", "failed", "cancelled")


@dataclass
class _Job:
    id: str
    kind: str
    work: Work
    status: str = "queued"
    progress: Progress | None = None
    partial: BaseModel | None = None
    result: BaseModel | None = None
    error: ErrorInfo | None = None
    task: asyncio.Task | None = None
    finished_at: float | None = None


def _leaf(e: BaseException) -> BaseException:
    """The one exception inside (nested) single-member exception groups."""
    while isinstance(e, BaseExceptionGroup) and len(e.exceptions) == 1:
        e = e.exceptions[0]
    return e


def error_info(e: BaseException) -> ErrorInfo:
    """Known failures keep their message; anything else reports its class name only
    (an unknown exception's text may carry URLs with keys)."""
    e = _leaf(e)
    if isinstance(e, PaidClaimsCapError):
        return ErrorInfo(code="over_cap", message=_first_line(e))
    if isinstance(e, OverBudget):
        return ErrorInfo(
            code="over_budget",
            message=_first_line(e)
            + ". What is finished is kept: scan again to continue.",
        )
    if isinstance(e, ValueError):
        return ErrorInfo(code="bad_request", message=_first_line(e))
    return ErrorInfo(code="internal", message=type(e).__name__)


def _first_line(e: BaseException) -> str:
    return ((str(e).splitlines() or [""])[0])[:500] or type(e).__name__


class JobQueueFull(RuntimeError):
    """Too many jobs of one kind are already waiting: paid work must not pile up."""

    def __init__(self, kind: str, running: int, queued: int) -> None:
        super().__init__(
            f"the server is busy: {running} {kind} job(s) running and {queued} "
            "waiting; wait for them to finish (or cancel them) and try again"
        )
        self.kind = kind


class JobStore:
    def __init__(
        self,
        limits: dict[str, int] | None = None,
        ttl_s: float = 3600,
        clock: Callable[[], float] = time.monotonic,
        max_queued: dict[str, int] | None = None,
    ) -> None:
        self._limits = dict(limits) if limits is not None else {"find": 2, "scan": 1}
        self._max_queued = (
            dict(max_queued) if max_queued is not None else {"find": 8, "scan": 2}
        )
        self._ttl = ttl_s
        self._clock = clock
        self._jobs: dict[str, _Job] = {}
        self._queues: dict[str, deque[_Job]] = {k: deque() for k in self._limits}
        self._running: dict[str, int] = dict.fromkeys(self._limits, 0)

    # -- public ---------------------------------------------------------------

    def submit(self, kind: str, work: Work) -> str:
        if kind not in self._limits:
            raise ValueError(f"unknown job kind: {kind}")
        self._purge()
        queue = self._queues[kind]
        full = self._running[kind] >= self._limits[kind]
        if full and len(queue) >= self._max_queued.get(kind, 0):
            raise JobQueueFull(kind, self._running[kind], len(queue))
        job = _Job(id=uuid.uuid4().hex, kind=kind, work=work)
        self._jobs[job.id] = job
        self._queues[kind].append(job)
        self._pump(kind)
        return job.id

    def get(self, job_id: str) -> JobStatus | None:
        self._purge()
        job = self._jobs.get(job_id)
        if job is None:
            return None
        return JobStatus(
            job_id=job.id,
            kind=job.kind,
            status=job.status,
            progress=job.progress,
            partial=job.partial if job.status == "running" else None,
            result=job.result,
            error=job.error,
        )

    def cancel(self, job_id: str) -> bool:
        """Cancel a queued or running job; False if unknown or already finished."""
        job = self._jobs.get(job_id)
        if job is None or job.status in _FINISHED:
            return False
        if job.status == "queued":
            with contextlib.suppress(ValueError):
                self._queues[job.kind].remove(job)
            self._finish(job, "cancelled")
        else:  # running: the task records "cancelled" and frees its slot
            job.status = "cancelled"
            if job.task is not None:
                job.task.cancel()
        return True

    # -- internals ------------------------------------------------------------

    def _purge(self) -> None:
        now = self._clock()
        for jid in [
            j.id
            for j in self._jobs.values()
            if j.finished_at is not None and now - j.finished_at >= self._ttl
        ]:
            del self._jobs[jid]

    def _finish(self, job: _Job, status: str) -> None:
        job.status = status
        job.finished_at = self._clock()
        job.work = None  # type: ignore[assignment]  # drop captured inputs early
        job.task = None
        job.partial = None  # superseded by the result (or the job ended)

    def _pump(self, kind: str) -> None:
        queue = self._queues[kind]
        while queue and self._running[kind] < self._limits[kind]:
            job = queue.popleft()
            self._running[kind] += 1
            job.status = "running"
            task = asyncio.get_running_loop().create_task(job.work(self._progress(job)))
            job.task = task
            # a done callback, not try/finally in a wrapper: a task cancelled before
            # its first step never enters its coroutine
            task.add_done_callback(lambda t, job=job: self._done(job, t))

    def _progress(self, job: _Job) -> Reporter:
        return Reporter(job)

    def _done(self, job: _Job, task: asyncio.Task) -> None:
        try:
            if task.cancelled() or job.status == "cancelled":
                self._finish(job, "cancelled")
            elif (e := task.exception()) is not None:
                log.warning("%s job %s failed: %s", job.kind, job.id, type(e).__name__)
                job.error = error_info(e)
                self._finish(job, "failed")
            else:
                job.result = task.result()
                self._finish(job, "done")
        finally:
            self._running[job.kind] -= 1
            self._pump(job.kind)
