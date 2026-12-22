export const ABBREV =
  /(?:^|[^A-Za-z])(?:e\.g|i\.e|w\.r\.t|et al|etc|approx|resp|viz|vs|cf|pp|vol|Figs?|Secs?|Sects?|Eqs?|Tabs?|Thms?|Lems?|Defs?|Props?|Algs?|Chs?)\.$/i;

/** True when the `.` at `j` ends a known abbreviation (e.g., et al., Fig., w.r.t.). */
export function isAbbrev(text: string, j: number): boolean {
  return ABBREV.test(text.slice(Math.max(0, j - 10), j + 1));
}

const CITE_RANGE = /\\(?:cite[a-z]*|autocite)\*?(?:\[[^\]]*\])*\{[^}]*\}/g;
const BLANK_LINE = /\r?\n[ \t]*\r?\n/y;

/** Commands that start a new block: never part of a sentence. */
export const BOUNDARY_CMD = /^(?:item|bibitem|begin|end|part|chapter|(?:sub)*section|(?:sub)?paragraph)$/;
const MATH_ENV = /^(?:equation|align|alignat|flalign|gather|multline|eqnarray|displaymath|math)\*?$/;
const CLOSERS = "'\"’”)";

/** Index after the balanced `{...}`/`[...]` group starting at `i` (or `i` if none). */
export function skipGroup(text: string, i: number, to = text.length): number {
  const open = text[i];
  if (open !== "{" && open !== "[") return i;
  const close = open === "{" ? "}" : "]";
  let d = 0;
  for (let j = i; j < to; j++) {
    const c = text[j]!;
    if (c === "\\") { j++; continue; }
    if (c === open) d++;
    else if (c === close && --d === 0) return j + 1;
  }
  return to;
}

/** Index after a command's optional star and its directly following `[...]`/`{...}` arguments. */
export function skipArgs(text: string, j: number, to = text.length): number {
  if (text[j] === "*") j++;
  for (;;) {
    let k = j;
    while (k < to && (text[k] === " " || text[k] === "\t")) k++;
    if (text[k] !== "{" && text[k] !== "[") return j;
    j = skipGroup(text, k, to);
  }
}

/** Name of the control word at `i` (text[i] === "\\"), or "" when it is not a control word. */
export function commandName(text: string, i: number): string {
  let j = i + 1;
  while (j < text.length && /[A-Za-z]/.test(text[j]!)) j++;
  return text.slice(i + 1, j);
}

/**
 * If a structural boundary (\\item, \\begin, \\end, sectioning, display math, a math
 * environment, \\label) starts at `i`, the index after it; otherwise -1.
 */
export function skipBoundary(text: string, i: number, to = text.length): number {
  if (text.startsWith("\\[", i)) {
    const c = text.indexOf("\\]", i + 2);
    return c < 0 || c + 2 > to ? to : c + 2;
  }
  if (text.startsWith("$$", i)) {
    const c = text.indexOf("$$", i + 2);
    return c < 0 || c + 2 > to ? to : c + 2;
  }
  if (text[i] !== "\\") return -1;
  const name = commandName(text, i);
  if (!BOUNDARY_CMD.test(name) && name !== "label") return -1;
  const after = skipArgs(text, i + 1 + name.length, to);
  if (name === "begin") {
    const env = /^\{([^}]*)\}/.exec(text.slice(i + 6, i + 40))?.[1] ?? "";
    if (MATH_ENV.test(env)) {
      const endTag = `\\end{${env}}`;
      const c = text.indexOf(endTag, after);
      return c < 0 || c + endTag.length > to ? to : c + endTag.length;
    }
  }
  return after;
}

/** True when a block boundary that ends a sentence starts at `i`. */
export function isBoundary(text: string, i: number): boolean {
  if (text.startsWith("\\[", i) || text.startsWith("$$", i)) return true;
  return text[i] === "\\" && BOUNDARY_CMD.test(commandName(text, i));
}

/** End of the inline math starting at `i` (`$...$` or `\\(...\\)`), or -1. */
function skipInlineMath(text: string, i: number, to: number): number {
  if (text[i] === "$" && text[i + 1] !== "$") {
    const c = text.indexOf("$", i + 1);
    return c < 0 || c >= to ? -1 : c + 1;
  }
  if (text.startsWith("\\(", i)) {
    const c = text.indexOf("\\)", i + 2);
    return c < 0 || c + 2 > to ? -1 : c + 2;
  }
  return -1;
}

/** Skip whitespace, comments and structural boundaries before a sentence. */
function skipLeading(text: string, pos: number, to: number): number {
  for (;;) {
    while (pos < to && /\s/.test(text[pos]!)) pos++;
    if (pos >= to) return to;
    if (text[pos] === "%") {
      const nl = text.indexOf("\n", pos);
      pos = nl < 0 || nl >= to ? to : nl;
      continue;
    }
    const b = skipBoundary(text, pos, to);
    if (b < 0) return pos;
    pos = Math.max(b, pos + 1);
  }
}

