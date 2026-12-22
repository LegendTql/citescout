/** A half-open source range [start, end) in UTF-16 offsets (VS Code document offsets). */
export interface Span { start: number; end: number }

/** One entry of `TextDocumentChangeEvent.contentChanges`. */
export interface Change { rangeOffset: number; rangeLength: number; text: string }

/**
 * Map `s` through one content change.
 * - wholly before (ends at or before `start`, incl. an insertion at `start`): shifted;
 * - wholly after (starts at or after `end`, incl. an insertion at `end`): unchanged,
 *   unless `growAtEnd` and the change is an insertion exactly at `end` (then it is inside);
 * - inside: the end grows/shrinks;
 * - deleting the whole range or crossing its start: null (invalidated);
 * - crossing the end: the range ends where the inserted text ends.
 */
export function mapSpan(s: Span, c: Change, growAtEnd = false): Span | null {
  const a = c.rangeOffset;
  const b = a + c.rangeLength;
  const delta = c.text.length - c.rangeLength;
  if (b <= s.start && !(a === b && a === s.end && growAtEnd)) {
    return { start: s.start + delta, end: s.end + delta };
  }
  if (a >= s.end && !(growAtEnd && a === s.end && c.rangeLength === 0)) return s;
  if (a < s.start) return null;
  if (a === s.start && b >= s.end && c.rangeLength > 0) return null;
  if (b <= s.end) return { start: s.start, end: s.end + delta };
  return { start: s.start, end: a + c.text.length };
}

/** Apply a change batch in order (VS Code applies `contentChanges` sequentially). */
export function mapSpanThrough(s: Span | null, changes: readonly Change[]): Span | null {
  for (const c of changes) {
    if (!s) return null;
    s = mapSpan(s, c);
  }
  return s;
}

interface Entry {
  doc: string;
  span: Span | null;
  last: Span;
  /** Set when the document was closed: the range's text then, to verify against the reopened text. */
  expect?: string;
}

/** Ranges per document, kept up to date from content-change events. */
export class RangeTracker {
  private next = 1;
  private readonly entries = new Map<number, Entry>();
  private readonly expected = new Map<string, number>();

  add(doc: string, span: Span): number {
    const id = this.next++;
    this.entries.set(id, { doc, span: { ...span }, last: { ...span } });
    return id;
  }

  /**
   * Current range, or null when invalidated or released. With the document's current `text`,
   * a range of a document that was closed is verified first (dropped if its text changed).
   */
  get(id: number, text?: string): Span | null {
    const e = this.entries.get(id);
    if (e && text !== undefined) this.verify(e, text);
    return e?.span ? { ...e.span } : null;
  }

  /**
   * The document was closed (`text`: its content then, undefined if unknown). It may come back
   * with other content (closed without saving): its ranges are checked when it is seen again.
   */
  closed(doc: string, text: string | undefined): void {
    for (const e of this.entries.values()) {
      if (e.doc !== doc || !e.span) continue;
      if (text === undefined || e.span.end > text.length) e.span = null;
      else e.expect = text.slice(e.span.start, e.span.end);
    }
    this.expected.delete(doc);
  }

  /** The document was (re)opened with `text`: keep ranges whose text is unchanged, drop the others. */
  opened(doc: string, text: string): void {
    for (const e of this.entries.values()) if (e.doc === doc) this.verify(e, text);
  }

  private verify(e: Entry, text: string): void {
    if (e.expect === undefined || !e.span) return;
    if (e.span.end > text.length || text.slice(e.span.start, e.span.end) !== e.expect) e.span = null;
    e.expect = undefined;
  }

  /** Last valid position (also after invalidation), undefined when released. */
  last(id: number): Span | undefined {
    const e = this.entries.get(id);
    return e ? { ...e.last } : undefined;
  }

  release(id: number): void {
    this.entries.delete(id);
  }

  /** The next change batch of `doc` treats an insertion exactly at `offset` as inside ranges ending there. */
  expectInsert(doc: string, offset: number): void {
    this.expected.set(doc, offset);
  }

  cancelExpect(doc: string): void {
    this.expected.delete(doc);
  }

  apply(doc: string, changes: readonly Change[]): void {
    const grow = this.expected.get(doc);
    this.expected.delete(doc);
    for (const e of this.entries.values()) {
      if (e.doc !== doc || !e.span) continue;
      if (e.expect !== undefined) { e.span = null; continue; } // edited before it could be verified
      let s: Span | null = e.span;
      for (const c of changes) {
        const g = grow !== undefined && c.rangeLength === 0 && c.rangeOffset === grow;
        s = mapSpan(s, c, g);
        if (!s) break;
      }
      e.span = s;
      if (s) e.last = s;
    }
  }
}

/** Content changes recorded per document while a request runs (to map snapshot offsets later). */
export class ChangeLog {
  private readonly log = new Map<string, { version: number; changes: readonly Change[] }[]>();
  private readonly lost = new Set<string>();

  record(doc: string, version: number, changes: readonly Change[]): void {
    const l = this.log.get(doc) ?? [];
    l.push({ version, changes: changes.map((c) => ({ ...c })) });
    this.log.set(doc, l);
  }

  /** The document was closed: its version numbers restart, so its snapshot offsets can't be mapped. */
  lose(doc: string): void {
    this.lost.add(doc);
  }

  /** Map a span of the snapshot taken at `sinceVersion` (0: never open) to the current text. */
  map(doc: string, sinceVersion: number, span: Span): Span | null {
    if (this.lost.has(doc)) return null;
    let s: Span | null = { ...span };
    for (const b of this.log.get(doc) ?? []) {
      if (b.version > sinceVersion) s = mapSpanThrough(s, b.changes);
    }
    return s;
  }
}
