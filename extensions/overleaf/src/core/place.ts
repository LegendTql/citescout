// The placement rules are the VS Code extension's pure functions over text and offsets; they are
// imported from there (esbuild bundles them, tsc checks them) instead of being written a second time.
import { citeAt } from "./cite";
import { insertionPoint, locate } from "../../../vscode/src/core/locate";
import { mapSpan } from "../../../vscode/src/core/ranges";
import type { Change, Span } from "../../../vscode/src/core/ranges";
import { insertAtCursor } from "./editor";

/**
 * A cite is inserted only at a position found by locating the sentence in the editor's rendered
 * lines. Nothing here uses the caret or a DOM Range saved earlier: CodeMirror replaces its `.cm-line`
 * nodes when the open file changes, so such a Range is stale after the .bib round trip.
 */

/** The sentence as it should read in the editor now, and the edits applied to it since it was sent. */
export class SentenceTrack {
  /** The text that was sent to the server (slot offsets refer to it). */
  readonly sent: string;
  now: string;
  readonly edits: Change[] = [];
  /** True when `sent` is the scanner's cleaned text (scan cards), not source text the user selected. */
  readonly cleaned: boolean;
  /** Cleaned mode: where the sentence was found in the rendered text, kept while its ends still read the same. */
  range: { start: number; end: number; head: string; tail: string } | null = null;
  constructor(sent: string, cleaned = false) {
    this.sent = sent;
    this.now = sent;
    this.cleaned = cleaned;
  }

  /** A slot's span (offsets in the sent text) as offsets in `now`; the whole sentence when missing or lost. */
  span(raw: unknown): Span {
    const own = validSpan(raw, this.sent.length);
    // growAtEnd: a cite inserted right at the span's end is part of the span, so a later key merges into it.
    let mapped: Span | null = own;
    for (const c of this.edits) mapped = mapped ? mapSpan(mapped, c, true) : null;
    return mapped && mapped.end > mapped.start ? { start: mapped.start, end: Math.min(mapped.end, this.now.length) }
      : { start: 0, end: this.now.length };
  }

  /** Record an applied edit (offsets in `now`). */
  apply(edit: { start: number; end: number; newText: string }): void {
    this.edits.push({ rangeOffset: edit.start, rangeLength: edit.end - edit.start, text: edit.newText });
    this.now = this.now.slice(0, edit.start) + edit.newText + this.now.slice(edit.end);
  }
}

function validSpan(span: unknown, len: number): Span | null {
  if (!Array.isArray(span) || span.length < 2) return null;
  const [a, b] = span as unknown[];
  if (typeof a !== "number" || typeof b !== "number" || !(a >= 0 && b > a)) return null;
  return { start: a, end: Math.min(b, len) };
}

// ---- finding the sentence in the rendered lines ----

export interface Found {
  kind: "one";
  content: Element;
  lines: Element[];
  /** Rendered lines joined with "\n". */
  text: string;
  /** Where the sentence starts / ends in `text`. */
  start: number;
  end: number;
  /** An offset in the sentence -> an offset in `text`. */
  at: (offset: number) => number;
}
export type FindOutcome = Found | { kind: "none" } | { kind: "many" };

function indexes(hay: string, needle: string): number[] {
  const out: number[] = [];
  if (needle === "") return out;
  for (let i = hay.indexOf(needle); i >= 0; i = hay.indexOf(needle, i + 1)) out.push(i);
  return out;
}

/** Every whitespace run becomes one space; `map[i]` is the original offset of squashed char i (and map[len] = length). */
function squash(s: string): { out: string; map: number[] } {
  let out = "";
  const map: number[] = [];
  let ws = false;
  for (let i = 0; i < s.length; i++) {
    if (/\s/.test(s[i]!)) {
      if (!ws) { out += " "; map.push(i); }
      ws = true;
    } else {
      out += s[i];
      map.push(i);
      ws = false;
    }
  }
  map.push(s.length);
  return { out, map };
}

export function findSentence(doc: Document, sentence: string): FindOutcome {
  const content = doc.querySelector(".cm-content");
  if (!content || sentence.trim() === "") return { kind: "none" };
  const lines = Array.from(content.querySelectorAll(".cm-line"));
  const text = lines.map((l) => l.textContent ?? "").join("\n");
  const exact = indexes(text, sentence);
  if (exact.length > 1) return { kind: "many" };
  if (exact.length === 1) {
    const s = exact[0]!;
    return { kind: "one", content, lines, text, start: s, end: s + sentence.length, at: (o) => s + o };
  }
  const h = squash(text);
  const n = squash(sentence);
  const loose = indexes(h.out, n.out);
  if (loose.length === 0) return { kind: "none" };
  if (loose.length > 1) return { kind: "many" };
  const s = loose[0]!;
  const at = (o: number) => h.map[Math.min(s + squash(sentence.slice(0, o)).out.length, h.map.length - 1)]!;
  return { kind: "one", content, lines, text, start: at(0), end: at(sentence.length), at };
}