/**
 * Segments of text[from, to): [start, end] pairs. Sentences end at terminal punctuation
 * (outside braces and math, not after an abbreviation or inside a decimal), blank lines and
 * block boundaries (\\item, \\begin/\\end, sectioning, display math). Comments skipped. Linear.
 */
/**
 * If the terminal punctuation at `j` ends a sentence, the index after it (and after closing
 * quotes/parentheses); otherwise -1. An ellipsis ends only at its last dot.
 */
function terminalEnd(text: string, j: number, to: number): number {
  const ch = text[j]!;
  if (ch === "。" || ch === "！" || ch === "？") return j + 1;
  if (!(ch === "." || ch === "?" || ch === "!") || (ch === "." && isAbbrev(text, j))) return -1;
  let k = j + 1;
  while (k < to && CLOSERS.includes(text[k]!)) k++;
  if (k >= to || /\s|%/.test(text[k]!) || /^~\\[a-z]*cite/i.test(text.slice(k, k + 12))) return k;
  return -1;
}

function segment(text: string, from: number, to: number): [number, number][] {
  const cites: [number, number][] = [];
  for (const m of text.slice(from, to).matchAll(CITE_RANGE)) {
    cites.push([from + m.index!, from + m.index! + m[0].length]);
  }
  let ci = 0;
  const segs: [number, number][] = [];
  let pos = from;
  while (pos < to) {
    pos = skipLeading(text, pos, to);
    if (pos >= to) break;
    const start = pos;
    let end = to;
    let next = to;
    let depth = 0;
    /** prose[d]: the group open at depth d holds several sentences. */
    const prose: boolean[] = [];
    let j = start;
    while (j < to) {
      while (ci < cites.length && cites[ci]![1] <= j) ci++;
      if (ci < cites.length && cites[ci]![0] <= j) { j = cites[ci]![1]; continue; }
      const ch = text[j]!;
      if (ch === "%") {
        const nl = text.indexOf("\n", j);
        j = nl < 0 || nl >= to ? to : nl;
        continue;
      }
      if (j > start && isBoundary(text, j)) { end = j; next = j; break; }
      const m = skipInlineMath(text, j, to);
      if (m >= 0) { j = m; continue; }
      if (ch === "\\") {
        const name = commandName(text, j);
        j += name ? 1 + name.length : 2;
        continue;
      }
      if (ch === "{") {
        depth++;
        prose[depth] = false;
      } else if (ch === "}") {
        if (depth === 0) { end = j; next = j + 1; break; }
        const wasProse = prose[depth] === true;
        depth--;
        // A multi-sentence group that ends with a sentence ends the outer sentence too.
        if (depth === 0 && wasProse && (j + 1 >= to || /\s/.test(text[j + 1]!)) &&
            /[.?!。？！]['"’”)]*\s*$/.test(text.slice(Math.max(start, j - 8), j))) {
          end = j + 1; next = j + 1; break;
        }
      } else if (ch === "\n" || ch === "\r") {
        BLANK_LINE.lastIndex = j;
        const b = BLANK_LINE.exec(text);
        if (b) { end = j; next = j + b[0].length; break; }
      } else {
        const k = terminalEnd(text, j, to);
        if (k >= 0) {
          if (depth === 0) { end = k; next = k; break; }
          let w = k;
          while (w < to && /\s/.test(text[w]!)) w++;
          if (w > k && w < to && text[w] !== "}") prose[depth] = true;
        }
      }
      j++;
    }
    if (end === to) next = to;
    while (end > start && /\s/.test(text[end - 1]!)) end--;
    if (end > start) segs.push([start, end]);
    pos = Math.max(next, start + 1);
  }
  return segs;
}

/** Start of the paragraph containing `offset` (just after the previous blank line). */
function paragraphStart(text: string, offset: number): number {
  let i = Math.min(offset, text.length);
  for (;;) {
    i = text.lastIndexOf("\n", i - 1);
    if (i <= 0) return 0;
    const k = text.lastIndexOf("\n", i - 1);
    if (k >= 0 && /^[ \t\r]*$/.test(text.slice(k + 1, i))) return i + 1;
  }
}

/** End of the paragraph containing `offset` (index of the newline before the next blank line). */
function paragraphEnd(text: string, offset: number): number {
  let i = Math.max(0, offset - 1);
  for (;;) {
    i = text.indexOf("\n", i + 1);
    if (i < 0) return text.length;
    const m = /[ \t]*\r?(?:\n|$)/y;
    m.lastIndex = i + 1;
    if (m.test(text) && i + 1 <= text.length) return i;
  }
}

/** Index of the `}` closing the group opened at `open`, or -1 before `to`. */
function closeOf(text: string, open: number, to: number): number {
  let d = 0;
  for (let j = open; j < to; j++) {
    const c = text[j]!;
    if (c === "\\") { j++; continue; }
    if (c === "%") { const nl = text.indexOf("\n", j); if (nl < 0) return -1; j = nl; continue; }
    if (c === "{") d++;
    else if (c === "}" && --d === 0) return j;
  }
  return -1;
}

/**
 * The sentence in the innermost brace group around `offset` that holds several sentences
 * (`\\added{A. B.}`, `{\\color{blue} A. B.}`, `\\footnote{A. B.}`), or null when there is none.
 */
function sentenceInGroup(text: string, offset: number): [number, number] | null {
  const ps = paragraphStart(text, offset);
  const pe = paragraphEnd(text, offset);
  const stack: number[] = [];
  for (let i = ps; i < offset && i < text.length; i++) {
    const c = text[i]!;
    if (c === "\\") { i++; continue; }
    if (c === "%") { const nl = text.indexOf("\n", i); if (nl < 0 || nl >= offset) break; i = nl; continue; }
    if (c === "{") stack.push(i);
    else if (c === "}") stack.pop();
  }
  for (let g = stack.length - 1; g >= 0; g--) {
    const open = stack[g]!;
    const close = closeOf(text, open, Math.min(text.length, pe + 1));
    if (close < 0 || close < offset) continue;
    const segs = segment(text, open + 1, close);
    if (segs.length < 2) continue;
    return segs.find(([, e]) => offset <= e) ?? segs[segs.length - 1]!;
  }
  return null;
}

export function sentenceAt(
  text: string, offset: number,
): { start: number; end: number; text: string } {
  const g = sentenceInGroup(text, offset);
  if (g) return { start: g[0], end: g[1], text: text.slice(g[0], g[1]) };
  let from = paragraphStart(text, offset);
  let last: [number, number] = [0, 0];
  while (from < text.length) {
    const to = Math.max(from, paragraphEnd(text, Math.max(offset, from)));
    const segs = segment(text, from, to);
    const seg = segs.find(([, e]) => offset <= e);
    if (seg) return { start: seg[0], end: seg[1], text: text.slice(seg[0], seg[1]) };
    if (segs.length) last = segs[segs.length - 1]!;
    if (to >= text.length) break;
    from = to + 1;
  }
  return { start: last[0], end: last[1], text: text.slice(last[0], last[1]) };
}

const CITE_BEFORE = /\\(?:cite|citep|citet|autocite)\*?(?:\[[^\]]*\])*\{([^}]*)\}$/;

