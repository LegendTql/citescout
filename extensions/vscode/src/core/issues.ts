/** Diagnostic code that identifies one scan issue: `<kind>:<index in ScanResult.issues>`. */
export const issueCode = (kind: string, index: number): string => `${kind}:${index}`;

export function parseIssueCode(code: unknown): { kind: string; index: number } | null {
  const v = typeof code === "object" && code !== null ? (code as { value?: unknown }).value : code;
  if (typeof v !== "string") return null;
  const m = /^([a-z_]+):(\d+)$/.exec(v);
  return m ? { kind: m[1]!, index: Number(m[2]) } : null;
}
