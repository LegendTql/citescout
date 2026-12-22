import { insertAtCursor, isFileRow, rowName, rowPath, selectedFileRow } from "./editor";

// ---- Overleaf-specific (from overleaf/overleaf `main`, file-tree-item); fix here if the live site differs. ----
/** A file-tree row: `li[role="treeitem"][aria-label="<file name>"]` with the click handler on the row. */
export const ROW_SELECTOR = 'li[role="treeitem"]';
/** The clickable box inside a row: `div.entity` (fallback target when a click on the `li` does nothing). */
export const ENTITY_SELECTOR = ".entity";
export const CONTENT_SELECTOR = ".cm-content";

export interface BibRow { name: string; path: string; el: HTMLElement }

/** The project's `.bib` rows as shown in the file tree. */
export function bibRows(doc: Document): BibRow[] {
  const out: BibRow[] = [];
  doc.querySelectorAll<HTMLElement>(ROW_SELECTOR).forEach((el) => {
    const name = rowName(el);
    if (isFileRow(el) && name.toLowerCase().endsWith(".bib")) out.push({ name, path: rowPath(el), el });
  });
  return out;
}

export type BibChoice = { kind: "use"; path: string } | { kind: "ask"; paths: string[] } | { kind: "none" };

/** The first path segment ("" for a file at the project root or an unknown path). */
export function topFolder(path: string | null): string {
  const i = path ? path.indexOf("/") : -1;
  return path && i > 0 ? path.slice(0, i) : "";
}

/** Which .bib file gets the entry. Only the .bib files under the open file's top-level folder count (the
 * project root is the "folder" of a root file), or all of them when that folder has none: the only one is
 * used; else the user's remembered pick (if it is among them); else ask (nothing preselected). */
export function chooseBibFor(rows: { name: string; path: string }[], openPath: string | null, remembered: string | null): BibChoice {
  if (rows.length === 0) return { kind: "none" };
  const top = topFolder(openPath);
  const own = rows.filter((r) => topFolder(r.path) === top);
  const pool = own.length > 0 ? own : rows;
  if (pool.length === 1) return { kind: "use", path: pool[0]!.path };
  if (remembered && pool.some((r) => r.path === remembered)) return { kind: "use", path: remembered };
  return { kind: "ask", paths: pool.map((r) => r.path) };
}

/** What the selector shows per path: the name, or the path when two files share a name or any is in a folder. */
export function bibLabels(rows: { name: string; path: string }[]): Record<string, string> {
  const names = new Set<string>();
  let dup = false;
  for (const r of rows) { if (names.has(r.name)) dup = true; names.add(r.name); }
  const paths = dup || rows.some((r) => r.path.includes("/"));
  return Object.fromEntries(rows.map((r) => [r.path, paths ? r.path : r.name]));
}

/** The entry key of a BibTeX entry (`@type{key,`), or null. */
export function keyOfBibtex(bibtex: string): string | null {
  const m = /@\w+\s*\{\s*([^,\s{}]+)\s*,/.exec(bibtex);
  return m ? m[1]! : null;
}

export interface BibOpts {
  /** Give up waiting for a file to open after this long (default 20 s). No click is sent after that. */
  timeoutMs?: number;
  pollMs?: number;
  /** A file counts as open when its text stayed the same this long (default 150 ms)... */
  stableMs?: number;
  /** ...or, for an empty file, this long (default 600 ms). */
  emptyMs?: number;
  /** Before a click: wait at most this long for the current view to stop changing (default 2 s). */
  settleMs?: number;
  /** Cmd+End instead of Ctrl+End. */
  mac?: boolean;
  /** The panel's status line. */
  status?: (text: string) => void;
}

export interface BibResult {
  status: "added" | "skipped" | "open-failed" | "open-timeout" | "not-bib" | "end-failed" | "append-failed";
  /** The file that was open before is open again (selected, showing its own text). */
  restored: boolean;
  /** The file the editor shows when it is not the original one. */
  stillOn?: string;
}

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));
export const frame = (doc: Document) =>
  new Promise<void>((r) => {
    const w = doc.defaultView;
    if (w?.requestAnimationFrame) w.requestAnimationFrame(() => r());
    else setTimeout(r, 16);
  });

