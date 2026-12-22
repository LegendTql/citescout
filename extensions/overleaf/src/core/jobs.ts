import type { Progress } from "@citescout/shared";
import type { Req, Res } from "./protocol";

export interface JobOpts {
  onProgress: (p: Progress) => void;
  /** The user pressed Cancel. */
  cancelled: () => boolean;
  /** The running job's id, then null when it is over (for a cancel on page unload). */
  onJob?: (jobId: string | null) => void;
  sleep?: (ms: number) => Promise<void>;
  pollMs?: number;
  /** An early result while the job still runs (the search agent refines some slots); called once. */
  onPartial?: (data: unknown) => void;
}

type Status = { status: string; progress?: Progress | null; result?: unknown; partial?: unknown };

/** Start a find/scan job through the worker, then poll it with one short `job`
 * message at a time. Whenever polling stops without a final state (Cancel, lost
 * server, extension reloaded) the server job is cancelled: paid work must not run on
 * for a page that gave up. */
export async function runJob(send: (req: Req) => Promise<Res>, start: Req, o: JobOpts): Promise<Res> {
  const started = await send(start);
  if (!started.ok) return started;
  const jobId = (started.data as { jobId: string }).jobId;
  const sleep = o.sleep ?? ((ms: number) => new Promise<void>((r) => setTimeout(r, ms)));
  o.onJob?.(jobId);
  let final = false;
  let partialShown = false;
  try {
    for (;;) {
      if (o.cancelled()) return { ok: false, message: "Cancelled." };
      const r = await send({ type: "job", jobId });
      if (!r.ok) {
        if (r.final) final = true;
        return r;
      }
      const st = r.data as Status;
      if (st.status === "done") {
        final = true;
        return { ok: true, data: st.result };
      }
      if (st.progress) o.onProgress(st.progress);
      if (st.partial && o.onPartial && !partialShown) {
        partialShown = true;
        o.onPartial(st.partial);
      }
      await sleep(o.pollMs ?? 1000);
      if (o.cancelled()) return { ok: false, message: "Cancelled." };
    }
  } finally {
    if (!final) await send({ type: "cancel", jobId }).catch(() => undefined);
    o.onJob?.(null);
  }
}
