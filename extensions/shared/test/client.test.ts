import { test, expect } from "vitest";
import { createHmac, webcrypto } from "node:crypto";
import {
  ApiError, BadServerUrl, Busy, CiteScoutClient, validServerUrl, JobFailed, ServerDown, ServerIdentity, Timeout, Unauthorized,
} from "../src/client";
import { messageForError } from "../src/messages";

type Call = { url: string; init: RequestInit };
const TOKEN = "s3cret-token";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status, headers: { "content-type": "application/json" },
  });
}

const HEALTH = { ok: true, version: "x", schema_version: "1", index_ready: true,
  per_claim_usd: 0, per_audit_usd: 0, proof: null };

function proofFor(nonce: string, port = 47321, token = TOKEN): string {
  return createHmac("sha256", token).update(`citescout-health-v1:${port}:${nonce}`).digest("hex");
}

/** The user's real server: answers a health nonce with the right proof. */
function realHealth(url: string): Response {
  const nonce = new URL(url).searchParams.get("nonce");
  return json({ ...HEALTH, proof: nonce ? proofFor(nonce) : null });
}

const isHealth = (url: string) => new URL(url).pathname === "/v1/health";

function mk(handler: (url: string, init: RequestInit) => Response | Promise<Response>) {
  const calls: Call[] = [];
  const f = (async (input: any, init: RequestInit = {}) => {
    const url = String(input);
    calls.push({ url, init });
    // Health answers like the real server unless the test handles it itself.
    if (isHealth(url)) {
      const r = await handler(url, init);
      if (r.status !== 299) return r;
      return realHealth(url);
    }
    return handler(url, init);
  }) as typeof fetch;
  const client = new CiteScoutClient({
    baseUrl: "http://127.0.0.1:47321", token: TOKEN, fetch: f, pollMs: 1, crypto: webcrypto as any,
  });
  return { client, calls };
}

const findReq = { query: "x" } as any;

const PASS = () => new Response(null, { status: 299 });

test("find polls until done and reports progress", async () => {
  let polls = 0;
  const { client } = mk((url, init) => {
    if (isHealth(url)) return PASS();
    if (url.endsWith("/v1/find")) return json({ job_id: "j1" }, 202);
    polls++;
    if (polls === 1) return json({ job_id: "j1", kind: "find", status: "queued" });
    if (polls === 2)
      return json({ job_id: "j1", kind: "find", status: "running",
        progress: { stage: "find", done: 0, total: 1 } });
    return json({ job_id: "j1", kind: "find", status: "done", result: { slots: [] } });
  });
  const seen: any[] = [];
  const res = await client.find(findReq, (p) => seen.push(p));
  expect(res).toEqual({ slots: [] });
  expect(seen).toEqual([{ stage: "find", done: 0, total: 1 }]);
});

test("find hands over an early result once, then resolves with the final one", async () => {
  let polls = 0;
  const early = { request_id: "r1", slots: [{ id: "s1", refining: true }] };
  const { client } = mk((url) => {
    if (isHealth(url)) return PASS();
    if (url.endsWith("/v1/find")) return json({ job_id: "j9" }, 202);
    polls++;
    if (polls <= 2) return json({ job_id: "j9", kind: "find", status: "running", partial: early });
    return json({ job_id: "j9", kind: "find", status: "done", result: { slots: [{ id: "s1", refining: false }] } });
  });
  const partials: any[] = [];
  const res = await client.find(findReq, undefined, undefined, (r) => partials.push(r));
  expect(partials).toEqual([early]); // shown once although polled twice
  expect(res).toEqual({ slots: [{ id: "s1", refining: false }] });
});

test("refused connection → ServerDown", async () => {
  const f = (async () => { throw new TypeError("fetch failed"); }) as typeof fetch;
  const c = new CiteScoutClient({ baseUrl: "http://127.0.0.1:1", token: TOKEN, fetch: f, crypto: webcrypto as any });
  await expect(c.health()).rejects.toBeInstanceOf(ServerDown);
});