// ---- offsets in the joined text -> DOM positions ----

export interface DomPoint { node: Node; offset: number; line: number }

function textNodes(root: Node): Text[] {
  const out: Text[] = [];
  const walk = (n: Node) => {
    if (n.nodeType === 3) out.push(n as Text);
    else n.childNodes.forEach(walk);
  };
  walk(root);
  return out;
}

/** The DOM position of `offset` in the lines joined with "\n". */
export function pointAt(lines: Element[], offset: number): DomPoint | null {
  if (offset < 0) return null;
  let rest = offset;
  for (let i = 0; i < lines.length; i++) {
    const nodes = textNodes(lines[i]!);
    const len = nodes.reduce((n, t) => n + t.length, 0);
    if (rest <= len) {
      for (const t of nodes) {
        if (rest <= t.length) return { node: t, offset: rest, line: i };
        rest -= t.length;
      }
      return { node: lines[i]!, offset: 0, line: i }; // an empty line
    }
    rest -= len + 1; // the line break
  }
  return null;
}

// ---- insert ----

export type PlaceResult =
  | "inserted" // the editor shows the new text; `track` was updated
  | "already" // that key is already cited at that spot
  | "not-found" // the sentence is not (exactly once) in the rendered lines: nothing was changed
  | "refused" // the editor refused the edit (or the selection could not be verified): nothing was changed
  | "unverified"; // execCommand said yes but the rendered text does not show the edit

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Put `\cite{key}` where it belongs in `track.now`, wherever that sentence is in the rendered lines. */
export async function placeCite(
  doc: Document, track: SentenceTrack, span: unknown, key: string, opts: { waitMs?: number } = {},
): Promise<PlaceResult> {
  if (track.cleaned) return placeCleaned(doc, track, key, opts);
  const found = findSentence(doc, track.now);
  if (found.kind !== "one") return "not-found";
  const at = insertionPoint(track.now, track.span(span));
  const edit = citeAt(track.now, at, key);
  if (edit.kind === "already") return "already";
  const from = pointAt(found.lines, found.at(edit.start));
  const to = edit.end === edit.start ? from : pointAt(found.lines, found.at(edit.end));
  if (!from || !to || !(found.content instanceof HTMLElement)) return "refused";
  found.content.focus();
  const sel = doc.getSelection();
  if (!sel) return "refused";
  const r = doc.createRange();
  r.setStart(from.node, from.offset);
  r.setEnd(to.node, to.offset);
  sel.removeAllRanges();
  sel.addRange(r);
  if (!selectionIsAt(doc, found, from.line, to.line)) return "refused";
  if (!insertAtCursor(doc, edit.newText)) return "refused";
  const next = new SentenceTrack(track.now);
  next.apply(edit);
  const deadline = Date.now() + (opts.waitMs ?? 400);
  for (;;) {
    if (findSentence(doc, next.now).kind === "one") break;
    if (Date.now() >= deadline) return "unverified";
    await sleep(20);
  }
  track.apply(edit);
  return "inserted";
}

/** The DOM selection is a Range inside `.cm-content`, with both ends on the matched lines. */
function selectionIsAt(doc: Document, found: Found, lineFrom: number, lineTo: number): boolean {
  const sel = doc.getSelection();
  if (!sel || sel.rangeCount === 0) return false;
  const range = sel.getRangeAt(0);
  const within = (n: Node) => {
    for (let i = lineFrom; i <= lineTo; i++) if (found.lines[i]!.contains(n)) return true;
    return false;
  };
  return found.content.contains(range.startContainer) && found.content.contains(range.endContainer) &&
    within(range.startContainer) && within(range.endContainer);
}

// ---- scan cards: the sentence is the scanner's cleaned text ----

const EDGE = 24;

/** The tracked range, if the rendered text at its ends still reads the same. */
function stillFits(text: string, r: NonNullable<SentenceTrack["range"]>): boolean {
  return r.end <= text.length && r.start < r.end && text.startsWith(r.head, r.start) && text.slice(0, r.end).endsWith(r.tail);
}

const edges = (text: string, start: number, end: number) =>
  ({ start, end, head: text.slice(start, start + EDGE), tail: text.slice(Math.max(start, end - EDGE), end) });

