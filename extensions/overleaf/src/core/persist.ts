import type { FindResult, ScanResult } from "@citescout/shared";
import { markDone } from "./done";
import type { Where } from "./goto";
import type { Req, Res } from "./protocol";

/** What survives a page reload: the result blocks and which of their candidates were inserted / rejected.
 * Open or closed cards and "Show more" are not kept. Never the token or the server URL (the content script
 * does not have them). Lives in `chrome.storage.session` under `panel.v1.<project>` (see core/prefs.ts). */
export const PANEL_MAX_BYTES = 500 * 1024;
export const PANEL_TTL_MS = 12 * 60 * 60_000;
export const PANEL_DELAY_MS = 300;
export const panelKey = (projectId: string): string => `panel.v1.${projectId}`;

export interface DoneMark { block: string; slot: string; /** The server's candidate key. */ cand: string; /** The key shown in the record. */ key: string; kind: "inserted" | "copied" | "already" }
export interface RejectMark { block: string; slot: string; cand: string }
export interface Marks { done: DoneMark[]; rejected: RejectMark[] }

export type SavedPanel =
  /** `visual`: the find was made while Overleaf's Visual editor was on (only present when true). */
  | { v: 1; at: number; kind: "find"; sentence: string; where: Where; result: FindResult; marks: Marks; visual?: true }
  /** `finds`: the find results of single scan cards, by issue index. */
  | { v: 1; at: number; kind: "scan"; file: string; result: ScanResult; finds: Record<string, FindResult>; marks: Marks };

const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const str = (v: unknown, max = 200_000): v is string => typeof v === "string" && v.length <= max;
const isFind = (v: unknown): v is FindResult => isObj(v) && Array.isArray(v.slots) && v.slots.every(isObj);
const isMarks = (m: unknown): m is Marks =>
  isObj(m) && Array.isArray(m.done) && Array.isArray(m.rejected) &&
  m.done.every((d) => isObj(d) && str(d.block, 50) && str(d.slot, 200) && str(d.cand, 500) && str(d.key, 500) && (d.kind === "inserted" || d.kind === "copied" || d.kind === "already")) &&
  m.rejected.every((d) => isObj(d) && str(d.block, 50) && str(d.slot, 200) && str(d.cand, 500));

/** The saved state when it has the right shape and is at most 12 hours old; otherwise null. */
export function validSaved(raw: unknown, now: number): SavedPanel | null {
  const s = validShape(raw);
  return s && s.at <= now && now - s.at <= PANEL_TTL_MS ? s : null;
}

/** The right shape, whatever the age. */
export function validShape(raw: unknown): SavedPanel | null {
  if (!isObj(raw) || raw.v !== 1 || typeof raw.at !== "number" || !isMarks(raw.marks)) return null;
  if (raw.kind === "find") {
    const w = raw.where;
    if (!str(raw.sentence) || !isFind(raw.result) || !isObj(w)) return null;
    if (raw.visual !== undefined && raw.visual !== true) return null;
    if (!(w.filePath === null || str(w.filePath, 1000)) || !(w.scrollTop === null || typeof w.scrollTop === "number")) return null;
    return raw as unknown as SavedPanel;
  }
  if (raw.kind === "scan") {
    const r = raw.result;
    if (!str(raw.file, 1000) || !isObj(r) || !Array.isArray(r.issues) || !r.issues.every((i) => isObj(i) && Array.isArray(i.slots))) return null;
    if (!isObj(raw.finds) || !Object.values(raw.finds).every(isFind)) return null;
    return raw as unknown as SavedPanel;
  }
  return null;
}

/** Re-apply the markers inside `root` (the panel body): rejected candidates go, done ones become records. */
export function applyMarks(doc: Document, root: ParentNode, marks: Marks): void {
  const row = (block: string, slot: string, cand: string): HTMLElement | null => {
    const scope = Array.from(root.querySelectorAll<HTMLElement>("[data-block]")).find((b) => b.dataset.block === block)
      ?? (root instanceof HTMLElement && root.dataset.block === block ? root : null);
    if (!scope) return null;
    const btn = Array.from(scope.querySelectorAll<HTMLElement>('button[data-action="insert"]'))
      .find((b) => b.dataset.slot === slot && b.dataset.key === cand);
    return btn?.closest<HTMLElement>(".cand") ?? null;
  };
  for (const r of marks.rejected) row(r.block, r.slot, r.cand)?.remove();
  for (const d of marks.done) markDone(row(d.block, d.slot, d.cand), doc, d.key, d.kind);
}

export interface Persister {
  /** A change happened: save `get()` (read when the timer fires) at most once per 300 ms. */
  schedule(get: () => SavedPanel | null): void;
  /** Delete the saved state (and drop a pending save). */
  clear(): void;
}

/** Debounced saving through the service worker. A state over 500 KB is not saved (the older one is deleted:
 * restoring it would show something that is no longer there). A failed message is ignored. */
export function createPersister(
  send: (req: Req) => Promise<Res>, projectId: string, now: () => number = Date.now,
  delay = PANEL_DELAY_MS,
): Persister {
  let timer: ReturnType<typeof setTimeout> | undefined;
  let getter: (() => SavedPanel | null) | null = null;
  const quiet = (req: Req) => { void send(req).catch(() => undefined); };
  const fire = () => {
    timer = undefined;
    const state = getter?.() ?? null;
    getter = null;
    if (!state) return;
    state.at = now();
    let size = Infinity;
    try { size = JSON.stringify(state).length; } catch { /* not serialisable: not saved */ }
    if (size > PANEL_MAX_BYTES) quiet({ type: "panelclear", projectId });
    else quiet({ type: "panelsave", projectId, state });
  };
  return {
    schedule(get) {
      getter = get;
      if (timer === undefined) timer = setTimeout(fire, delay);
    },
    clear() {
      if (timer !== undefined) clearTimeout(timer);
      timer = undefined;
      getter = null;
      quiet({ type: "panelclear", projectId });
    },
  };
}
