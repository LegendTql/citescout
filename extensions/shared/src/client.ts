import type {
  Feedback, FindRequest, FindResult, Health, JobRef, JobStatus, Progress,
  ProjectFiles, ProjectInfo, ScanRequest, ScanResult, SearchRequest,
  SearchResult, VerifyRequest, VerifyResult,
} from "./api";

export type * from "./api";

export class ServerDown extends Error {
  constructor(message = "CiteScout server is not reachable") {
    super(message);
    this.name = "ServerDown";
  }
}

export class Unauthorized extends Error {
  constructor(message = "CiteScout server rejected the token") {
    super(message);
    this.name = "Unauthorized";
  }
}

export class Timeout extends Error {
  constructor(message = "CiteScout server did not answer in time") {
    super(message);
    this.name = "Timeout";
  }
}

/** The process on the server URL could not prove it knows the token: it is not the
 * user's own CiteScout server (or the client's token is out of date). Nothing
 * authenticated, and no project text, is sent to it. */
export class ServerIdentity extends Error {
  url: string;
  constructor(url: string) {
    super(
      `the process on ${url} is not your CiteScout server — another user may be using this port; ` +
        "run `citescout serve --port <other>` and set the same port in the extension",
    );
    this.name = "ServerIdentity";
    this.url = url;
  }
}

/** Only http://127.0.0.1:<port>. The server listens there only; `localhost` may resolve
 * to ::1, where another local user could listen and relay the identity challenge to
 * the real server (the proof binds the port, not the address). */
export function validServerUrl(u: string): boolean {
  try {
    const x = new URL(u);
    return x.protocol === "http:" && x.hostname === "127.0.0.1";
  } catch {
    return false;
  }
}

export class BadServerUrl extends Error {
  url: string;
  constructor(url: string) {
    super(
      `the CiteScout server URL must be http://127.0.0.1:<port>, not ${url} — \`localhost\` can resolve ` +
        "to ::1, where another user could listen; use http://127.0.0.1 with your server's port",
    );
    this.name = "BadServerUrl";
    this.url = url;
  }
}

/** HTTP 429 `busy`: too many jobs of that kind are already waiting on the server. */
export class Busy extends Error {
  constructor(message = "CiteScout server is busy") {
    super(message);
    this.name = "Busy";
  }
}

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(code: string, message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
  }
}

export class JobFailed extends Error {
  code: string;
  constructor(code: string, message: string) {
    super(message);
    this.name = "JobFailed";
    this.code = code;
  }
}

export interface ClientOptions {
  baseUrl: string;
  token: string;
  fetch?: typeof fetch;
  pollMs?: number;
  /** Ordinary calls and each job poll (default 30000). */
  timeoutMs?: number;
  /** verify and search (default 120000). */
  slowTimeoutMs?: number;
  /** uploadProject (default 300000). */
  uploadTimeoutMs?: number;
  /** Web Crypto for the server identity check (default `globalThis.crypto`). */
  crypto?: Pick<Crypto, "getRandomValues" | "subtle">;
  /** A passed identity check is reused for this long (default 5000 ms). */
  identityTtlMs?: number;
  /** Clock in ms (test hook; default Date.now). */
  now?: () => number;
}

interface RequestOpts {
  body?: BodyInit;
  contentType?: string;
  timeoutMs?: number;
  signal?: AbortSignal;
  /** Send the token (after the server proved its identity). Default true. */
  auth?: boolean;
}

const enc = new TextEncoder();
const hex = (b: ArrayBuffer | Uint8Array) =>
  Array.from(b instanceof Uint8Array ? b : new Uint8Array(b), (x) => x.toString(16).padStart(2, "0")).join("");

function portOf(base: string): string {
  try {
    const u = new URL(base);
    return u.port || (u.protocol === "https:" ? "443" : "80");
  } catch {
    return "";
  }
}

function isBinary(p: unknown): p is ArrayBuffer | ArrayBufferView | Blob {
  return (
    Object.prototype.toString.call(p) === "[object ArrayBuffer]" ||
    ArrayBuffer.isView(p) ||
    (typeof Blob !== "undefined" && Object.prototype.toString.call(p) === "[object Blob]")
  );
}

function abortError(): Error {
  const e = new Error("aborted");
  e.name = "AbortError";
  return e;
}

export class CiteScoutClient {
  private readonly base: string;
  private readonly token: string;
  private readonly fetchFn: typeof fetch;
  private readonly pollMs: number;
  private readonly timeoutMs: number;
  private readonly slowTimeoutMs: number;
  private readonly uploadTimeoutMs: number;
  private readonly crypto: Pick<Crypto, "getRandomValues" | "subtle"> | undefined;
  private readonly identityTtlMs: number;
  private readonly now: () => number;
  /** When the server last proved its identity (null: never, or since a failure). */
  private checkedAt: number | null = null;
  /** The identity check in flight (shared by concurrent requests). */
  private checking: Promise<void> | null = null;

