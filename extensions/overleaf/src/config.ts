export const DEFAULT_SERVER = "http://127.0.0.1:47321";

/** `auto`: requests omit the mode and the server resolves it (slots when it has an index). */
export type Mode = "auto" | "slots" | "pipeline" | "agent";
export const MODES: readonly Mode[] = ["auto", "slots", "pipeline", "agent"];
export const DEFAULT_MODE: Mode = "auto";

/** A stored mode; anything invalid is the default. */
export const normalizeMode = (v: unknown): Mode =>
  MODES.includes(v as Mode) ? (v as Mode) : DEFAULT_MODE;

/** Ranking preference: `server` leaves it to the server's config. */
export type PrefPreset = "server" | "off" | "default" | "recent_top" | "classic" | "custom";
export const PREF_PRESETS: readonly PrefPreset[] = ["server", "off", "default", "recent_top", "classic", "custom"];
export type Criterion = "co_cited" | "ccf_a" | "cited" | "recent" | "classic";
export const CRITERIA: readonly Criterion[] = ["co_cited", "ccf_a", "cited", "recent", "classic"];
export const CRITERION_LABELS: Record<Criterion, string> = {
  co_cited: "Cited together with the best matches or your .bib",
  ccf_a: "CCF-A venue",
  cited: "Many citations a year",
  recent: "Last three years",
  classic: "Classic (older than ten years, well cited)",
};
/** The custom order a new user starts from (the server's default for related work). */
export const DEFAULT_ORDER: readonly Criterion[] = ["co_cited", "ccf_a", "recent", "cited"];

export const normalizePreset = (v: unknown): PrefPreset =>
  PREF_PRESETS.includes(v as PrefPreset) ? (v as PrefPreset) : "server";
export const normalizeOrder = (v: unknown): Criterion[] =>
  Array.isArray(v) ? [...new Set(v.filter((x): x is Criterion => CRITERIA.includes(x as Criterion)))] : [...DEFAULT_ORDER];

/** The request fields for a preference choice (nothing for `server`). */
export function prefFields(preset: PrefPreset, order: readonly Criterion[]):
  { preferences?: boolean; preference_preset?: Exclude<PrefPreset, "server" | "off">; preference_order?: Criterion[] } {
  if (preset === "server") return {};
  if (preset === "off" || (preset === "custom" && order.length === 0)) return { preferences: false };
  if (preset === "custom") return { preferences: true, preference_preset: "custom", preference_order: [...order] };
  return { preferences: true, preference_preset: preset };
}

export interface Config { serverUrl: string; token: string; mode: Mode; prefPreset: PrefPreset; prefOrder: Criterion[] }

/** Server URL and token live in chrome.storage.local only (never sync). */
export async function loadConfig(): Promise<Config> {
  const o = await chrome.storage.local.get(["serverUrl", "token", "mode", "prefPreset", "prefOrder"]);
  return {
    serverUrl: typeof o.serverUrl === "string" && o.serverUrl ? o.serverUrl : DEFAULT_SERVER,
    token: typeof o.token === "string" ? o.token : "",
    mode: normalizeMode(o.mode),
    prefPreset: normalizePreset(o.prefPreset),
    prefOrder: normalizeOrder(o.prefOrder),
  };
}

/** Only http://127.0.0.1:<port> (shared rule): the manifest grants no other host, the
 * server sends no CORS headers, and `localhost` could reach another user's ::1 listener. */
export { validServerUrl } from "@citescout/shared";
