import { scanLabel } from "./text";

/** Make a scan button say which .tex file it would scan (or why it cannot). Used by the header and the empty state. */
export function applyScanLabel(btn: HTMLButtonElement, file: string | null, path: string | null, max = 22): void {
  const l = scanLabel(file, max, path);
  if (btn.textContent !== l.text) btn.textContent = l.text;
  btn.title = l.title;
  btn.disabled = l.disabled;
}