/** Where the cleaned sentence is in `text`: exactly one exact token match (no fuzzy alignment, no guess). */
function locateCleaned(text: string, sentence: string): { start: number; end: number } | null {
  const hit = locate(text, sentence, {}, { fuzzy: false });
  if (!hit) return null;
  if (locate(text.slice(hit.end), sentence, {}, { fuzzy: false })) return null;
  if (locate(text.slice(0, hit.start), sentence, {}, { fuzzy: false })) return null;
  if (!isWholeSentence(text, hit.start, hit.end, sentence)) return null;
  return { start: hit.start, end: hit.end };
}

const STOP_END = /[.?!\u3002\uff01\uff1f][)\]}"'\u201d\u2019]*$/;

/** The token match must be a whole sentence, not the start or the end of a longer one: it ends with the
 * sentence's final punctuation (when the cleaned text has one) and starts after a sentence end, a blank
 * line, a command line (`\section{..}`) or the start of the text. A cite is never put in a guessed place. */
function isWholeSentence(text: string, start: number, end: number, sentence: string): boolean {
  if (STOP_END.test(sentence.trimEnd()) && !STOP_END.test(text.slice(start, end))) return false;
  const before = text.slice(0, start);
  if (/(^|\n)[ \t]*\r?\n[ \t]*$/.test(before)) return true;
  const t = before.trimEnd();
  if (t === "" || STOP_END.test(t)) return true;
  const last = t.slice(t.lastIndexOf("\n") + 1).trim();
  return /^\\/.test(last) && /([}\]]|\\(item|par))$/.test(last);
}

/** Scan cards: the cite goes to the end of the sentence (before its final punctuation), found by its
 * cleaned text in the rendered lines; slot spans refer to the cleaned text and are not used. */
async function placeCleaned(doc: Document, track: SentenceTrack, key: string, opts: { waitMs?: number }): Promise<PlaceResult> {
  const content = doc.querySelector(".cm-content");
  if (!content || track.sent.trim() === "") return "not-found";
  const lines = Array.from(content.querySelectorAll(".cm-line"));
  const text = lines.map((l) => l.textContent ?? "").join("\n");
  const prev = track.range;
  let range: { start: number; end: number } | null = prev && stillFits(text, prev) ? prev : null;
  if (!range) range = locateCleaned(text, track.sent);
  if (!range) return "not-found";
  const at = insertionPoint(text, range);
  const edit = citeAt(text, at, key);
  if (edit.kind === "already") { track.range = edges(text, range.start, range.end); return "already"; }
  const from = pointAt(lines, edit.start);
  const to = edit.end === edit.start ? from : pointAt(lines, edit.end);
  if (!from || !to || !(content instanceof HTMLElement)) return "refused";
  const found: Found = { kind: "one", content, lines, text, start: range.start, end: range.end, at: (o) => range!.start + o };
  content.focus();
  const sel = doc.getSelection();
  if (!sel) return "refused";
  const r = doc.createRange();
  r.setStart(from.node, from.offset);
  r.setEnd(to.node, to.offset);
  sel.removeAllRanges();
  sel.addRange(r);
  if (!selectionIsAt(doc, found, from.line, to.line)) return "refused";
  if (!insertAtCursor(doc, edit.newText)) return "refused";
  const after = text.slice(0, edit.start) + edit.newText + text.slice(edit.end);
  const win = after.slice(Math.max(0, edit.start - 30), edit.start + edit.newText.length + 30);
  const deadline = Date.now() + (opts.waitMs ?? 400);
  for (;;) {
    const now = Array.from(doc.querySelectorAll(".cm-content .cm-line")).map((l) => l.textContent ?? "").join("\n");
    if (now.includes(win)) break;
    if (Date.now() >= deadline) return "unverified";
    await sleep(20);
  }
  const end = edit.end <= range.end ? range.end + edit.newText.length - (edit.end - edit.start) : edit.start + edit.newText.length;
  track.range = edges(after, range.start, end);
  return "inserted";
}

/** Is the sentence in the rendered lines at all (once or more)? Used to decide whether to scroll. */
export function sentenceRendered(doc: Document, track: SentenceTrack): boolean {
  if (!track.cleaned) return findSentence(doc, track.now).kind !== "none";
  const content = doc.querySelector(".cm-content");
  if (!content) return false;
  const text = Array.from(content.querySelectorAll(".cm-line")).map((l) => l.textContent ?? "").join("\n");
  if (track.range && stillFits(text, track.range)) return true;
  return track.sent.trim() !== "" && locate(text, track.sent, {}, { fuzzy: false }) !== null;
}