test("401 → Unauthorized", async () => {
  const { client } = mk((url) => isHealth(url) ? PASS() :
    json({ error: { code: "unauthorized", message: "bad token" } }, 401));
  await expect(client.search({ query: "q" } as any)).rejects.toBeInstanceOf(Unauthorized);
});

test("other error bodies → ApiError with code and status", async () => {
  const { client } = mk((url) => isHealth(url) ? PASS() :
    json({ error: { code: "no_index", message: "nope" } }, 503));
  const e = await client.search({ query: "q" } as any).catch((x) => x);
  expect(e).toBeInstanceOf(ApiError);
  expect(e.code).toBe("no_index");
  expect(e.status).toBe(503);
});

test("failed job → JobFailed with code", async () => {
  const { client, calls } = mk((url) => isHealth(url) ? PASS() :
    url.endsWith("/v1/scan")
      ? json({ job_id: "j2" }, 202)
      : json({ job_id: "j2", kind: "scan", status: "failed",
          error: { code: "over_cap", message: "too big" } }));
  const e = await client.scan({ project_id: "p" } as any).catch((x) => x);
  expect(e).toBeInstanceOf(JobFailed);
  expect(e.code).toBe("over_cap");
  // the job reached a final state: nothing to cancel
  expect(calls.some((c) => c.init.method === "DELETE")).toBe(false);
});

test("abort cancels the job", async () => {
  const ac = new AbortController();
  const { client, calls } = mk((url, init) => {
    if (isHealth(url)) return PASS();
    if (url.endsWith("/v1/find")) return json({ job_id: "j3" }, 202);
    if (init.method === "DELETE") return json({ cancelled: true });
    ac.abort();
    return json({ job_id: "j3", kind: "find", status: "running" });
  });
  const e = await client.find(findReq, undefined, ac.signal).catch((x) => x);
  expect(e.name).toBe("AbortError");
  const del = calls.find((c) => c.init.method === "DELETE");
  expect(del?.url).toBe("http://127.0.0.1:47321/v1/jobs/j3");
});

test("sends bearer token, never in the URL, never to health", async () => {
  const { client, calls } = mk((url) => isHealth(url) ? PASS() : new Response(null, { status: 204 }));
  await client.health();
  await client.feedback({} as any);
  expect(calls.length).toBe(2);
  for (const c of calls) {
    const auth = new Headers(c.init.headers).get("authorization");
    expect(auth).toBe(isHealth(c.url) ? null : `Bearer ${TOKEN}`);
    expect(c.url).not.toContain(TOKEN);
  }
});

test("errors never contain the token", async () => {
  const { client } = mk((url) => isHealth(url) ? PASS() : json({ error: { code: "x", message: "m" } }, 500));
  const e = await client.search({ query: "q" } as any).catch((x) => x);
  expect(String(e.message)).not.toContain(TOKEN);
});

test("zip upload sets application/zip", async () => {
  const { client, calls: all } = mk((url) => isHealth(url) ? PASS() :
    json({ project_id: "p", main: null, tex_files: [], bib_files: [] }));
  const calls = () => all.filter((c) => !isHealth(c.url));
  await client.uploadProject(new ArrayBuffer(4));
  expect(new Headers(calls()[0]!.init.headers).get("content-type")).toBe("application/zip");
  expect(calls()[0]!.url).toBe("http://127.0.0.1:47321/v1/projects");
  await client.uploadProject({ files: { "a.tex": "x" }, main: null });
  expect(new Headers(calls()[1]!.init.headers).get("content-type")).toBe("application/json");
});

test("feedback accepts 204", async () => {
  const { client } = mk((url) => isHealth(url) ? PASS() : new Response(null, { status: 204 }));
  await expect(client.feedback({} as any)).resolves.toBeUndefined();
});

test("cancelled job → JobFailed('cancelled')", async () => {
  const { client } = mk((url) => isHealth(url) ? PASS() :
    url.endsWith("/v1/find")
      ? json({ job_id: "j4" }, 202)
      : json({ job_id: "j4", kind: "find", status: "cancelled" }));
  const e = await client.find(findReq).catch((x) => x);
  expect(e).toBeInstanceOf(JobFailed);
  expect(e.code).toBe("cancelled");
});

