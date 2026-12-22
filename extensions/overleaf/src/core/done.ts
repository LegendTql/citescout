/** After Insert, the candidate stays in the list as a record, but compact and out of the way:
 * no quote, no buttons, a line saying what happened, moved below the candidates still open.
 * `kind`: "inserted" (the cite is in the sentence), "already" (it was there) or "copied" (it is in the clipboard). */
export function markDone(cand: HTMLElement | null, doc: Document, key: string, kind: "inserted" | "copied" | "already"): void {
  if (!cand || cand.classList.contains("done")) return;
  cand.classList.add("done");
  if (kind === "copied") cand.classList.add("copied");
  cand.querySelectorAll("blockquote, .actions").forEach((el) => el.remove());
  const line = doc.createElement("div");
  line.className = "done-line";
  line.textContent = kind === "inserted"
    ? `✓ Inserted as \\cite{${key}}`
    : kind === "already"
      ? `Already cited as \\cite{${key}}`
      : `\\cite{${key}} copied to the clipboard: paste it into the sentence`;
  cand.append(line);
  const card = cand.closest(".slot");
  const head = card?.querySelector(".slot-head");
  if (card && head) {
    const n = card.querySelectorAll(".cand.done:not(.copied)").length;
    let tag = head.querySelector<HTMLElement>(".cited");
    if (n > 0) {
      if (!tag) {
        tag = doc.createElement("span");
        tag.className = "cited";
        head.querySelector(".chev")?.before(tag);
      }
      tag.textContent = `\u2713 ${n} cited`;
    }
  }
  const parent = cand.parentElement;
  if (!parent) return;
  const open = Array.from(parent.children).filter((c) => c.classList.contains("cand") && c !== cand);
  const last = open[open.length - 1];
  if (last && last.nextSibling !== cand) last.after(cand);
}
