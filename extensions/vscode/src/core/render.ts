import { candidateTags, existingKey, slotNotes, slotStatusText } from "@citescout/shared";
import type { Candidate, FindResult, Slot } from "@citescout/shared";

const esc = (s: unknown): string =>
  String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

const safeUrl = (u: string | null | undefined): string | null =>
  u && /^https?:\/\//i.test(u.trim()) ? u.trim() : null;

function highlight(sentence: string, anchor: string): string {
  const i = anchor ? sentence.indexOf(anchor) : -1;
  if (i < 0) return esc(sentence);
  return esc(sentence.slice(0, i)) + "<mark>" + esc(anchor) + "</mark>" +
    esc(sentence.slice(i + anchor.length));
}

/** Buttons already used in this find ("slot|key"), kept disabled when the result is drawn again. */
let doneNow: ReadonlySet<string> = new Set();

function renderCandidate(slot: Slot, c: Candidate): string {
  const url = safeUrl(c.url) ?? safeUrl(c.evidence.url);
  const venue = [c.venue, c.year].filter((x) => x !== null && x !== "").join(" ");
  const tier = c.ccf_tier ? `CCF ${c.ccf_tier}` : c.tier;
  const title = url
    ? `<a href="${esc(url)}" rel="noopener noreferrer">${esc(c.title)}</a>`
    : esc(c.title);
  const used = doneNow.has(`${slot.id}|${c.cite_key}`) ? " disabled" : "";
  const attrs = `data-slot="${esc(slot.id)}" data-key="${esc(c.cite_key)}"${used}`;
  return `<div class="cand">
<div class="title">${title}</div>
<div class="meta">${esc(venue)} <span class="badge tier">${esc(tier)}</span> <span class="badge ${esc(c.verdict)}">${esc(c.verdict)}</span>${candidateTags(c).map((t) => ` <span class="badge tag">${esc(t)}</span>`).join("")}</div>
<blockquote>${esc(c.evidence.quote)}</blockquote>
<div class="actions"><button data-action="insert" ${attrs}>Insert</button> <button data-action="reject" ${attrs}>Reject</button></div>
</div>`;
}

function renderSlotExtras(slot: Slot): string {
  const parts: string[] = [];
  const text = slotStatusText(slot);
  if (text !== null) parts.push(`<p class="none">${esc(text)}</p>`);
  for (const n of slotNotes(slot)) parts.push(`<p class="note">${esc(n)}</p>`);
  const key = existingKey(slot);
  if (key) {
    parts.push(`<div class="actions"><button data-action="reuse" data-slot="${esc(slot.id)}" data-key="${esc(key)}">Insert \\cite{${esc(key)}}</button></div>`);
  }
  const pages = slot.page_suggestions ?? [];
  if (pages.length) {
    parts.push("<ul class=\"pages\">" + pages.map((p, i) => {
      const url = safeUrl(p.url);
      const title = url
        ? `<a href="${esc(url)}" rel="noopener noreferrer">${esc(p.title)}</a>`
        : esc(p.title);
      return `<li>${title} <button data-action="copybib" data-slot="${esc(slot.id)}" data-key="${i}">Copy BibTeX</button></li>`;
    }).join("") + "</ul>");
  }
  return parts.join("\n");
}

/** Shown before "Show N more": what the slot's form asks for (`need_max`), at least 3 and
 * at most 10, the same rule as the Overleaf panel. */
function shownCount(s: Slot): number {
  return typeof s.need_max === "number" ? Math.min(10, Math.max(3, s.need_max)) : 5;
}

function renderCandidates(s: Slot): string {
  const n = shownCount(s);
  const head = s.candidates.slice(0, n).map((c) => renderCandidate(s, c)).join("\n");
  const rest = s.candidates.slice(n);
  if (!rest.length) return head;
  return `${head}\n<details><summary>Show ${rest.length} more</summary>\n${rest.map((c) => renderCandidate(s, c)).join("\n")}\n</details>`;
}

/** `done`: "slot|key" of the candidates already inserted or rejected in this find (their
 * buttons stay disabled when an early result is replaced by the final one). */
export function renderFindHtml(r: FindResult, nonce: string, done: ReadonlySet<string> = new Set()): string {
  const n = esc(nonce);
  doneNow = done;
  const refining = r.slots.filter((s) => s.refining).length;
  const banner = refining
    ? `<p class="refining-banner">Refining ${refining} spot${refining === 1 ? "" : "s"}: a deeper search is still running; this list updates when it is done.</p>\n`
    : "";
  const body = r.slots.length === 0
    ? "<p>No citation needed or found for this text.</p>"
    : banner + r.slots.map((s) => `<section class="slot">
<p class="sentence">${highlight(r.sentence, s.anchor_text)}${s.refining ? ' <span class="refining">refining\u2026</span>' : ""}</p>
${renderSlotExtras(s)}
${s.candidates.length ? renderCandidates(s)
      : slotStatusText(s) === null ? `<p class="none">${esc(s.status.replace(/_/g, " "))}</p>` : ""}
</section>`).join("\n");
  return `<!DOCTYPE html>
<html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'nonce-${n}'; script-src 'nonce-${n}';">
<style nonce="${n}">mark{background:#ffd54f55}.badge{border:1px solid;border-radius:3px;padding:0 4px;font-size:.85em}.cand{margin:.8em 0}blockquote{margin:.3em 1em;opacity:.85}.note{font-size:.9em;opacity:.8;margin:.2em 0}.refining{font-size:.8em;border-radius:8px;padding:0 6px;background:#ffb30033}.refining-banner{padding:.4em .6em;border-radius:6px;background:#ffb3001f}</style>
</head><body>
${body}
<script nonce="${n}">
const vscode = acquireVsCodeApi();
document.addEventListener("click", (e) => {
  const b = e.target.closest("button[data-action]");
  if (b && !b.disabled) {
    b.disabled = true;
    vscode.postMessage({ action: b.dataset.action, slot: b.dataset.slot, key: b.dataset.key });
  }
});
window.addEventListener("message", (e) => {
  const m = e.data;
  if (!m || m.type !== "enable") return;
  for (const b of document.querySelectorAll("button[data-action]")) {
    if (b.dataset.slot === m.slot && b.dataset.key === m.key) b.disabled = false;
  }
});
</script>
</body></html>`;
}