test("abort during poll sleep → DELETE sent and AbortError", async () => {
  const ac = new AbortController();
  const calls: Call[] = [];
  const f = (async (input: any, init: RequestInit = {}) => {
    calls.push({ url: String(input), init });
    if (isHealth(String(input))) return realHealth(String(input));
    if (String(input).endsWith("/v1/find")) return json({ job_id: "j5" }, 202);
    if (init.method === "DELETE") return json({ cancelled: true });
    setTimeout(() => ac.abort(), 5);
    return json({ job_id: "j5", kind: "find", status: "running" });
  }) as typeof fetch;
  const client = new CiteScoutClient({
    baseUrl: "http://127.0.0.1:47321", token: TOKEN, fetch: f, pollMs: 10000, crypto: webcrypto as any,
  });
  const e = await client.find(findReq, undefined, ac.signal).catch((x) => x);
  expect(e.name).toBe("AbortError");
  expect(calls.some((c) => c.init.method === "DELETE" && c.url.endsWith("/v1/jobs/j5"))).toBe(true);
});

test("no answer in time → Timeout, not ServerDown", async () => {
  const f = ((_: any, init: RequestInit) =>
    new Promise((_res, rej) => {
      init.signal!.addEventListener("abort", () => rej(new DOMException("x", "AbortError")));
    })) as typeof fetch;
  const c = new CiteScoutClient({
    baseUrl: "http://127.0.0.1:47321", token: TOKEN, fetch: f, timeoutMs: 10, crypto: webcrypto as any,
  });
  const e = await c.health().catch((x) => x);
  expect(e).toBeInstanceOf(Timeout);
  expect(e).not.toBeInstanceOf(ServerDown);
});

test("Uint8Array zip upload with main → application/zip and ?main=", async () => {
  const { client, calls: all } = mk((url) => isHealth(url) ? PASS() :
    json({ project_id: "p", main: "a b.tex", tex_files: [], bib_files: [] }));
  await client.uploadProject(new Uint8Array([1, 2, 3]), "a b.tex");
  const calls = all.filter((c) => !isHealth(c.url));
  expect(new Headers(calls[0]!.init.headers).get("content-type")).toBe("application/zip");
  expect(calls[0]!.url).toBe("http://127.0.0.1:47321/v1/projects?main=a%20b.tex");
});

// --- final review: server identity (I1) ----------------------------------------

test("health sends a fresh 64-hex nonce and checks the proof", async () => {
  const { client, calls } = mk(() => PASS());
  const h = await client.health();
  expect(h.ok).toBe(true);
  await client.health();
  const nonces = calls.map((c) => new URL(c.url).searchParams.get("nonce"));
  expect(nonces[0]).toMatch(/^[0-9a-f]{64}$/);
  expect(nonces[1]).toMatch(/^[0-9a-f]{64}$/);
  expect(nonces[0]).not.toBe(nonces[1]);
});

test("a server that cannot prove the token → ServerIdentity, and the token is never sent", async () => {
  for (const proof of [null, "00".repeat(32), undefined]) {
    const { client, calls } = mk((url) =>
      isHealth(url) ? json({ ...HEALTH, proof }) : json({ project_id: "p" }));
    const e = await client.uploadProject({ files: { "a.tex": "secret paper" }, main: null }).catch((x) => x);
    expect(e).toBeInstanceOf(ServerIdentity);
    expect(e.message).toContain("http://127.0.0.1:47321");
    expect(e.message).toContain("is not your CiteScout server");
    expect(e.message).toContain("citescout serve --port");
    expect(calls.length).toBe(1);
    expect(new Headers(calls[0]!.init.headers).get("authorization")).toBeNull();
    expect(calls[0]!.init.body).toBeUndefined();
  }
});

