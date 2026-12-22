import type { Candidate, Slot } from "./api";
import { ApiError, Busy, JobFailed, ServerDown, ServerIdentity, Timeout, Unauthorized } from "./client";

export const VSCODE_TOKEN_HINT = "set it with 'CiteScout: Set token'";
export const OVERLEAF_TOKEN_HINT = "paste it in the extension's options page";

/** User-facing wording for client errors; `tokenHint` says where the token is entered. */
export function messageForError(e: unknown, baseUrl: string, tokenHint: string = VSCODE_TOKEN_HINT): string {
  if (e instanceof ServerDown) {
    return `CiteScout server not reachable at ${baseUrl} — run \`citescout serve\`.`;
  }
  if (e instanceof Unauthorized) {
    return `CiteScout rejected the token — run \`citescout serve --show-token\` and ${tokenHint}.`;
  }
  if (e instanceof Timeout) {
    return `CiteScout server at ${baseUrl} did not answer in time — it may be busy; try again.`;
  }
  if (e instanceof ServerIdentity) {
    return `CiteScout: ${e.message}. If it is your server, your saved token is out of date — run \`citescout serve --show-token\` and ${tokenHint}.`;
  }
  if (e instanceof Busy) {
    return "CiteScout server is busy with earlier requests — wait for them to finish (or cancel them) and try again.";
  }
  if ((e instanceof JobFailed || e instanceof ApiError) && e.code === "internal") {
    return `CiteScout server error (${e.message}) — see the server's terminal or log for details.`;
  }
  if (e instanceof JobFailed && e.code === "over_cap") {
    return "Scan stopped: it would exceed the paid-call cap. Lower max claims or raise the cap.";
  }
  return `CiteScout: ${e instanceof Error ? e.message : String(e)}`;
}

const EXISTING_NOTE = "existing key: ";

/** The key of the author's own bibliography entry for a `reuse_existing` slot:
 * the candidate's `existing_bib_key`, else the slot note "existing key: <key>". */
export function existingKey(slot: Slot): string | null {
  if (slot.status !== "reuse_existing") return null;
  for (const c of slot.candidates) if (c.existing_bib_key) return c.existing_bib_key;
  for (const n of slot.notes ?? []) {
    if (n.startsWith(EXISTING_NOTE) && n.length > EXISTING_NOTE.length) return n.slice(EXISTING_NOTE.length).trim();
  }
  return null;
}

const CHECK_NEEDED = "Found candidates but could not confirm them";

/** The slot's notes to show, one line each: without the "existing key:" note (the
 * reuse button shows it) and none for `check_needed` (its status line lists them). */
export function slotNotes(slot: Slot): string[] {
  if (slot.status === "check_needed") return [];
  return (slot.notes ?? []).filter((n) => !n.startsWith(EXISTING_NOTE));
}

/** One sentence per slot outcome (same wording as the CLI); null for `found`. */
export function slotStatusText(slot: Slot): string | null {
  const what = slot.property || slot.thing || "";
  switch (slot.status) {
    case "found":
      return null;
    case "check_needed": {
      const why = (slot.notes ?? []).filter((n) => !n.startsWith(EXISTING_NOTE)).join("; ");
      return why ? `${CHECK_NEEDED} — check: ${why}` : CHECK_NEEDED;
    }
    case "reuse_existing": {
      const k = existingKey(slot);
      return k ? `Already in your bibliography: \\cite{${k}}` : "Already in your bibliography";
    }
    case "author_must_supply":
      return `Only you can supply this: ${what}`;
    case "none_needed":
      return "No citation needed";
    case "needs_non_paper_source":
      return "Usually cited as a page";
    case "needs_full_text":
      return `Could not confirm from abstracts: ${what}`;
    case "none_found":
      return "No verified references found.";
    default:
      return String(slot.status).replace(/_/g, " ");
  }
}

/** Small tags for a candidate: identity check (verified / not verified; none outside
 * slots mode) and whether the abstract confirms the property. */
export function candidateTags(c: Candidate): string[] {
  const tags: string[] = [];
  if (c.identity === "verified") tags.push("identity verified");
  if (c.identity === "unverified") tags.push("identity not verified");
  if (c.property_confirmed === false) tags.push("not confirmed from the abstract");
  if (c.own_work) tags.push("your own work");
  return tags;
}
