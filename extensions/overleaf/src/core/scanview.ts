import type { ScanIssue } from "@citescout/shared";

const KINDS: Record<string, { text: string; tone: "warn" | "muted" }> = {
  missing_citation: { text: "Needs a citation", tone: "warn" },
  cite_metadata_mismatch: { text: "Reference details look wrong", tone: "muted" },
  cite_unsupported: { text: "May not support the sentence", tone: "warn" },
  cite_unverified: { text: "Could not verify", tone: "muted" },
  cite_not_a_paper: { text: "Not a paper", tone: "muted" },
};

/** The server's detail for a citation key that is missing from the .bib (`_cite_issue` in the API adapters). */
export const KEY_NOT_IN_BIB = "key not in .bib";
/** `cite_not_found` covers two findings: the key is not in the .bib, or no database knows the reference. */
export const keyMissing = (details: readonly string[] = []): boolean => details.some((d) => d.includes(KEY_NOT_IN_BIB));
export const NOT_FOUND_HINT = "Not found in DBLP, Crossref or arXiv. Check its title and authors.";

/** Chip text and colour of an issue kind; an unknown kind shows its raw name. */
export function kindChip(kind: string, details: readonly string[] = []): { text: string; tone: "warn" | "muted" } {
  if (kind === "cite_not_found") {
    return keyMissing(details) ? { text: "Key not in your .bib", tone: "warn" } : { text: "Reference not found", tone: "warn" };
  }
  return KINDS[kind] ?? { text: kind, tone: "muted" };
}

/** "Line 22" for the scanned file, "other.tex:22" for another file. */
export function lineLabel(file: string, line: number, scanned: string): string {
  return file === scanned ? `Line ${line}` : `${file}:${line}`;
}

/** "3 sentences may need a citation · 1 problem with an existing citation"; parts with 0 are left out. */
export function scanSummary(issues: Pick<ScanIssue, "kind">[], file: string): string {
  const missing = issues.filter((i) => i.kind === "missing_citation").length;
  const bad = issues.length - missing;
  const parts: string[] = [];
  if (missing) parts.push(`${missing} ${missing === 1 ? "sentence may" : "sentences may"} need a citation`);
  if (bad) parts.push(`${bad} ${bad === 1 ? "problem with an existing citation" : "problems with existing citations"}`);
  return parts.length ? parts.join(" · ") : `No problems found in ${file}.`;
}

/** The server's scan notes in plain words; a note this does not know is shown unchanged. */
export function mapScanNote(note: string): string {
  const n = note.trim();
  let m = /^scanning .+ as part of (.+)$/.exec(n);
  if (m) return `Scanned as part of ${m[1]}, so its bibliography is used.`;
  if (/^excluding the scanned paper from suggestions:/.test(n)) return "Your own paper is never suggested.";
  m = /^.+ is not included by any main file; scanned on its own$/.exec(n);
  if (m) return "This file is not included by any main file, so it was scanned on its own.";
  return note;
}