test("a proof replayed from another port is refused", async () => {
  const { client } = mk((url) => {
    const nonce = new URL(url).searchParams.get("nonce")!;
    return json({ ...HEALTH, proof: proofFor(nonce, 47400) });
  });
  await expect(client.health()).rejects.toBeInstanceOf(ServerIdentity);
});

test("identity is checked before the first authenticated call and reused within 5 s", async () => {
  const { client, calls } = mk((url) => isHealth(url) ? PASS() : new Response(null, { status: 204 }));
  await client.feedback({} as any);
  await client.feedback({} as any);
  expect(calls.map((c) => new URL(c.url).pathname)).toEqual(["/v1/health", "/v1/feedback", "/v1/feedback"]);
});

test("after a connection failure the identity is checked again", async () => {
  let down = false;
  const { client, calls } = mk((url) => {
    if (down && !isHealth(url)) throw new TypeError("fetch failed");
    return isHealth(url) ? PASS() : new Response(null, { status: 204 });
  });
  await client.feedback({} as any);
  down = true;
  await expect(client.feedback({} as any)).rejects.toBeInstanceOf(ServerDown);
  down = false;
  await client.feedback({} as any);
  expect(calls.filter((c) => isHealth(c.url)).length).toBe(2);
});

test("no token: Unauthorized without sending anything authenticated", async () => {
  const calls: Call[] = [];
  const f = (async (input: any, init: RequestInit = {}) => {
    calls.push({ url: String(input), init });
    return realHealth(String(input));
  }) as typeof fetch;
  const c = new CiteScoutClient({ baseUrl: "http://127.0.0.1:47321", token: "", fetch: f, crypto: webcrypto as any });
  await expect(c.feedback({} as any)).rejects.toBeInstanceOf(Unauthorized);
  expect(calls.every((x) => isHealth(x.url))).toBe(true);
});

test("ping checks reachability only: no nonce, no token", async () => {
  const { client, calls } = mk(() => PASS());
  await client.ping();
  expect(new URL(calls[0]!.url).search).toBe("");
  expect(new Headers(calls[0]!.init.headers).get("authorization")).toBeNull();
});

// --- final review: cost safety (I4) ---------------------------------------------

test("429 → Busy", async () => {
  const { client } = mk((url) => isHealth(url) ? PASS() :
    json({ error: { code: "busy", message: "the server is busy: 2 find job(s) running" } }, 429));
  const e = await client.find(findReq).catch((x) => x);
  expect(e).toBeInstanceOf(Busy);
  expect(messageForError(e, "http://127.0.0.1:47321")).toMatch(/busy/i);
});

test("a poll timeout cancels the server job", async () => {
  const calls: Call[] = [];
  const f = ((input: any, init: RequestInit = {}) => {
    const url = String(input);
    calls.push({ url, init });
    if (isHealth(url)) return Promise.resolve(realHealth(url));
    if (url.endsWith("/v1/find")) return Promise.resolve(json({ job_id: "j6" }, 202));
    if (init.method === "DELETE") return Promise.resolve(json({ cancelled: true }));
    return new Promise((_r, rej) =>
      init.signal!.addEventListener("abort", () => rej(new DOMException("x", "AbortError"))));
  }) as typeof fetch;
  const c = new CiteScoutClient({ baseUrl: "http://127.0.0.1:47321", token: TOKEN, fetch: f, timeoutMs: 10, crypto: webcrypto as any });
  const e = await c.find(findReq).catch((x) => x);
  expect(e).toBeInstanceOf(Timeout);
  expect(calls.some((x) => x.init.method === "DELETE" && x.url.endsWith("/v1/jobs/j6"))).toBe(true);
});

test("a failed poll (server error) cancels the server job", async () => {
  const { client, calls } = mk((url, init) => {
    if (isHealth(url)) return PASS();
    if (url.endsWith("/v1/scan")) return json({ job_id: "j7" }, 202);
    if (init.method === "DELETE") return json({ cancelled: true });
    return json({ error: { code: "internal", message: "RuntimeError" } }, 500);
  });
  const e = await client.scan({ project_id: "p" } as any).catch((x) => x);
  expect(e).toBeInstanceOf(ApiError);
  expect(calls.some((x) => x.init.method === "DELETE" && x.url.endsWith("/v1/jobs/j7"))).toBe(true);
});

