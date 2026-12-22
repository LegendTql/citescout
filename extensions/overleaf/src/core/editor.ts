export function projectIdFromUrl(url: string): string | null {
  const m = /\/project\/([0-9a-f]{24})(?:[/?#]|$)/i.exec(url);
  return m ? m[1]! : null;
}

export function zipUrl(projectId: string): string {
  return `https://www.overleaf.com/project/${projectId}/download/zip`;
}

export function contentOf(node: Node | null): Element | null {
  const el = node && node.nodeType === 1 ? (node as Element) : node?.parentElement ?? null;
  return el?.closest(".cm-content") ?? null;
}

/** Text of `range` (lines joined with \n, nothing trimmed) when it lies inside one
 * `.cm-content`; null otherwise. A triple-click range ends with "\n". */
export function rangeText(range: Range): string | null {
  const parts = lineRanges(range);
  if (!parts) return null;
  // Visual editor: a citation is a widget whose text (the key or a label) is not part of the sentence.
  const visual = contentOf(range.startContainer)?.closest(".cm-editor.ol-cm-parsed") != null;
  return parts.map((r) => (visual ? withoutWidgets(r) : r.toString())).join("\n");
}

const WIDGETS = ".ol-cm-command-cite";

/** The text of `range` without the text of the citation widgets inside it. */
function withoutWidgets(r: Range): string {
  const frag = r.cloneContents();
  frag.querySelectorAll(WIDGETS).forEach((w) => w.remove());
  return frag.textContent ?? "";
}

/** The part of `range` on each `.cm-line` it touches (in order), or null outside one `.cm-content`. */
export function lineRanges(range: Range): Range[] | null {
  const content = contentOf(range.startContainer);
  if (!content || content !== contentOf(range.endContainer)) return null;
  const lines = Array.from(content.querySelectorAll(".cm-line")).filter((l) => range.intersectsNode(l));
  if (lines.length === 0) return null;
  return lines.map((line) => {
    const r = range.cloneRange();
    if (!line.contains(range.startContainer)) r.setStart(line, 0);
    if (!line.contains(range.endContainer)) r.setEnd(line, line.childNodes.length);
    return r;
  });
}

/** Selected text when the whole selection is inside one `.cm-content`; lines joined with \n. */
export function selectedEditorText(doc: Document): string | null {
  const sel = doc.getSelection();
  if (!sel || sel.rangeCount === 0 || sel.isCollapsed) return null;
  const raw = rangeText(sel.getRangeAt(0));
  if (raw === null) return null;
  // A triple-click ends at the start of the next line: drop the resulting trailing newline.
  const text = raw.replace(/\n+$/, "");
  return text.trim() === "" ? null : text;
}

export function insertAtCursor(doc: Document, text: string): boolean {
  const a = doc.activeElement;
  if (!a || !a.classList.contains("cm-content")) return false;
  try {
    return doc.execCommand("insertText", false, text) === true;
  } catch {
    return false;
  }
}

/** The selected file-tree row. Overleaf (overleaf/overleaf `main`, file-tree-item): `li[role=treeitem]`
 * with `aria-selected="true"` and `aria-label="<file name>"`. The older selectors stay as fallbacks. */
export const SELECTED_ROW =
  'li[role="treeitem"][aria-selected="true"], .file-tree [role="treeitem"][aria-selected="true"], .file-tree li.selected';

/** The text shown for a tree row: aria-label, then .item-name, then .entity-name, then its text. */
export function rowName(el: Element): string {
  const n =
    el.getAttribute("aria-label") ?? el.querySelector(".item-name")?.textContent ??
    el.querySelector(".entity-name")?.textContent ?? el.textContent;
  return (n ?? "").trim();
}

/** A row that is a document or file, not a folder: Overleaf marks the row's `div.entity` with
 * `data-file-type` ("folder", "doc", "file"); without the attribute only a name with an extension counts. */
export function isFileRow(el: Element): boolean {
  const type = el.querySelector(".entity")?.getAttribute("data-file-type");
  if (type) return type !== "folder";
  return /\.[A-Za-z0-9]+$/.test(rowName(el));
}

/** The selected file-tree row that is a file (a selected folder is not "the open file"). */
export function selectedFileRow(doc: Document): HTMLElement | null {
  for (const el of Array.from(doc.querySelectorAll<HTMLElement>(SELECTED_ROW))) if (isFileRow(el)) return el;
  return null;
}

export function activeFileName(doc: Document): string | null {
  const el = selectedFileRow(doc);
  return el ? rowName(el) || null : null;
}

const TREEITEM = 'li[role="treeitem"]';

/** The folder row a tree row sits in. Overleaf renders a folder's children in a `ul` that is the folder row's
 * next sibling; a layout with the `ul` inside the folder row is understood too. */
export function parentFolderRow(row: Element): Element | null {
  const ul = row.parentElement?.closest("ul") ?? null;
  if (!ul) return null;
  const prev = ul.previousElementSibling;
  if (prev && prev.matches(TREEITEM)) return prev;
  return ul.parentElement?.closest(TREEITEM) ?? null;
}

/** The path of a tree row in the project: its ancestors' folder names and its own name, joined with "/". */
export function rowPath(row: Element): string {
  const parts = [rowName(row)];
  let cur: Element = row;
  for (let i = 0; i < 64; i++) {
    const f = parentFolderRow(cur);
    if (!f) break;
    parts.unshift(rowName(f));
    cur = f;
  }
  return parts.join("/");
}

/** The open file's path in the project (`ATC26/sections/01_introduction.tex`), from the file tree. */
export function activeFilePath(doc: Document): string | null {
  const el = selectedFileRow(doc);
  return el ? rowPath(el) || null : null;
}

/** Copy of the current selection range, to restore before inserting (the panel steals focus). */
export function saveSelection(doc: Document): Range | null {
  const sel = doc.getSelection();
  return sel && sel.rangeCount > 0 ? sel.getRangeAt(0).cloneRange() : null;
}

/** Re-focus the editor containing `range` and put the selection back (collapsed to its end). */
export function restoreSelection(doc: Document, range: Range): void {
  const content = contentOf(range.endContainer);
  if (content instanceof HTMLElement) content.focus();
  const sel = doc.getSelection();
  if (!sel) return;
  const r = range.cloneRange();
  r.collapse(false);
  sel.removeAllRanges();
  sel.addRange(r);
}

/** Put the caret at the very end of the focused-or-only editor and insert `text` there. */
export function insertAtEnd(doc: Document, text: string): boolean {
  const content = doc.querySelector(".cm-content");
  if (!(content instanceof HTMLElement)) return false;
  content.focus();
  const sel = doc.getSelection();
  if (!sel) return false;
  const r = doc.createRange();
  r.selectNodeContents(content);
  r.collapse(false);
  sel.removeAllRanges();
  sel.addRange(r);
  return insertAtCursor(doc, text);
}
