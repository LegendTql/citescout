import type { ProjectFiles } from "@citescout/shared";

const MAX_FILES = 500;
const MAX_BYTES = 5 * 1024 * 1024;
const KEEP = /\.(tex|bib|bbl)$/i;

export function collectProject(
  files: { path: string; text: string }[],
  activePath: string | null,
): ProjectFiles {
  const norm = (p: string) => p.replace(/\\/g, "/").replace(/^(\.\/)+/, "");
  const out: Record<string, string> = {};
  let n = 0;
  for (const f of files) {
    const path = norm(f.path);
    if (!KEEP.test(path)) continue;
    if (Buffer.byteLength(f.text, "utf8") > MAX_BYTES) continue;
    if (n >= MAX_FILES) break;
    out[path] = f.text;
    n++;
  }
  const active = activePath === null ? null : norm(activePath);
  const result: ProjectFiles = { files: out };
  if (active !== null && active in out && out[active]!.includes("\\documentclass")) {
    result.main = active;
  }
  return result;
}

/** Path of `file` relative to `folder` (both '/'-separated), or null if it is not inside. */
export function relativeIn(folder: string, file: string): string | null {
  const base = folder.replace(/\/+$/, "") + "/";
  return file.startsWith(base) ? file.slice(base.length) : null;
}