  constructor(opts: ClientOptions) {
    if (!validServerUrl(opts.baseUrl)) throw new BadServerUrl(opts.baseUrl);
    this.base = opts.baseUrl.replace(/\/+$/, "");
    this.token = opts.token;
    this.fetchFn = opts.fetch ?? ((...a) => globalThis.fetch(...a));
    this.pollMs = opts.pollMs ?? 1000;
    this.timeoutMs = opts.timeoutMs ?? 30000;
    this.slowTimeoutMs = opts.slowTimeoutMs ?? 120000;
    this.uploadTimeoutMs = opts.uploadTimeoutMs ?? 300000;
    this.crypto = opts.crypto ?? (globalThis as { crypto?: Crypto }).crypto;
    this.identityTtlMs = opts.identityTtlMs ?? 5000;
    this.now = opts.now ?? Date.now;
  }

  private async request<T>(method: string, path: string, o: RequestOpts = {}): Promise<T> {
    const { body, contentType, timeoutMs = this.timeoutMs, signal, auth = true } = o;
    if (signal?.aborted) throw abortError();
    // The token and any project text go only to a server that proved, within the last
    // few seconds, that it knows the token (a panel or dialog may stay open for hours).
    if (auth) await this.verified();
    const headers: Record<string, string> = {};
    if (auth) headers.Authorization = `Bearer ${this.token}`;
    if (contentType) headers["Content-Type"] = contentType;
    const ctl = new AbortController();
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      ctl.abort();
    }, timeoutMs);
    const onAbort = () => ctl.abort();
    signal?.addEventListener("abort", onAbort, { once: true });
    try {
      let res: Response;
      try {
        res = await this.fetchFn(this.base + path, {
          method, headers, body, signal: ctl.signal,
        });
      } catch {
        if (signal?.aborted) throw abortError();
        if (timedOut) throw new Timeout();
        // Whatever answers next on this port must prove itself again.
        this.checkedAt = null;
        throw new ServerDown();
      }
      return await this.handle<T>(res);
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener("abort", onAbort);
    }
  }

  private verified(): Promise<void> {
    if (this.checkedAt !== null && this.now() - this.checkedAt <= this.identityTtlMs) {
      return Promise.resolve();
    }
    if (!this.checking) {
      const p = this.health()
        .then(() => undefined)
        .finally(() => {
          if (this.checking === p) this.checking = null;
        });
      this.checking = p;
    }
    return this.checking;
  }

  private async handle<T>(res: Response): Promise<T> {
    if (res.status === 401) throw new Unauthorized();
    if (res.status === 204) return undefined as T;
    let data: any = null;
    try {
      data = await res.json();
    } catch {
      /* non-JSON body */
    }
    if (!res.ok) {
      const err = data?.error;
      const message = typeof err?.message === "string" ? err.message : `HTTP ${res.status}`;
      if (res.status === 429) throw new Busy(message);
      throw new ApiError(
        typeof err?.code === "string" ? err.code : "http_error", message, res.status,
      );
    }
    return data as T;
  }

  private post<T>(path: string, payload: unknown, timeoutMs?: number, signal?: AbortSignal): Promise<T> {
    return this.request<T>("POST", path, {
      body: JSON.stringify(payload), contentType: "application/json", timeoutMs, signal,
    });
  }

  /** Is anything answering on the server URL? No token, no identity check: any HTTP
   * answer counts (an impostor is caught by `health()` before the first authenticated
   * call); only `ServerDown` / `Timeout` are thrown. */
  async ping(): Promise<void> {
    try {
      await this.request<unknown>("GET", "/v1/health", { auth: false });
    } catch (e) {
      if (e instanceof ApiError || e instanceof Unauthorized || e instanceof Busy) return;
      throw e;
    }
  }

  /** Health of the user's own server: sends a random nonce (never the token) and checks
   * the HMAC proof; `ServerIdentity` if it does not match. */
  async health(): Promise<Health> {
    const c = this.crypto;
    if (!c?.subtle) throw new Error("Web Crypto is not available: pass `crypto` (Node 18: node:crypto webcrypto)");
    const nonce = hex(c.getRandomValues(new Uint8Array(32)));
    this.checkedAt = null;
    let h: Health;
    try {
      h = await this.request<Health>("GET", `/v1/health?nonce=${nonce}`, { auth: false });
    } catch (e) {
      // Something answers, but not like the user's server (404 page, error status...).
      if (e instanceof ApiError || e instanceof Unauthorized || e instanceof Busy) {
        throw new ServerIdentity(this.base);
      }
      throw e;
    }
    if (!this.token) throw new Unauthorized("no CiteScout token is set");
    const key = await c.subtle.importKey(
      "raw", enc.encode(this.token), { name: "HMAC", hash: "SHA-256" }, false, ["sign"],
    );
    const msg = `citescout-health-v1:${portOf(this.base)}:${nonce}`;
    const want = hex(await c.subtle.sign("HMAC", key, enc.encode(msg)));
    if (typeof h?.proof !== "string" || h.proof !== want) throw new ServerIdentity(this.base);
    this.checkedAt = this.now();
    return h;
  }

  uploadProject(p: ProjectFiles | ArrayBuffer | ArrayBufferView | Blob, main?: string): Promise<ProjectInfo> {
    if (isBinary(p)) {
      const q = main ? `?main=${encodeURIComponent(main)}` : "";
      return this.request<ProjectInfo>("POST", `/v1/projects${q}`, {
        body: p as BodyInit, contentType: "application/zip", timeoutMs: this.uploadTimeoutMs,
      });
    }
    return this.post<ProjectInfo>("/v1/projects", p, this.uploadTimeoutMs);
  }

  /** Submit a find job; its id. */
  async startFind(req: FindRequest, signal?: AbortSignal): Promise<string> {
    return (await this.post<JobRef>("/v1/find", req, undefined, signal)).job_id;
  }

  /** Submit a scan job; its id. */
  async startScan(req: ScanRequest, signal?: AbortSignal): Promise<string> {
    return (await this.post<JobRef>("/v1/scan", req, undefined, signal)).job_id;
  }

  /** One poll of a job. */
  jobStatus(jobId: string, signal?: AbortSignal): Promise<JobStatus> {
    return this.request<JobStatus>("GET", `/v1/jobs/${encodeURIComponent(jobId)}`, { signal });
  }

  /** Cancel a queued or running job; false if unknown or already finished. */
  async cancelJob(jobId: string, timeoutMs: number = this.timeoutMs): Promise<boolean> {
    const r = await this.request<{ cancelled: boolean }>(
      "DELETE", `/v1/jobs/${encodeURIComponent(jobId)}`, { timeoutMs },
    );
    return r?.cancelled === true;
  }

  /** Start a job and poll it to its end. Whenever polling stops without a final state
   * (abort, timeout, lost connection, any error) the server job is cancelled: paid
   * work must not keep running for a client that gave up. */
  private async job<T>(
    start: () => Promise<string>,
    onProgress?: (p: Progress) => void,
    signal?: AbortSignal,
    onPartial?: (r: T) => void,
  ): Promise<T> {
    if (signal?.aborted) throw abortError();
    const jobId = await start();
    let final = false;
    let shownPartial = "";
    try {
      for (;;) {
        const st = await this.jobStatus(jobId, signal);
        if (st.status === "done" || st.status === "failed" || st.status === "cancelled") final = true;
        if (signal?.aborted) throw abortError();
        if (st.progress && onProgress) onProgress(st.progress);
        if (st.status === "done") return st.result as T;
        // an early result (the search agent still refines some slots): shown once
        const partial = st.partial as (T & { request_id?: string }) | null | undefined;
        if (partial && onPartial && partial.request_id !== shownPartial) {
          shownPartial = partial.request_id ?? "shown";
          onPartial(partial);
        }
        if (st.status === "failed") {
          throw new JobFailed(st.error?.code ?? "failed", st.error?.message ?? "job failed");
        }
        if (st.status === "cancelled") throw new JobFailed("cancelled", "job was cancelled");
        await new Promise<void>((resolve) => {
          const t = setTimeout(done, this.pollMs);
          function done() {
            clearTimeout(t);
            signal?.removeEventListener("abort", done);
            resolve();
          }
          signal?.addEventListener("abort", done, { once: true });
        });
        if (signal?.aborted) throw abortError();
      }
    } finally {
      if (!final) {
        try {
          await this.cancelJob(jobId, Math.min(this.timeoutMs, 5000));
        } catch {
          /* best effort */
        }
      }
    }
  }

  /** `onPartial`: an early result to show while the search agent still refines some
   * slots (`Slot.refining`); the promise resolves with the final result. */
  find(
    req: FindRequest,
    onProgress?: (p: Progress) => void,
    signal?: AbortSignal,
    onPartial?: (r: FindResult) => void,
  ): Promise<FindResult> {
    return this.job<FindResult>(() => this.startFind(req, signal), onProgress, signal, onPartial);
  }

  scan(req: ScanRequest, onProgress?: (p: Progress) => void, signal?: AbortSignal): Promise<ScanResult> {
    return this.job<ScanResult>(() => this.startScan(req, signal), onProgress, signal);
  }

  verify(req: VerifyRequest): Promise<VerifyResult> {
    return this.post<VerifyResult>("/v1/verify", req, this.slowTimeoutMs);
  }

  search(req: SearchRequest): Promise<SearchResult> {
    return this.post<SearchResult>("/v1/search", req, this.slowTimeoutMs);
  }

  async feedback(fb: Feedback): Promise<void> {
    await this.post<void>("/v1/feedback", fb);
  }
}

export * from "./messages";
