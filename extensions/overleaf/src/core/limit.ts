/** Candidates shown per slot before "Show N more". The server may return up to 10. */
export const SHOW_LIMIT = 5;

/** How many of `total` candidates are shown at first. */
export function visibleCount(total: number, limit = SHOW_LIMIT): number {
  return Math.max(0, Math.min(total, limit));
}

/** Shown before "Show N more" for a slot: what its form asks for (`need_max`), at least 3
 * and at most 10; `fallback` when the server sent no `need_max`. */
export function slotLimit(needMax: number | undefined, fallback = SHOW_LIMIT): number {
  return typeof needMax === "number" ? Math.min(10, Math.max(3, needMax)) : fallback;
}
