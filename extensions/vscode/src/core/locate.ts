import { isAbbrev, isBoundary, skipArgs, skipBoundary, commandName } from "./latex";
import type { Span } from "./ranges";

interface Tok { w: string; start: number; end: number }

const CITE_LIKE = /^(?:[a-z]*cite[a-z]*|ref|eqref|pageref|autoref|cref|Cref|nameref|label)$/i;
const WORD = /[\p{L}\p{N}\p{M}]+/uy;
/** Accent macros (`\'e`, `\"{o}`, `\c c`, `\"{\i}`) are part of the word: `caf\'e` reads `cafe`. */
const ACCENT = /\\(?:['"^`~=.]|[uvHcdbkr](?=[\s{]))\s*(?:\{\s*\\?([A-Za-z])\s*\}|\\?([A-Za-z]))/y;
const TERMINAL = ".?!。？！";
const CLOSERS = "'\"’”)";

function readWord(text: string, i: number): { w: string; end: number } | null {
  let w = "";
  let j = i;
  for (;;) {
    WORD.lastIndex = j;
    const m = WORD.exec(text);
    if (m) { w += m[0]; j += m[0].length; continue; }
    if (text[j] === "\\") {
      ACCENT.lastIndex = j;
      const a = ACCENT.exec(text);
      if (a) { w += a[1] ?? a[2]; j += a[0].length; continue; }
    }
    break;
  }
  return w ? { w: w.toLowerCase(), end: j } : null;
}

/**
 * Lowercase words of LaTeX source (or of already-cleaned text) with source offsets.
 * (`comments` off for cleaned sentences, where a bare `%` is an unescaped `\%`.)
 * Skips comments, math, cite/ref/label commands with arguments, control-word names and `~`.
 */
function tokenize(text: string, comments = true): Tok[] {
  const out: Tok[] = [];
  const n = text.length;
  let i = 0;
  while (i < n) {
    const ch = text[i]!;
    if (ch === "%" && comments) {
      const nl = text.indexOf("\n", i);
      i = nl < 0 ? n : nl;
    } else if (ch === "\\") {
      const word = readWord(text, i);
      if (word) {
        out.push({ w: word.w, start: i, end: word.end });
        i = word.end;
        continue;
      }
      const nx = text[i + 1];
      if (nx === "(" || nx === "[") {
        const close = text.indexOf(nx === "(" ? "\\)" : "\\]", i + 2);
        i = close < 0 ? i + 2 : close + 2;
      } else if (nx !== undefined && /[A-Za-z]/.test(nx)) {
        const name = commandName(text, i);
        i += 1 + name.length;
        if (CITE_LIKE.test(name)) i = skipArgs(text, i);
        else if (text[i] === "*") i++;
      } else i += 2;
    } else if (ch === "$") {
      const dbl = text[i + 1] === "$";
      const close = text.indexOf(dbl ? "$$" : "$", i + (dbl ? 2 : 1));
      i = close < 0 ? i + 1 : close + (dbl ? 2 : 1);
    } else {
      const word = readWord(text, i);
      if (word) {
        out.push({ w: word.w, start: i, end: word.end });
        i = word.end;
      } else i += 1;
    }
  }
  return out;
}

/** Tokens and line starts of one document text (build once, locate many sentences). */
export class DocIndex {
  readonly toks: Tok[];
  readonly lineStarts: number[];
  constructor(readonly text: string) {
    this.toks = tokenize(text);
    this.lineStarts = [0];
    for (let p = text.indexOf("\n"); p >= 0; p = text.indexOf("\n", p + 1)) this.lineStarts.push(p + 1);
  }
  lineOf(off: number): number {
    const ls = this.lineStarts;
    let lo = 0, hi = ls.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (ls[mid]! <= off) lo = mid; else hi = mid - 1;
    }
    return lo;
  }
  /** Offset of the hint: the offset itself, or the first non-blank character of the line. */
  hintOffset(hint: { offset?: number; line?: number }): number {
    if (hint.offset !== undefined && Number.isFinite(hint.offset)) {
      return Math.min(Math.max(0, hint.offset), this.text.length);
    }
    if (hint.line === undefined || !Number.isFinite(hint.line)) return 0;
    let p = this.lineStarts[Math.min(Math.max(0, hint.line), this.lineStarts.length - 1)]!;
    while (p < this.text.length && (this.text[p] === " " || this.text[p] === "\t")) p++;
    return p;
  }
}

/** Brace depth at `to` relative to `from` (math, comments and escapes ignored). */
function relDepth(text: string, from: number, to: number): number {
  let d = 0;
  for (let i = from; i < to; i++) {
    const c = text[i]!;
    if (c === "\\") i++;
    else if (c === "%") { const nl = text.indexOf("\n", i); i = nl < 0 || nl >= to ? to : nl; }
    else if (c === "{") d++;
    else if (c === "}") d--;
  }
  return d;
}

function isBlankLineAt(text: string, nl: number): boolean {
  return /^\n[ \t]*\r?\n/.test(text.slice(nl, nl + 64)) || /^\n[ \t]*\r?$/.test(text.slice(nl, nl + 64));
}

/** A `.` that ends a sentence: not inside a word/number (3.5, w.r.t), not an abbreviation. */
function terminalAt(text: string, j: number): boolean {
  const c = text[j]!;
  if (!TERMINAL.includes(c)) return false;
  if (c !== ".") return true;
  const nx = text[j + 1];
  if (nx !== undefined && /[\p{L}\p{N}]/u.test(nx)) return false;
  return !isAbbrev(text, j);
}

/**
 * The end of a sentence whose source starts at `start` and whose last word ends at `lastEnd`:
 * extended over what the scanner drops after the last word — `~`, inline math, `\ref`/`\cite`
 * commands with their arguments, closing braces and quotes, abbreviation dots — up to and
 * including the terminal punctuation. Never crosses a blank line or a block boundary.
 */
export function extendEnd(text: string, start: number, lastEnd: number): number {
  let depth = Math.max(0, relDepth(text, start, lastEnd));
  let e = lastEnd;
  let j = lastEnd;
  const n = text.length;
  while (j < n) {
    const c = text[j]!;
    if (c === " " || c === "\t" || c === "\r" || c === "~") { j++; continue; }
    if (c === "\n") {
      if (isBlankLineAt(text, j)) break;
      j++;
      continue;
    }
    if (c === "%") {
      const nl = text.indexOf("\n", j);
      j = nl < 0 ? n : nl;
      continue;
    }
    if (c === "}") {
      if (depth === 0) break;
      depth--;
      e = j = j + 1;
      continue;
    }
    if (c === "$") {
      if (text[j + 1] === "$") break;
      const close = text.indexOf("$", j + 1);
      if (close < 0) break;
      e = j = close + 1;
      continue;
    }
    if (c === "\\") {
      const nx = text[j + 1];
      if (nx === "(") {
        const close = text.indexOf("\\)", j + 2);
        if (close < 0) break;
        e = j = close + 2;
        continue;
      }
      if (nx === "," || nx === ";" || nx === " ") { j += 2; continue; }
      const name = commandName(text, j);
      if (name && CITE_LIKE.test(name)) {
        e = j = skipArgs(text, j + 1 + name.length);
        continue;
      }
      break;
    }
    if (CLOSERS.includes(c)) { e = j = j + 1; continue; }
    if (TERMINAL.includes(c)) {
      if (!terminalAt(text, j)) { e = j = j + 1; continue; }
      e = j = j + 1;
      if (depth > 0) continue;
      while (e < n && CLOSERS.includes(text[e]!)) e++;
      return e;
    }
    break;
  }
  return e;
}

/**
 * Rule B — where the cite for the sentence in `span` goes, never outside `span`:
 * before the last terminal punctuation (outside braces, brackets and math; not an abbreviation
 * or decimal); otherwise (or when words follow it) at the end of the last word/closing construct,
 * before trailing whitespace, comments, `\\`, environment ends and sectioning commands.
 */
export function insertionPoint(text: string, span: Span): number {
  const end = Math.min(span.end, text.length);
  let depth = 0;
  let brack = 0;
  let lastTerm = -1;
  let afterTerm = false;
  let lastContent = -1;
  const content = (to: number) => {
    lastContent = to;
    if (lastTerm >= 0) afterTerm = true;
  };
  let j = Math.max(0, span.start);
  while (j < end) {
    const c = text[j]!;
    if (c === " " || c === "\t" || c === "\r" || c === "\n" || c === "~") { j++; continue; }
    if (c === "%") {
      const nl = text.indexOf("\n", j);
      j = nl < 0 || nl > end ? end : nl;
      continue;
    }
    if (depth === 0 && brack === 0 && isBoundary(text, j)) {
      if (lastContent >= 0) break; // the range ends before the next block
      const b = skipBoundary(text, j, end);
      j = Math.max(b, j + 1);
      continue;
    }
    if (c === "\\") {
      const nx = text[j + 1];
      if (nx === "\\") { j = skipArgs(text, j + 2, end); continue; } // line break
      if (nx === "(" || nx === "[") {
        const close = text.indexOf(nx === "(" ? "\\)" : "\\]", j + 2);
        j = close < 0 || close + 2 > end ? end : close + 2;
        content(j);
        continue;
      }
      if (nx === "," || nx === ";" || nx === ":" || nx === "!" || nx === " ") { j += 2; continue; }
      const name = commandName(text, j);
      j += name ? 1 + name.length : 2;
      content(Math.min(j, end));
      continue;
    }
    if (c === "$") {
      const dbl = text[j + 1] === "$";
      const close = text.indexOf(dbl ? "$$" : "$", j + (dbl ? 2 : 1));
      j = close < 0 || close >= end ? end : close + (dbl ? 2 : 1);
      content(j);
      continue;
    }
    if (c === "{") { depth++; j++; continue; }
    if (c === "}") {
      if (depth === 0) {
        // the span began inside a group that ends here (a heading macro in front of the sentence):
        // the sentence goes on, and punctuation inside that group was not its end
        lastContent = ++j;
        lastTerm = -1;
        afterTerm = false;
        continue;
      }
      depth--;
      content(++j);
      continue;
    }
    if (c === "[") { brack++; j++; continue; }
    if (c === "]") { brack = Math.max(0, brack - 1); content(++j); continue; }
    if (CLOSERS.includes(c)) { lastContent = ++j; continue; }
    if (depth === 0 && brack === 0 && terminalAt(text, j)) {
      lastContent = j + 1;
      lastTerm = j;
      afterTerm = false;
      j++;
      continue;
    }
    content(++j);
  }
  if (lastTerm >= 0 && !afterTerm) {
    let p = lastTerm;
    while (text[p] === "." && p > span.start && text[p - 1] === ".") p--; // ellipsis
    return p;
  }
  if (lastContent >= 0) return lastContent;
  return end;
}

/** The block (paragraph, list item, text between display math/sectioning) around `off`. */
function blockAround(text: string, off: number): [number, number] {
  // paragraph by blank lines
  let ps = 0;
  let pe = text.length;
  const blank = /\n[ \t]*\r?\n/g;
  for (let m = blank.exec(text); m; m = blank.exec(text)) {
    if (m.index + m[0].length <= off) ps = m.index + m[0].length;
    else if (m.index >= off) { pe = m.index; break; }
    else { ps = m.index + m[0].length; } // `off` inside the blank run
  }
  // structural boundaries inside the paragraph
  const iv: [number, number][] = [];
  for (let i = ps; i < pe;) {
    const c = text[i]!;
    if (c === "%") { const nl = text.indexOf("\n", i); i = nl < 0 ? pe : nl; continue; }
    if (c === "\\" || c === "$") {
      if (isBoundary(text, i) || (c === "\\" && commandName(text, i) === "label")) {
        const after = Math.max(skipBoundary(text, i, pe), i + 1);
        iv.push([i, after]);
        i = after;
      } else i += c === "\\" ? 2 : 1;
      continue;
    }
    i++;
  }
  // a hint on a boundary (or on the blanks before one) belongs to the text after it
  let h = off;
  for (;;) {
    while (h < pe && /\s/.test(text[h]!)) h++;
    const hit = iv.find(([i, after]) => i <= h && h < after);
    if (!hit) break;
    h = hit[1];
  }
  let bs = ps;
  let be = pe;
  for (const [i, after] of iv) {
    if (after <= h) bs = after;
    else if (i >= h) { be = i; break; }
  }
  return [bs, Math.max(bs, be)];
}

/** Does the source after `e` end the sentence (terminal punctuation, block end, blank line)? */
function endsSentence(text: string, e: number): boolean {
  let k = e;
  while (k > 0 && CLOSERS.includes(text[k - 1]!)) k--;
  if (k > 0 && TERMINAL.includes(text[k - 1]!) && terminalAt(text, k - 1)) return true;
  let j = e;
  for (;;) {
    while (j < text.length && /[ \t\r~]/.test(text[j]!)) j++;
    if (j >= text.length || text[j] === "}") return true;
    if (text[j] === "%") { const nl = text.indexOf("\n", j); j = nl < 0 ? text.length : nl; continue; }
    if (text[j] === "\n") {
      if (isBlankLineAt(text, j)) return true;
      j++;
      continue;
    }
    return isBoundary(text, j) || text.startsWith("\\\\", j);
  }
}

function sentenceTokens(sentence: string): string[] {
  return tokenize(sentence, false).map((t) => t.w);
}

function endsWithTerminal(sentence: string): boolean {
  const s = sentence.trimEnd().replace(/['"’”)]+$/, "");
  return s.length > 0 && TERMINAL.includes(s[s.length - 1]!);
}

/** Exact token-sequence match nearest the hint, within `maxLineDist` lines of it. */
function exact(idx: DocIndex, S: string[], hintOff: number, maxLineDist: number): Span | null {
  const D = idx.toks;
  const n = S.length;
  const hintLine = idx.lineOf(hintOff);
  let best = -1;
  let bestKey: [number, number] = [Infinity, Infinity];
  for (let i = 0; i + n <= D.length; i++) {
    if (D[i]!.w !== S[0]) continue;
    let ok = true;
    for (let k = 1; k < n; k++) if (D[i + k]!.w !== S[k]) { ok = false; break; }
    if (!ok) continue;
    const ld = Math.abs(idx.lineOf(D[i]!.start) - hintLine);
    if (ld > maxLineDist) continue;
    const key: [number, number] = [ld, Math.abs(D[i]!.start - hintOff)];
    if (key[0] < bestKey[0] || (key[0] === bestKey[0] && key[1] < bestKey[1])) { best = i; bestKey = key; }
  }
  if (best < 0) return null;
  const start = D[best]!.start;
  return { start, end: extendEnd(idx.text, start, D[best + n - 1]!.end) };
}

/**
 * Rule C — fuzzy alignment inside the block around the hint: the edit-distance-cheapest
 * window (free start and end), leftmost-ending; a window ending at a sentence end is preferred
 * when the sentence had terminal punctuation. Accepts at most 30% edits (exact for < 4 words).
 */
function fuzzy(idx: DocIndex, S: string[], hintOff: number, wantEnd: boolean): Span | null {
  const text = idx.text;
  const [bs, be] = blockAround(text, hintOff);
  let P = idx.toks.filter((t) => t.start >= bs && t.end <= be);
  if (P.length > 4000) {
    let c = P.findIndex((t) => t.start >= hintOff);
    if (c < 0) c = P.length;
    P = P.slice(Math.max(0, c - 2000), c + 2000);
  }
  const n = S.length;
  const m = P.length;
  if (m === 0) return null;
  const maxCost = n < 4 ? 0 : Math.floor(0.3 * n);
  let prev = new Int32Array(m + 1);
  let prevS = new Int32Array(m + 1);
  let cur = new Int32Array(m + 1);
  let curS = new Int32Array(m + 1);
  for (let j = 0; j <= m; j++) { prev[j] = 0; prevS[j] = j; }
  for (let i = 1; i <= n; i++) {
    cur[0] = i;
    curS[0] = 0;
    const si = S[i - 1];
    for (let j = 1; j <= m; j++) {
      let v = prev[j - 1]! + (si === P[j - 1]!.w ? 0 : 1);
      let s = prevS[j - 1]!;
      const up = prev[j]! + 1;
      if (up < v) { v = up; s = prevS[j]!; }
      const left = cur[j - 1]! + 1;
      if (left < v) { v = left; s = curS[j - 1]!; }
      cur[j] = v;
      curS[j] = s;
    }
    [prev, cur] = [cur, prev];
    [prevS, curS] = [curS, prevS];
  }
  let minC = Infinity;
  for (let j = 1; j <= m; j++) minC = Math.min(minC, prev[j]!);
  if (minC > maxCost) return null;
  let best: { score: number; span: Span } | null = null;
  let tried = 0;
  for (let j = 1; j <= m && tried < 200; j++) {
    const cost = prev[j]!;
    if (cost > maxCost || cost > minC + 1) continue;
    tried++;
    const first = Math.min(prevS[j]!, j - 1);
    const start = P[first]!.start;
    const end = extendEnd(text, start, P[j - 1]!.end);
    const score = cost + (wantEnd && !endsSentence(text, end) ? 1.5 : 0);
    if (!best || score < best.score) best = { score, span: { start, end } };
  }
  return best ? best.span : null;
}

/**
 * Find `sentence` (source text, or the scanner's cleaned text) in a document.
 * Exact token match nearest the hint within `maxLineDist` lines; then, when `fuzzy`, the
 * block-bounded alignment (approx: true). The span runs from the first word to the sentence end.
 */
export function locate(
  doc: DocIndex | string, sentence: string, hint: { offset?: number; line?: number },
  opts: { maxLineDist?: number; fuzzy?: boolean } = {},
): (Span & { approx: boolean }) | null {
  const idx = typeof doc === "string" ? new DocIndex(doc) : doc;
  const S = sentenceTokens(sentence);
  if (S.length === 0) return null;
  const h = idx.hintOffset(hint);
  const r = exact(idx, S, h, opts.maxLineDist ?? Infinity);
  if (r) return { ...r, approx: false };
  if (!opts.fuzzy) return null;
  const f = fuzzy(idx, S, h, endsWithTerminal(sentence));
  return f ? { ...f, approx: true } : null;
}

/** Do the words in `span` still look like `sentence` (half of its words present)? */
function plausible(text: string, span: Span, sentence: string): boolean {
  const S = sentenceTokens(sentence);
  if (S.length === 0) return true;
  const have = new Map<string, number>();
  for (const t of tokenize(text.slice(span.start, span.end))) have.set(t.w, (have.get(t.w) ?? 0) + 1);
  let hit = 0;
  for (const w of S) {
    const k = have.get(w) ?? 0;
    if (k > 0) { hit++; have.set(w, k - 1); }
  }
  return 2 * hit >= S.length;
}

/**
 * Where to insert the cite for `sentence` in `text`.
 * With a tracked range (still holding the sentence's words): rule B inside it, exact.
 * Otherwise (last resort): fuzzy relocation in the block around the hint, then an exact match
 * within 50 lines; the result is approximate.
 */
export function citePosition(
  text: string, sentence: string, tracked: Span | null, hint: { offset?: number; line?: number },
): { at: number; span: Span; approx: boolean } | null {
  if (tracked && tracked.end <= text.length && plausible(text, tracked, sentence)) {
    return { at: insertionPoint(text, tracked), span: tracked, approx: false };
  }
  const S = sentenceTokens(sentence);
  if (S.length === 0) return null;
  const idx = new DocIndex(text);
  const h = idx.hintOffset(hint);
  const span = fuzzy(idx, S, h, endsWithTerminal(sentence)) ?? exact(idx, S, h, 50);
  return span ? { at: insertionPoint(text, span), span, approx: true } : null;
}
