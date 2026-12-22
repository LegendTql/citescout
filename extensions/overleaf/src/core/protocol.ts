import type { PanelStore, Prefs } from "./prefs";
import { PANEL_MAX_BYTES, validShape } from "./persist";
import {
  ApiError, JobFailed, messageForError, OVERLEAF_TOKEN_HINT, type CiteScoutClient, type Feedback,
} from "@citescout/shared";

/** Messages from the content script to the service worker. Each one is short: long
 * work (find, scan) runs as a server job that the content script polls with `job`
 * messages, so no single worker event lasts long. */
export type Req =
  | { type: "health" }
  | { type: "find"; sentence: string; projectId: string | null; file?: string }
  | { type: "scan"; projectId: string; maxClaims: number; maxAudit: number; only?: string }
  | { type: "bibprefs"; projectId: string | null; scope?: string }
  | { type: "setbib"; projectId: string; name: string; scope?: string }
  | { type: "panelload"; projectId: string }
  | { type: "panelsave"; projectId: string; state: unknown }
  | { type: "panelclear"; projectId: string }
  | { type: "job"; jobId: string }
  | { type: "cancel"; jobId: string }
  | { type: "feedback"; fb: Feedback };

/** `final`: the job ended (failed or cancelled on the server); nothing to cancel. */
export type Res = { ok: true; data: unknown } | { ok: false; message: string; final?: true };

export interface Deps {
  client: CiteScoutClient;
  fetchZip: (projectId: string) => Promise<ArrayBuffer>;
  baseUrl: string;
  /** Engine mode from the options page; omitted or "auto" lets the server choose (slots when it has an index). */
  mode?: "auto" | "pipeline" | "agent" | "slots";
  /** The ranking preference fields from the options page (`prefFields`); {} leaves it to the server. */
  preference?: Record<string, unknown>;
  /** The .bib choices (storage.local is not readable from the content script). */
  prefs?: Prefs;
  /** The panel's saved result (chrome.storage.session); absent when that area is unavailable. */
  panels?: PanelStore;
}

const BAD: Res = { ok: false, message: "CiteScout: the extension sent a malformed request; refresh this page." };
/** A non-empty string of bounded length. */
const validProjectId = (v: unknown): v is string => typeof v === "string" && v.length > 0 && v.length <= 100;
/** A .bib file name or project path (`folder/refs.bib`): no backslash, no empty or dot segments. */
export const validBibName = (v: unknown): v is string =>
  typeof v === "string" && v.length > 4 && v.length <= 500 && /\.bib$/i.test(v) && !v.includes("\\") &&
  v.split("/").every((s) => s !== "" && s !== "." && s !== "..");
const validScope = (v: unknown): v is string | undefined => v === undefined || (typeof v === "string" && v.length <= 255 && !v.includes("/"));

const TTL_MS = 10 * 60_000;
const uploaded = new Map<string, { id: string; at: number }>();

async function upload(projectId: string, d: Deps): Promise<string> {
  const info = await d.client.uploadProject(await d.fetchZip(projectId));
  return info.project_id;
}

const fail = (e: unknown, d: Deps): string => messageForError(e, d.baseUrl, OVERLEAF_TOKEN_HINT);

export async function handle(req: Req, d: Deps): Promise<Res> {
  try {
    switch (req.type) {
      case "health":
        return { ok: true, data: await d.client.health() };
      case "find": {
        const start = async (fresh: boolean) => {
          let pid: string | undefined;
          if (req.projectId) {
            const key = `${d.baseUrl}|${req.projectId}`;
            const hit = uploaded.get(key);
            if (!fresh && hit && Date.now() - hit.at < TTL_MS) pid = hit.id;
            else {
              pid = await upload(req.projectId, d);
              uploaded.set(key, { id: pid, at: Date.now() });
            }
          }
          const body = {
            sentence: req.sentence, ...(pid ? { project_id: pid } : {}),
            // The paper the file belongs to decides which bibliography counts as "already there".
            ...(pid && typeof req.file === "string" && req.file ? { file: req.file } : {}),
            ...(d.mode && d.mode !== "auto" ? { mode: d.mode } : {}),
            ...(d.preference ?? {}),
            // the paper's session (history, answered claims, decisions) is keyed by the project
            ...(req.projectId ? { paper: `overleaf:${req.projectId}` } : {}),
          };
          return d.client.startFind(body);
        };
        try {
          return { ok: true, data: { jobId: await start(false) } };
        } catch (e) {
          // The server forgot the project (restart, expiry): drop the cache entry, upload again once.
          if (!(req.projectId && e instanceof ApiError && e.code === "unknown_project")) throw e;
          uploaded.delete(`${d.baseUrl}|${req.projectId}`);
          return { ok: true, data: { jobId: await start(true) } };
        }
      }
      case "scan": {
        const pid = await upload(req.projectId, d);
        uploaded.set(`${d.baseUrl}|${req.projectId}`, { id: pid, at: Date.now() });
        const jobId = await d.client.startScan({
          project_id: pid, max_claims: req.maxClaims, max_audit: req.maxAudit,
          ...(req.only ? { only: req.only } : {}),
          ...(d.mode && d.mode !== "auto" ? { mode: d.mode } : {}),
          ...(d.preference ?? {}),
          paper: `overleaf:${req.projectId}`,
        });
        return { ok: true, data: { jobId } };
      }
      case "bibprefs":
        if (req.projectId !== null && !validProjectId(req.projectId)) return BAD;
        if (!validScope(req.scope)) return BAD;
        return { ok: true, data: await d.prefs!.get(req.projectId, req.scope) };
      case "setbib":
        if (!validProjectId(req.projectId) || !validBibName(req.name) || !validScope(req.scope)) return BAD;
        await d.prefs!.set(req.projectId, req.name, req.scope);
        return { ok: true, data: null };
      case "panelload":
        if (!validProjectId(req.projectId)) return BAD;
        return { ok: true, data: (await d.panels?.get(req.projectId)) ?? null };
      case "panelsave": {
        if (!validProjectId(req.projectId) || !validShape(req.state)) return BAD;
        if (JSON.stringify(req.state).length > PANEL_MAX_BYTES) return BAD;
        await d.panels?.set(req.projectId, req.state);
        return { ok: true, data: null };
      }
      case "panelclear":
        if (!validProjectId(req.projectId)) return BAD;
        await d.panels?.clear(req.projectId);
        return { ok: true, data: null };
      case "job": {
        const st = await d.client.jobStatus(req.jobId);
        if (st.status === "failed") {
          const e = new JobFailed(st.error?.code ?? "failed", st.error?.message ?? "job failed");
          return { ok: false, final: true, message: fail(e, d) };
        }
        if (st.status === "cancelled") return { ok: false, final: true, message: "CiteScout: cancelled." };
        if (st.status === "done") return { ok: true, data: { status: "done", result: st.result } };
        return { ok: true, data: { status: st.status, progress: st.progress ?? null } };
      }
      case "cancel":
        return { ok: true, data: await d.client.cancelJob(req.jobId) };
      case "feedback":
        await d.client.feedback(req.fb);
        return { ok: true, data: null };
    }
  } catch (e) {
    return { ok: false, message: fail(e, d) };
  }
}
