import type { Health } from "@citescout/shared";

/** The estimated cost of a scan in USD: the per-claim and per-audit prices leave out claim detection, and
 * real token use varies, so this is an estimate, not an upper bound. */
export function scanCost(h: Health, maxClaims: number, maxAudit: number): number {
  return maxClaims * h.per_claim_usd + maxAudit * h.per_audit_usd;
}

/** The server's "matches several .tex files; the project's .tex files: a/x.tex, b/x.tex, ..." error: the
 * listed paths whose base name is `name`; null when the message is some other error. */
export function parseSeveralTex(message: string, name: string): string[] | null {
  if (!/matches several \.tex files/.test(message)) return null;
  const i = message.indexOf("the project's .tex files:");
  if (i < 0) return [];
  const list = message.slice(i + "the project's .tex files:".length);
  return list.split(",").map((p) => p.trim().replace(/\.$/, "")).filter((p) => /\.tex$/i.test(p) && p.split("/").pop() === name);
}

/** The server's "too many claims (16 > 12)" error, as advice for someone without a command line. */
export function friendlyFindError(message: string): string {
  const m = /too many claims \((\d+) > (\d+)\)/.exec(message);
  return m
    ? `That selection has about ${m[1]} sentences. Find handles up to ${m[2]} at a time: select a shorter passage, or use Scan for the whole file.`
    : message;
}

/** Length of a sentence-ending . ? ! (with closing quotes/brackets) at the end of a selection; 0 if none. */
export function trailingStopLength(text: string): number {
  const m = /[.?!][)\]}"'”’]*$/.exec(text.replace(/\s+$/, ""));
  return m ? m[0].length : 0;
}

/** How many characters to move the caret back from the end of the raw selection
 * (`rangeText`: trailing spaces and line breaks included) so the cite goes right after
 * the last word: over the trailing whitespace, then before a sentence-ending stop. */
export function caretBackLength(raw: string): number {
  return raw.length - raw.replace(/\s+$/, "").length + trailingStopLength(raw);
}

/** The scan button names the file it will scan: "Scan abstract.tex". A long name is cut in the middle
 * (the full name stays in the tooltip); with no .tex file open the button is disabled and says why. */
export function scanLabel(file: string | null, max = 22, path?: string | null): { text: string; title: string; disabled: boolean } {
  if (!file || !file.toLowerCase().endsWith(".tex")) {
    return { text: "Scan: open a .tex file", title: "Open a .tex file in the editor to scan it.", disabled: true };
  }
  const head = Math.ceil((max - 1) / 2);
  const shown = file.length > max ? `${file.slice(0, head)}\u2026${file.slice(file.length - (max - 1 - head))}` : file;
  return { text: `Scan ${shown}`, title: `Check ${path || file} for missing and unsupported citations.`, disabled: false };
}

/** The message when the sentence cannot be found in the editor; from a scan card it says where to scroll. */
export function notFoundMessage(cite: string, copied: boolean, line?: number): string {
  const why = "Could not find the sentence in the editor (scrolled away or edited).";
  const hint = line !== undefined ? ` Scroll to line ${line} and try again.` : "";
  return copied ? `${why} ${cite} copied.${hint}` : `${why} Could not copy either; type ${cite} by hand.${hint}`;
}