test("startFind / jobStatus / cancelJob are single requests", async () => {
  const { client, calls } = mk((url, init) => {
    if (isHealth(url)) return PASS();
    if (url.endsWith("/v1/find")) return json({ job_id: "j8" }, 202);
    if (url.endsWith("/v1/scan")) return json({ job_id: "j9" }, 202);
    if (init.method === "DELETE") return json({ cancelled: true });
    return json({ job_id: "j8", kind: "find", status: "running" });
  });
  expect(await client.startFind(findReq)).toBe("j8");
  expect(await client.startScan({ project_id: "p" } as any)).toBe("j9");
  expect((await client.jobStatus("j8")).status).toBe("running");
  expect(await client.cancelJob("j8")).toBe(true);
  expect(calls.map((c) => `${c.init.method} ${new URL(c.url).pathname}`)).toEqual([
    "GET /v1/health", "POST /v1/find", "POST /v1/scan", "GET /v1/jobs/j8", "DELETE /v1/jobs/j8",
  ]);
});

test("messageForError: identity, busy, internal", () => {
  const u = "http://127.0.0.1:47321";
  const id = messageForError(new ServerIdentity(u), u, "paste it in the options");
  expect(id).toContain("is not your CiteScout server");
  expect(id).toContain("citescout serve --show-token");
  expect(id).toContain("paste it in the options");
  expect(messageForError(new Busy("x"), u)).toBe(
    "CiteScout server is busy with earlier requests — wait for them to finish (or cancel them) and try again.",
  );
  expect(messageForError(new JobFailed("internal", "RuntimeError"), u)).toBe(
    "CiteScout server error (RuntimeError) — see the server's terminal or log for details.",
  );
  expect(messageForError(new ApiError("internal", "KeyError", 500), u)).toBe(
    "CiteScout server error (KeyError) — see the server's terminal or log for details.",
  );
});

test("a non-CiteScout answer on the port (404 page, HTML, 403) → ServerIdentity", async () => {
  for (const res of [
    () => new Response("<h1>Not found</h1>", { status: 404 }),
    () => new Response("<html></html>", { status: 200 }),
    () => json({ error: { code: "forbidden_host", message: "x" } }, 403),
  ]) {
    const { client, calls } = mk((url) => isHealth(url) ? res() : json({}));
    await expect(client.feedback({} as any)).rejects.toBeInstanceOf(ServerIdentity);
    expect(calls.length).toBe(1);
  }
});

test("ping: any HTTP answer means reachable; no answer → ServerDown", async () => {
  const { client } = mk(() => new Response("<h1>Not found</h1>", { status: 404 }));
  await expect(client.ping()).resolves.toBeUndefined();
  const f = (async () => { throw new TypeError("fetch failed"); }) as typeof fetch;
  const down = new CiteScoutClient({ baseUrl: "http://127.0.0.1:1", token: TOKEN, fetch: f });
  await expect(down.ping()).rejects.toBeInstanceOf(ServerDown);
});

// --- re-review N1: the identity check is fresh for every operation ---------------

function clocked(handler: (url: string, init: RequestInit) => Response | Promise<Response>) {
  let t = 1_000_000;
  const calls: Call[] = [];
  const f = (async (input: any, init: RequestInit = {}) => {
    const url = String(input);
    calls.push({ url, init });
    const r = await handler(url, init);
    if (isHealth(url) && r.status === 299) return realHealth(url);
    return r;
  }) as typeof fetch;
  const client = new CiteScoutClient({
    baseUrl: "http://127.0.0.1:47321", token: TOKEN, fetch: f, pollMs: 1,
    crypto: webcrypto as any, now: () => t,
  });
  return { client, calls, advance: (ms: number) => { t += ms; } };
}

