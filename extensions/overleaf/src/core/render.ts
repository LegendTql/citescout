import { candidateTags, existingKey, slotNotes, slotStatusText } from "@citescout/shared";
import type { Candidate, FindResult, ScanIssue, ScanResult, Slot } from "@citescout/shared";
import { sentenceAt } from "../../../vscode/src/core/latex";
import { SHOW_LIMIT, slotLimit, visibleCount } from "./limit";
import { keyMissing, kindChip, KEY_NOT_IN_BIB, lineLabel, mapScanNote, NOT_FOUND_HINT, scanSummary } from "./scanview";

const safeUrl = (u: string | null | undefined): string | null =>
  u && /^https?:\/\//i.test(u.trim()) ? u.trim() : null;

function el(doc: Document, tag: string, cls?: string, text?: string): HTMLElement {
  const e = doc.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function sentenceEl(doc: Document, sentence: string, anchor: string): HTMLElement {
  const p = el(doc, "p", "sentence");
  const i = anchor ? sentence.indexOf(anchor) : -1;
  if (i < 0) {
    p.textContent = sentence;
    return p;
  }
  p.append(sentence.slice(0, i), el(doc, "mark", undefined, anchor), sentence.slice(i + anchor.length));
  return p;
}

function candidateEl(doc: Document, slot: Slot, c: Candidate): HTMLElement {
  const box = el(doc, "div", "cand");
  const title = el(doc, "div", "title");
  const url = safeUrl(c.url) ?? safeUrl(c.evidence.url);
  if (url) {
    const a = el(doc, "a", undefined, c.title) as HTMLAnchorElement;
    a.setAttribute("href", url);
    a.setAttribute("rel", "noopener noreferrer");
    a.setAttribute("target", "_blank");
    title.append(a);
  } else title.textContent = c.title;
  const meta = el(doc, "div", "meta");
  const venue = [c.venue, c.year].filter((x) => x !== null && x !== "").join(" ");
  if (venue) meta.append(el(doc, "span", "venue", venue));
  const chip = (text: string, good: boolean) => meta.append(el(doc, "span", `chip ${good ? "good" : "muted"}`, text));
  if (c.ccf_tier) chip(`CCF ${c.ccf_tier}`, true);
  else chip(c.tier, false);
  chip(c.verdict, c.verdict === "strong");
  for (const t of candidateTags(c)) chip(t, false);
  const actions = el(doc, "div", "actions");
  for (const [action, label] of [["insert", "Insert"], ["reject", "Reject"]] as const) {
    const b = el(doc, "button", action === "insert" ? "primary" : "reject", label);
    b.dataset.action = action;
    b.dataset.slot = slot.id;
    b.dataset.key = c.cite_key;
    actions.append(b);
  }
  const quote = el(doc, "blockquote", undefined, c.evidence.quote);
  quote.setAttribute("title", c.evidence.quote);
  box.append(title, meta, quote, actions);
  return box;
}

function slotExtrasEl(doc: Document, slot: Slot, sec: HTMLElement): void {
  const text = slotStatusText(slot);
  if (text !== null) sec.append(el(doc, "p", "none", text));
  for (const n of slotNotes(slot)) sec.append(el(doc, "p", "note", n));
  const key = existingKey(slot);
  if (key) {
    const actions = el(doc, "div", "actions");
    const b = el(doc, "button", "primary", `Insert \\cite{${key}}`);
    b.dataset.action = "reuse";
    b.dataset.slot = slot.id;
    b.dataset.key = key;
    actions.append(b);
    sec.append(actions);
  }
  const pages = slot.page_suggestions ?? [];
  if (pages.length) {
    const ul = el(doc, "ul", "pages");
    pages.forEach((p, i) => {
      const li = el(doc, "li");
      const url = safeUrl(p.url);
      if (url) {
        const a = el(doc, "a", undefined, p.title);
        a.setAttribute("href", url);
        a.setAttribute("rel", "noopener noreferrer");
        a.setAttribute("target", "_blank");
        li.append(a);
      } else li.append(p.title);
      const row = el(doc, "div", "actions");
      const ins = el(doc, "button", "primary", "Insert");
      ins.dataset.action = "page-insert";
      ins.dataset.slot = slot.id;
      ins.dataset.key = String(i);
      const b = el(doc, "button", undefined, "Copy BibTeX");
      b.dataset.action = "copybib";
      b.dataset.slot = slot.id;
      b.dataset.key = String(i);
      row.append(ins, b);
      li.append(row);
      ul.append(li);
    });
    sec.append(ul);
  }
}

/** found / reuse existing = good, check needed / needs ... / author must supply = warn, anything else = muted. */
const chipKind = (status: string): "good" | "warn" | "muted" =>
  status === "found" || status === "reuse_existing" ? "good"
    : status === "check_needed" || status === "author_must_supply" || status.startsWith("needs") ? "warn" : "muted";

const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;

/** The sentence of `text` that contains offset `at` (the sentence splitter of the VS Code extension). */
function sentenceOfSpan(text: string, span: unknown): { start: number; text: string } {
  const at = Array.isArray(span) && typeof span[0] === "number" ? span[0] : -1;
  if (at < 0 || at > text.length) return { start: 0, text };
  const s = sentenceAt(text, at);
  return s.text.trim() ? { start: s.start, text: s.text } : { start: 0, text };
}

/** How many sentences the selected text has (at least 1). */
function countSentences(text: string): number {
  let n = 0;
  let pos = 0;
  while (pos < text.length && n < 500) {
    while (pos < text.length && /\s/.test(text[pos]!)) pos++;
    if (pos >= text.length) break;
    const s = sentenceAt(text, pos);
    n++;
    pos = Math.max(s.end, pos + 1);
  }
  return Math.max(1, n);
}

function chevron(doc: Document): HTMLElement {
  return el(doc, "span", "chev", "\u25be");
}

/** A collapsed line that shows / hides `box` (a header button with aria-expanded). */
function disclosure(doc: Document, cls: string, label: string, box: HTMLElement, open = false): HTMLButtonElement {
  const b = el(doc, "button", cls) as HTMLButtonElement;
  b.type = "button";
  b.append(el(doc, "span", undefined, label), chevron(doc));
  const set = (on: boolean) => { box.hidden = !on; b.setAttribute("aria-expanded", String(on)); };
  b.addEventListener("click", () => set(box.hidden));
  set(open);
  return b;
}

/** One collapsible card per slot (number, the slot's text, status, count; body: the sentence with the anchor
 * highlighted, notes, reuse action, the first `limit` candidates with the rest behind "Show N more", pages). */
function slotCard(doc: Document, sentence: string, s: Slot, position: number, limit: number, open: boolean): HTMLElement {
  const sec = el(doc, "section", `slot bar-${chipKind(s.status)}`);
  const own = sentenceOfSpan(sentence, s.span);
  const anchor = s.anchor_text ?? "";
  const headText = anchor && anchor.length < own.text.length ? anchor : own.text.trim();
  const head = el(doc, "button", "slot-head") as HTMLButtonElement;
  head.type = "button";
  const label = el(doc, "span", "slot-text", headText);
  label.setAttribute("title", headText);
  head.append(el(doc, "span", "num", String(position)), label, el(doc, "span", `chip ${chipKind(s.status)}`, s.status.replace(/_/g, " ")));
  const pages = (s.page_suggestions ?? []).length;
  const count = s.candidates.length ? plural(s.candidates.length, "paper") : pages ? plural(pages, "page") : "";
  if (count) head.append(el(doc, "span", "count", count));
  if (s.refining) head.append(el(doc, "span", "refining", "refining\u2026"));
  head.append(chevron(doc));
  const body = el(doc, "div", "slot-body");
  const set = (on: boolean) => { body.hidden = !on; head.setAttribute("aria-expanded", String(on)); sec.classList.toggle("open", on); };
  head.addEventListener("click", () => set(body.hidden));
  set(open);
  body.append(sentenceEl(doc, own.text, anchor));
  slotExtrasEl(doc, s, body);
  if (s.candidates.length) {
    const n = visibleCount(s.candidates.length, slotLimit(s.need_max, limit));
    s.candidates.slice(0, n).forEach((c) => body.append(candidateEl(doc, s, c)));
    if (n < s.candidates.length) {
      const more = el(doc, "button", "more", `Show ${s.candidates.length - n} more`);
      more.dataset.action = "more";
      const rest = el(doc, "div", "more-rest");
      rest.hidden = true;
      s.candidates.slice(n).forEach((c) => rest.append(candidateEl(doc, s, c)));
      body.append(more, rest);
    }
  } else if (slotStatusText(s) === null) body.append(el(doc, "p", "none", s.status.replace(/_/g, " ")));
  sec.append(head, body);
  return sec;
}

/** The slots of one selection: the selected text once (collapsed, when it has several sentences), one card
 * per slot, and the slots that need no citation gathered in one muted line at the end. */
export function renderSlots(doc: Document, sentence: string, slots: Slot[], limit = SHOW_LIMIT): HTMLElement {
  const root = el(doc, "div", "cs-find");
  if (slots.length === 0) {
    root.append(el(doc, "p", undefined, "No citation needed or found for this text."));
    return root;
  }
  const n = countSentences(sentence);
  if (n > 1) {
    const box = el(doc, "div", "selected-text", sentence);
    box.hidden = true;
    root.append(disclosure(doc, "selected-line", `Selected text (${n} sentences)`, box), box);
  }
  const shown = slots.map((s, i) => ({ s, i })).filter((x) => x.s.status !== "none_needed");
  const firstOpen = slots.length === 1 ? 0 : shown.find((x) => x.s.candidates.length > 0 || (x.s.page_suggestions ?? []).length > 0)?.i ?? -1;
  // cards are numbered among the cards shown (1, 2, 3...), not among all slots
  shown.forEach(({ s, i }, n) => root.append(slotCard(doc, sentence, s, n + 1, limit, i === firstOpen)));
  const none = slots.filter((s) => s.status === "none_needed");
  if (none.length) {
    const list = el(doc, "ul", "noneed-list");
    for (const s of none) {
      const t = sentenceOfSpan(sentence, s.span).text.trim();
      const li = el(doc, "li", undefined, t);
      li.setAttribute("title", t);
      list.append(li);
    }
    list.hidden = true;
    root.append(disclosure(doc, "noneed-line", `${plural(none.length, "sentence")} need${none.length === 1 ? "s" : ""} no citation`, list), list);
  }
  return root;
}

export function renderFind(doc: Document, r: FindResult, limit = SHOW_LIMIT): HTMLElement {
  return renderSlots(doc, r.sentence, r.slots, limit);
}

/** "Show N more" clicked: the hidden candidates join the list (below the open ones, above inserted records)
 * and the button goes away. */
export function revealMore(button: HTMLElement): void {
  const rest = button.nextElementSibling;
  if (rest?.classList.contains("more-rest")) {
    const section = button.parentElement;
    const firstDone = section ? Array.from(section.children).find((c) => c.classList.contains("cand") && c.classList.contains("done")) : undefined;
    const anchor = firstDone ?? button;
    for (const c of Array.from(rest.children)) anchor.before(c);
    rest.remove();
  }
  button.remove();
}

const suggestLabel = (issue: ScanIssue): string => {
  const n = issue.slots.reduce((t, s) => t + s.candidates.length, 0);
  return n > 0 ? `Show suggestions (${n})` : "Show suggestions (pages)";
};

/** Open or close a scan card's suggestions. */
export function toggleSuggestions(button: HTMLElement): void {
  const box = button.closest(".issue")?.querySelector<HTMLElement>(".suggest");
  if (!box) return;
  box.hidden = !box.hidden;
  button.textContent = box.hidden ? (button.dataset.label ?? "Show suggestions") : "Hide suggestions";
  button.setAttribute("aria-expanded", String(!box.hidden));
}

function issueEl(doc: Document, i: ScanIssue, index: number, scanned: string, limit: number): HTMLElement {
  const card = el(doc, "div", "issue");
  card.dataset.block = `issue-${index}`;
  card.dataset.issue = String(index);
  const k = kindChip(i.kind, i.details ?? []);
  const head = el(doc, "div", "issue-head");
  head.append(el(doc, "span", `chip ${k.tone}`, k.text), el(doc, "span", "where", lineLabel(i.file, i.line, scanned)));
  const sent = el(doc, "p", "issue-sentence", i.sentence);
  sent.setAttribute("title", i.sentence);
  card.append(head, sent);
  if (i.kind !== "missing_citation" && i.cite_key) card.append(el(doc, "div", "issue-key mono", i.cite_key));
  const notFound = i.kind === "cite_not_found" && !keyMissing(i.details ?? []);
  if (notFound) card.append(el(doc, "div", "issue-hint", NOT_FOUND_HINT));
  for (const d of i.details ?? []) if (d.trim() !== KEY_NOT_IN_BIB) card.append(el(doc, "div", "issue-detail", d));
  if (i.kind === "missing_citation") {
    const withCands = i.slots.some((s) => s.candidates.length > 0);
    const withPages = i.slots.some((s) => (s.page_suggestions ?? []).length > 0);
    if (withCands || withPages) {
      const b = el(doc, "button", "toggle", suggestLabel(i));
      b.dataset.action = "toggle";
      b.dataset.label = suggestLabel(i);
      b.setAttribute("aria-expanded", "false");
      const box = el(doc, "div", "suggest");
      box.hidden = true;
      box.append(renderSlots(doc, i.sentence, i.slots, limit));
      card.append(b, box);
    } else {
      const b = el(doc, "button", "outline", "Find citations");
      b.dataset.action = "find-issue";
      b.dataset.issue = String(index);
      const box = el(doc, "div", "suggest");
      box.hidden = true;
      card.append(b, box);
    }
  }
  return card;
}

/** The scan result: a summary line, one card per issue (server order), the server's notes as a footer. */
export function renderScan(doc: Document, r: ScanResult, file: string, limit = SHOW_LIMIT): HTMLElement {
  const root = el(doc, "div", "cs-scan");
  root.append(el(doc, "p", "scan-summary", scanSummary(r.issues, file)));
  r.issues.forEach((i, n) => root.append(issueEl(doc, i, n, file, limit)));
  const notes = r.notes ?? [];
  if (notes.length) {
    const foot = el(doc, "div", "scan-notes");
    for (const n of notes) foot.append(el(doc, "p", undefined, mapScanNote(n)));
    root.append(foot);
  }
  return root;
}

/** The scan confirmation, in the panel instead of the browser's dialog. */
export function renderScanConfirm(
  doc: Document, o: { file: string; maxClaims: number; maxAudit: number; usd: number }, onScan: () => void, onCancel: () => void,
): HTMLElement {
  const card = el(doc, "div", "confirm");
  card.append(
    el(doc, "div", "confirm-title", `Scan ${o.file}?`),
    el(doc, "p", undefined, `Checks up to ${o.maxClaims} sentences for missing citations and verifies up to ${o.maxAudit} existing citations.`),
    el(doc, "p", "none", `Estimated cost: about $${o.usd.toFixed(2)}. This is an estimate, not a limit.`),
  );
  const row = el(doc, "div", "confirm-actions");
  const go = el(doc, "button", "primary", "Scan");
  go.addEventListener("click", onScan);
  const no = el(doc, "button", "outline", "Cancel");
  no.addEventListener("click", onCancel);
  row.append(go, no);
  card.append(row);
  return card;
}

/** Several project files share the open file's name: ask which one is open. */
export function renderTexChooser(doc: Document, name: string, paths: string[], onPick: (path: string) => void): HTMLElement {
  const card = el(doc, "div", "confirm");
  card.append(el(doc, "div", "confirm-title", `Several files are named ${name}. Which one is open?`));
  const list = el(doc, "div", "confirm-paths");
  for (const p of paths) {
    const b = el(doc, "button", "outline mono", p);
    b.addEventListener("click", () => onPick(p));
    list.append(b);
  }
  card.append(list);
  return card;
}

export function renderError(doc: Document, message: string): HTMLElement {
  return el(doc, "div", "cs-error", message);
}

/** The panel before any result: what to do, and the scan action (the same button as the header's, made by the caller). */
export function renderEmpty(doc: Document): HTMLElement {
  const box = el(doc, "div", "empty");
  box.append(el(doc, "p", undefined, "Select text in the editor and click the book icon to find citations."));
  return box;
}

/** The "BibTeX" (copy) button next to each candidate's Insert; Reject stays last. */
export function addExtraButtons(doc: Document, root: ParentNode): void {
  root.querySelectorAll<HTMLElement>(".actions").forEach((actions) => {
    const first = actions.querySelector<HTMLButtonElement>("button");
    if (!first) return;
    const b = doc.createElement("button");
    b.textContent = "BibTeX";
    b.dataset.action = "bibtex";
    b.dataset.slot = first.dataset.slot ?? "";
    b.dataset.key = first.dataset.key ?? "";
    actions.insertBefore(b, actions.querySelector("button.reject")); // Reject stays last, pushed to the right
  });
}