const isSelected = (el: Element) => el.getAttribute("aria-selected") === "true";
const contentText = (doc: Document) => doc.querySelector(CONTENT_SELECTOR)?.textContent ?? "";
const renderedLines = (doc: Document): Element[] => Array.from(doc.querySelectorAll(`${CONTENT_SELECTOR} .cm-line`));

/** The rendered lines joined with "\n" (what the editor shows right now). */
export const linesText = (doc: Document): string => renderedLines(doc).map((l) => l.textContent ?? "").join("\n");

const LATEX_ONLY = /\\(section|subsection|begin\{|end\{|documentclass|input\{|include\{|maketitle|cite)/;

/** Does this rendered text look like a .bib file: empty, or with at least one `@type{` line and none of
 * the LaTeX commands that a paper has. A cite is never typed into this, and a BibTeX entry never into a text
 * that is not this. */
export function looksLikeBib(text: string): boolean {
  if (text.trim() === "") return true;
  const lines = text.split("\n");
  return lines.some((l) => /^\s*@[A-Za-z]+\s*[{(]/.test(l)) && !lines.some((l) => LATEX_ONLY.test(l));
}

const LOADING_TEXT = /^loading(\.\.\.|\u2026)?$/i;
const shown = (el: Element): boolean => {
  for (let e: Element | null = el; e; e = e.parentElement) {
    if ((e as HTMLElement).hidden) return false;
    const st = e.ownerDocument.defaultView?.getComputedStyle(e);
    if (st && (st.display === "none" || st.visibility === "hidden")) return false;
  }
  return true;
};

/** The editor is still loading a document: no `.cm-content`, or a "Loading" text or a visible element with
 * "loading" in its class in the editor pane (outside the document's own lines). */
export function editorLoading(doc: Document): boolean {
  const content = doc.querySelector(CONTENT_SELECTOR);
  if (!content) return true;
  const pane = content.closest(".cm-editor")?.parentElement ?? content.parentElement;
  if (!pane) return false;
  for (const el of Array.from(pane.querySelectorAll("*"))) {
    if (content.contains(el)) continue;
    const text = el.children.length === 0 && LOADING_TEXT.test((el.textContent ?? "").trim());
    const cls = /loading/i.test(el.getAttribute("class") ?? "");
    if ((text || cls) && shown(el)) return true;
  }
  return false;
}

/** The first non-empty rendered lines: identifies which file the editor shows. */
export const viewSnap = (doc: Document): string =>
  renderedLines(doc).map((l) => l.textContent ?? "").filter((t) => t.trim() !== "").slice(0, 5).join("\n");

/** A file remembered by name (and Overleaf's file id when the row has one): element references go
 * stale when Overleaf re-renders the tree, so rows are looked up again each time. */
interface FileRef { name: string; path: string; id: string | null }
const idOf = (row: Element) => row.querySelector(ENTITY_SELECTOR)?.getAttribute("data-file-id") ?? null;
const refOf = (row: Element): FileRef => ({ name: rowName(row), path: rowPath(row), id: idOf(row) });
/** A row is found by its path (two `references.bib` in different folders are different files), then by id. */
function findRow(doc: Document, ref: FileRef): HTMLElement | null {
  const rows = Array.from(doc.querySelectorAll<HTMLElement>(ROW_SELECTOR)).filter((r) => isFileRow(r) && rowName(r) === ref.name);
  return rows.find((r) => rowPath(r) === ref.path) ?? rows.find((r) => ref.id !== null && idOf(r) === ref.id) ?? rows[0] ?? null;
}

function mouse(el: Element, type: string) {
  el.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true }));
}

type Resolved = Required<Omit<BibOpts, "status">> & Pick<BibOpts, "status">;
const isBibName = (name: string) => name.toLowerCase().endsWith(".bib");

/** The file of `ref` is open: its row is selected, the editor is not loading, the text fits the file's kind
 * (a .bib looks like one, anything else does not), differs from `before` (null: no comparison), and stayed
 * identical for `stableMs` (an empty text: `emptyMs`). A selected row alone proves nothing: Overleaf marks the
 * row at once and loads the document later, the old text stays rendered meanwhile. */
async function waitOpen(doc: Document, ref: FileRef, before: string | null, o: Resolved): Promise<boolean> {
  const end = Date.now() + o.timeoutMs;
  const wantBib = isBibName(ref.name);
  let last: string | null = null;
  let since = 0;
  for (;;) {
    const row = findRow(doc, ref);
    const text = contentText(doc);
    const ready = row && isSelected(row) && !editorLoading(doc) && looksLikeBib(linesText(doc)) === wantBib &&
      (before === null || text !== before);
    if (ready) {
      const now = Date.now();
      if (text !== last) { last = text; since = now; }
      else if (now - since >= (text.trim() === "" ? o.emptyMs : o.stableMs)) return true;
    } else last = null;
    if (Date.now() >= end) return false;
    await sleep(o.pollMs);
  }
}

/** Wait (at most `settleMs`) until the rendered text is identical on two polls `stableMs` apart; returns it. */
async function settle(doc: Document, o: Resolved): Promise<string> {
  let prev = contentText(doc);
  const end = Date.now() + o.settleMs;
  while (Date.now() < end) {
    await sleep(o.stableMs);
    const t = contentText(doc);
    if (t === prev) return t;
    prev = t;
  }
  return prev;
}

/** Open the file of `ref`: wait for the current view to settle, take the "before" text, send exactly ONE click
 * on its row, then wait for the full open check (see `waitOpen`). No retry and no other click, ever. */
async function openFile(doc: Document, ref: FileRef, o: Resolved): Promise<boolean> {
  const row = findRow(doc, ref);
  if (!row) return false;
  const before = await settle(doc, o);
  const row2 = findRow(doc, ref) ?? row;
  mouse(row2, "click");
  return waitOpen(doc, ref, before, o);
}

function withDefaults(doc: Document, opts: BibOpts): Resolved {
  return {
    timeoutMs: opts.timeoutMs ?? 20000,
    pollMs: opts.pollMs ?? 100,
    stableMs: opts.stableMs ?? 150,
    emptyMs: opts.emptyMs ?? 600,
    settleMs: opts.settleMs ?? 2000,
    mac: opts.mac ?? /Mac/i.test(doc.defaultView?.navigator?.platform ?? ""),
    status: opts.status,
  };
}

/** Open the project file `path` by clicking its file-tree row once. "no-row": no such row is rendered;
 * "timeout": it did not finish opening (nothing more is clicked). */
export async function openByPath(doc: Document, path: string, opts: BibOpts = {}): Promise<"ok" | "no-row" | "timeout"> {
  const row = Array.from(doc.querySelectorAll<HTMLElement>(ROW_SELECTOR)).find((r) => isFileRow(r) && rowPath(r) === path);
  if (!row) return "no-row";
  return (await openFile(doc, refOf(row), withDefaults(doc, opts))) ? "ok" : "timeout";
}

/** Safe to type BibTeX: the selected row is a `.bib` and the rendered text looks like one. */
export function canTypeBib(doc: Document): boolean {
  const row = selectedFileRow(doc);
  return !!row && isBibName(rowName(row)) && !editorLoading(doc) && looksLikeBib(linesText(doc));
}

/** Safe to type a cite into the block's file: that row is selected and the text is not a .bib's. */
export function canTypeCite(doc: Document, path: string | null): boolean {
  const row = selectedFileRow(doc);
  return !!row && (path === null || rowPath(row) === path) && !editorLoading(doc) && !looksLikeBib(linesText(doc));
}

/** Ctrl+End (Cmd+End on macOS) in the editor: CodeMirror's "go to document end". */
function pressDocEnd(content: HTMLElement, mac: boolean) {
  content.dispatchEvent(new KeyboardEvent("keydown", {
    key: "End", code: "End", ctrlKey: !mac, metaKey: mac, bubbles: true, cancelable: true,
  }));
}

/** Is the caret at the very end of the document: collapsed, in the last rendered line at the end of
 * its text, and no `.cm-gap` (CodeMirror's stand-in for lines it did not render) after that line. */
export function caretAtDocEnd(doc: Document): boolean {
  const lines = renderedLines(doc);
  const last = lines[lines.length - 1];
  const sel = doc.getSelection();
  if (!last || !sel || sel.rangeCount !== 1 || !sel.isCollapsed) return false;
  const at = sel.getRangeAt(0);
  if (!last.contains(at.startContainer)) return false;
  const rest = doc.createRange();
  rest.selectNodeContents(last);
  rest.setStart(at.startContainer, at.startOffset);
  if (rest.toString() !== "") return false;
  const content = doc.querySelector(CONTENT_SELECTOR);
  const gaps = Array.from(content?.querySelectorAll(".cm-gap") ?? []);
  return !gaps.some((g) => last.compareDocumentPosition(g) & 4 /* FOLLOWING */);
}

function placeCaretAtEnd(doc: Document, content: HTMLElement) {
  const last = renderedLines(doc).pop();
  const sel = doc.getSelection();
  if (!last || !sel) return;
  content.focus();
  const r = doc.createRange();
  r.selectNodeContents(last);
  r.collapse(false);
  sel.removeAllRanges();
  sel.addRange(r);
}

/** After the insert: the last rendered lines hold the entry's key line. */
function endHasEntry(doc: Document, key: string, bibtex: string): boolean {
  const n = bibtex.trim().split("\n").length + 3;
  return renderedLines(doc).slice(-n).map((l) => l.textContent ?? "").join("\n").includes(`{${key},`);
}

/** Append `bibtex` to the `.bib` file `name`, unless `{key,` is already in it, then reopen the file
 * that was open. One undo step in the .bib; never touches any file but that one. Nothing is inserted
 * unless the file is confirmed open and the caret confirmed at its very end. */
export async function addToBib(
  doc: Document, target: string, key: string, bibtex: string, opts: BibOpts = {},
): Promise<BibResult> {
  const o = withDefaults(doc, opts);
  const rowsNow = bibRows(doc);
  const bibEl = (rowsNow.find((r) => r.path === target) ?? rowsNow.find((r) => r.name === target))?.el;
  const origEl = selectedFileRow(doc);
  if (!bibEl || !origEl) return { status: "open-failed", restored: true };
  const orig = refOf(origEl);
  const bib = refOf(bibEl);
  const switched = orig.path !== bib.path || orig.id !== bib.id;
  // Back on the original file: one click, the same full open check (it is a .tex: no .bib-looking text).
  const restore = async (): Promise<Pick<BibResult, "restored" | "stillOn">> => {
    if (!switched) return { restored: true };
    o.status?.(`Opening ${orig.path}\u2026`);
    const ok = await openFile(doc, orig, o);
    if (ok) return { restored: true };
    const now = selectedFileRow(doc);
    return { restored: false, stillOn: now ? rowName(now) : undefined };
  };
  if (switched) {
    o.status?.(`Opening ${bib.path}\u2026`);
    if (!(await openFile(doc, bib, o))) {
      // Overleaf did not finish: no further click (no switch back, no retry).
      const now = selectedFileRow(doc);
      return { status: "open-timeout", restored: false, stillOn: now ? rowName(now) : undefined };
    }
    o.status?.(`Adding to ${bib.path}\u2026`);
  }
  let status: BibResult["status"] = "append-failed";
  const content = doc.querySelector<HTMLElement>(CONTENT_SELECTOR);
  if (content && !canTypeBib(doc)) status = "not-bib";
  else if (content) {
    content.focus();
    pressDocEnd(content, o.mac);
    await frame(doc);
    if (contentText(doc).includes(`{${key},`)) status = "skipped";
    else {
      let end = canTypeBib(doc) && caretAtDocEnd(doc);
      if (!end) {
        placeCaretAtEnd(doc, content);
        await frame(doc);
        end = canTypeBib(doc) && caretAtDocEnd(doc);
      }
      if (!end) status = "end-failed";
      else if (insertAtCursor(doc, "\n\n" + bibtex.trim() + "\n")) {
        await frame(doc);
        if (endHasEntry(doc, key, bibtex)) status = "added";
      }
    }
  }
  return { status, ...(await restore()) };
}