export function citeEdit(
  text: string, at: number, key: string,
): { start: number; end: number; newText: string } | null {
  let p = at;
  if (p > 0 && ".,;".includes(text[p - 1]!) && !(text[p - 1] === "." && isAbbrev(text, p - 1))) p--;
  let q = p;
  while (q > 0 && (text[q - 1] === " " || text[q - 1] === "~")) q--;
  const m = CITE_BEFORE.exec(text.slice(0, q));
  if (m) {
    const keys = m[1]!.split(",").map((k) => k.trim());
    if (keys.includes(key)) return null;
    const empty = m[1]!.trim() === "";
    return { start: q - 1, end: q - 1, newText: empty ? key : `,${key}` };
  }
  return { start: p, end: p, newText: `~\\cite{${key}}` };
}

export function bibFiles(texSource: string): string[] {
  const src = texSource.replace(/(^|[^\\])%.*$/gm, "$1");
  const out: string[] = [];
  const re = /\\(bibliography|addbibresource)\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}/g;
  for (const m of src.matchAll(re)) {
    for (const raw of m[2]!.split(",")) {
      const f = raw.trim();
      if (!f) continue;
      out.push(f.endsWith(".bib") ? f : `${f}.bib`);
    }
  }
  return out;
}

const ENTRY_RE = /^[ \t]*@(\w+)\s*[{(]\s*([^,\s})]+)\s*,/gm;
const NON_ENTRY = new Set(["string", "comment", "preamble"]);

function entryKeys(text: string): Set<string> {
  const keys = new Set<string>();
  for (const m of text.matchAll(ENTRY_RE)) {
    if (!NON_ENTRY.has(m[1]!.toLowerCase())) keys.add(m[2]!.toLowerCase());
  }
  return keys;
}

export function appendBib(bibText: string, entry: string): string | null {
  const [key] = [...entryKeys(entry)];
  if (key !== undefined && entryKeys(bibText).has(key)) return null;
  const eol = bibText.includes("\r\n") ? "\r\n" : "\n";
  const body = entry.trim().replace(/\r?\n/g, eol);
  const base = bibText.trimEnd();
  return (base ? base + eol + eol : "") + body + eol;
}