const paths = (calls: Call[]) => calls.map((c) => new URL(c.url).pathname);

test("an operation more than 5 s after the last check challenges again", async () => {
  const { client, calls, advance } = clocked((url) => isHealth(url) ? PASS() : new Response(null, { status: 204 }));
  await client.feedback({} as any);
  advance(5000);
  await client.feedback({} as any); // exactly 5 s: reused
  advance(1);
  await client.feedback({} as any); // older: challenged again
  expect(paths(calls)).toEqual([
    "/v1/health", "/v1/feedback", "/v1/feedback", "/v1/health", "/v1/feedback",
  ]);
});

test("a server that stops proving identity between operations gets no token and no body", async () => {
  let honest = true;
  const { client, calls, advance } = clocked((url) => {
    if (isHealth(url)) return honest ? PASS() : json({ ...HEALTH, proof: "00".repeat(32) });
    return json({ project_id: "p", main: null, tex_files: [], bib_files: [] });
  });
  await client.uploadProject({ files: { "a.tex": "x" }, main: null });
  honest = false; // the user's server stopped; someone else took the port
  advance(60_000); // e.g. the panel stayed open
  const before = calls.length;
  for (const op of [
    () => client.uploadProject({ files: { "a.tex": "SECRET" }, main: null }),
    () => client.feedback({} as any),
    () => client.startScan({ project_id: "p" } as any),
    () => client.cancelJob("j"),
  ]) {
    await expect(op()).rejects.toBeInstanceOf(ServerIdentity);
  }
  const after = calls.slice(before);
  expect(after.every((c) => isHealth(c.url))).toBe(true);
  for (const c of after) {
    expect(new Headers(c.init.headers).get("authorization")).toBeNull();
    expect(c.init.body).toBeUndefined();
  }
});

test("polls within a job reuse a check up to 5 s old, then challenge again", async () => {
  let polls = 0;
  const { client, calls, advance } = clocked((url) => {
    if (isHealth(url)) return PASS();
    if (url.endsWith("/v1/find")) return json({ job_id: "j" }, 202);
    polls++;
    advance(3000); // each poll comes 3 s after the previous one
    return polls < 4
      ? json({ job_id: "j", kind: "find", status: "running" })
      : json({ job_id: "j", kind: "find", status: "done", result: { slots: [] } });
  });
  await client.find(findReq);
  expect(paths(calls)).toEqual([
    "/v1/health", "/v1/find", "/v1/jobs/j", // check at t0; POST and 1st poll at t0
    "/v1/jobs/j",                            // t0+3 s: reused
    "/v1/health", "/v1/jobs/j",              // t0+6 s: older than 5 s, challenged
    "/v1/jobs/j",                            // 3 s after that check: reused
  ]);
});

// --- re-review N2: only http://127.0.0.1:<port> ------------------------------------

test("validServerUrl accepts only http://127.0.0.1", () => {
  expect(validServerUrl("http://127.0.0.1:47321")).toBe(true);
  expect(validServerUrl("http://127.0.0.1:47321/")).toBe(true);
  expect(validServerUrl("http://localhost:47321")).toBe(false);
  expect(validServerUrl("http://[::1]:47321")).toBe(false);
  expect(validServerUrl("https://127.0.0.1:47321")).toBe(false);
  expect(validServerUrl("http://example.com")).toBe(false);
  expect(validServerUrl("nonsense")).toBe(false);
});

test("the client refuses any other base URL, with a clear message", () => {
  for (const u of ["http://localhost:47321", "http://[::1]:47321", "http://0.0.0.0:47321", "https://127.0.0.1:1"]) {
    let e: unknown;
    try {
      new CiteScoutClient({ baseUrl: u, token: TOKEN, crypto: webcrypto as any });
    } catch (x) { e = x; }
    expect(e).toBeInstanceOf(BadServerUrl);
    expect((e as Error).message).toContain("http://127.0.0.1:<port>");
    expect((e as Error).message).toContain(u);
    expect(messageForError(e, u)).toContain("127.0.0.1");
  }
});
