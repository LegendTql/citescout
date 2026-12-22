import type { ScanIssue, ScanResult } from "@citescout/shared";

export type Sev = "error" | "warning" | "information" | "hint";

const SEV: Record<string, Sev> = {
  missing_citation: "information",
  cite_not_found: "warning",
  cite_metadata_mismatch: "warning",
  cite_unsupported: "warning",
  cite_unverified: "hint",
  cite_not_a_paper: "hint",
};

export function toDiagnostics(r: ScanResult): {
  file: string; line: number; severity: Sev; message: string; code: string; issue: ScanIssue;
}[] {
  return r.issues.map((issue) => {
    const details = issue.details.join("; ");
    const label = issue.kind.replace(/_/g, " ");
    return {
      file: issue.file,
      line: Math.max(0, issue.line - 1),
      severity: SEV[issue.kind] ?? "information",
      message: details ? `${label}: ${details}` : label,
      code: issue.kind,
      issue,
    };
  });
}
