import type { FindRequest } from "@citescout/shared";

export type Mode = "auto" | "slots" | "pipeline" | "agent";
/** `auto`: the request omits the mode and the server resolves it (slots when it has an index). */
export const DEFAULT_MODE: Mode = "auto";

/** The engine mode from the `citescout.mode` setting; anything invalid is the default. */
export function resolveMode(value: unknown): Mode {
  return value === "auto" || value === "pipeline" || value === "agent" || value === "slots" ? value : DEFAULT_MODE;
}

/** The `mode` request field: omitted for `auto`. */
export const modeField = (m: Mode): { mode?: Exclude<Mode, "auto"> } =>
  m === "auto" ? {} : { mode: m };

export type Criterion = "co_cited" | "ccf_a" | "cited" | "recent" | "classic";
const CRITERIA: readonly string[] = ["co_cited", "ccf_a", "cited", "recent", "classic"];
const PRESETS: readonly string[] = ["server", "off", "default", "recent_top", "classic", "custom"];

/** The ranking-preference request fields from the `citescout.preferencePreset` and
 * `citescout.preferenceOrder` settings; `server` (or anything invalid) sends nothing. */
export function preferencesField(
  preset: unknown,
  order: unknown,
): {
  preferences?: boolean;
  preference_preset?: "default" | "recent_top" | "classic" | "custom";
  preference_order?: FindRequest["preference_order"];
} {
  const p = typeof preset === "string" && PRESETS.includes(preset) ? preset : "server";
  const o = Array.isArray(order)
    ? [...new Set(order.filter((x): x is Criterion => typeof x === "string" && CRITERIA.includes(x)))]
    : [];
  if (p === "server") return {};
  if (p === "off" || (p === "custom" && o.length === 0)) return { preferences: false };
  if (p === "custom") {
    // the server accepts at most five criteria (there are five)
    return { preferences: true, preference_preset: "custom", preference_order: o.slice(0, 5) as FindRequest["preference_order"] };
  }
  return { preferences: true, preference_preset: p as "default" | "recent_top" | "classic" };
}
