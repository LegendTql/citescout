import { addToBib, bibRows, canTypeCite, chooseBibFor, frame, openByPath, type BibOpts } from "./bibfile";
import { activeFileName, activeFilePath } from "./editor";
import { SentenceTrack, placeCite, sentenceRendered, type PlaceResult } from "./place";
import { notFoundMessage } from "./text";

/** Where a result block's sentence lives: the project path of the file that was open when the find or scan
 * started, the editor scroller's `scrollTop` then (find blocks) and the issue's line (scan cards). */
export interface Where { filePath: string | null; scrollTop: number | null; line?: number }

/** Where the user is now (what a find remembers). The path falls back to the name. */
export function currentWhere(doc: Document): Where {
  return { filePath: activeFilePath(doc) ?? activeFileName(doc), scrollTop: scrollerOf(doc)?.scrollTop ?? null };
}

export interface InsertJob {
  track: SentenceTrack;
  span: unknown;
  key: string;
  /** The BibTeX to append; null when the project already has the entry. */
  bibtex: string | null;
  bibKey: string;
  where: Where;
  /** The user's remembered .bib (used only when the folder rule does not decide). */
  chosen: string | null;
  projectId: string | null;
}

export interface Ui {
  /** The panel's status line ("" clears it). */
  status(text: string): void;
  toast(msg: string, error?: boolean): void;
  copy(text: string): Promise<boolean>;
  /** The BibTeX could not be added because no .bib is chosen yet: highlight the selector. */
  needBib?(): void;
}

export interface FlowOpts extends BibOpts {
  waitMs?: number;
  /** The whole scroll search stops after this long (default 6 s) or after `maxSteps` sweep steps (400). */
  sweepMs?: number;
  maxSteps?: number;
  /** `project|file|key` already added in this page session. */
  done: Set<string>;
}

/** The editor's scroller: the `.cm-scroller` that contains `.cm-content`. */
export function scrollerOf(doc: Document): HTMLElement | null {
  const el = doc.querySelector(".cm-content")?.closest(".cm-scroller");
  return el instanceof HTMLElement ? el : null;
}

const twoFrames = async (doc: Document) => { await frame(doc); await frame(doc); };

/** CodeMirror follows a plain `scrollTop` assignment on its scroller (it re-renders on the scroll event). */
async function scrollTo(doc: Document, top: number): Promise<boolean> {
  const s = scrollerOf(doc);
  if (!s) return false;
  s.scrollTop = top;
  await twoFrames(doc);
  return true;
}

/** The height of a rendered line with a single visual row (the smallest rendered one); 20 px if unknown. */
function lineHeight(doc: Document): number {
  let h = Infinity;
  doc.querySelectorAll(".cm-content .cm-line").forEach((l) => {
    const v = l.getBoundingClientRect().height;
    if (v > 0 && v < h) h = v;
  });
  return Number.isFinite(h) ? h : 20;
}

/** Make the sentence appear among the rendered lines by scrolling: the remembered position (a scan card:
 * the line estimate), then a sweep from the top in steps of 0.8 x the viewport, the bottom last. */
async function bringIntoView(doc: Document, job: InsertJob, o: FlowOpts): Promise<boolean> {
  const here = () => sentenceRendered(doc, job.track);
  if (here()) return true;
  if (!scrollerOf(doc)) return false;
  const end = Date.now() + (o.sweepMs ?? 6000);
  const at = async (top: number) => (await scrollTo(doc, Math.max(0, top))) && here();
  const first = job.track.cleaned && job.where.line !== undefined
    ? (job.where.line - 1) * lineHeight(doc)
    : job.where.scrollTop;
  if (first !== null && (await at(first))) return true;
  for (let i = 0; i < (o.maxSteps ?? 400) && Date.now() < end; i++) {
    const s = scrollerOf(doc);
    if (!s) return false;
    const step = 0.8 * (s.clientHeight > 0 ? s.clientHeight : 400);
    const bottom = Math.max(0, s.scrollHeight - s.clientHeight);
    const pos = i * step;
    if (await at(Math.min(pos, bottom))) return true;
    if (pos >= bottom) break;
  }
  return false;
}

const openName = (doc: Document) => activeFilePath(doc) ?? activeFileName(doc) ?? "another file";

/** Insert: go to the block's file, bring the sentence into view, place the cite there, then add the BibTeX to
 * the .bib and come back to the sentence. Returns "inserted", "already" (the key is cited there), "copied" (the cite is in the
 * clipboard) or false. Every failure ends with a toast; the status line shows what is being done. */
/** Overleaf's Visual (rich text) editor is on: its CodeMirror root carries `ol-cm-parsed`
 * (seen on overleaf.com, 2026-12-15). */
export function visualMode(doc: Document): boolean {
  return doc.querySelector(".cm-editor.ol-cm-parsed") !== null;
}

export async function goInsert(doc: Document, job: InsertJob, ui: Ui, o: FlowOpts): Promise<"inserted" | "copied" | "already" | false> {
  const cite = `~\\cite{${job.key}}`;
  // Overleaf's Visual editor shows commands as widgets (an existing \\cite is not in the rendered text),
  // so placement by text is not reliable there: type nothing, hand the cite over.
  if (visualMode(doc)) {
    const copied = await ui.copy(cite);
    ui.toast(copied
      ? `Insert works in the Code editor only. Switch from Visual to Code and click Insert again. ${cite} copied.`
      : "Insert works in the Code editor only. Switch from Visual to Code and click Insert again.", true);
    return false;
  }
  const startTop = scrollerOf(doc)?.scrollTop ?? 0;
  const target = job.where.filePath ?? activeFilePath(doc);
  let switched = false;
  if (target && activeFilePath(doc) !== target) {
    ui.status(`Opening ${target}…`);
    const opened = await openByPath(doc, target, { ...o, status: ui.status });
    ui.status("");
    if (opened !== "ok") {
      const copied = await ui.copy(cite);
      const head = opened === "no-row"
        ? `Could not open ${target} (expand its folder in the file tree).`
        : `Overleaf did not finish opening ${target}. Nothing was inserted;`;
      ui.toast(copied
        ? (opened === "no-row" ? `${head} ${cite} copied.` : `${head} ${cite} is in your clipboard.`)
        : `${head} Could not copy either; type ${cite} by hand.`, true);
      return copied ? "copied" : false;
    }
    switched = true;
  }
  ui.status("Looking for the sentence…");
  const seen = await bringIntoView(doc, job, o);
  let r: PlaceResult = "not-found";
  if (seen && canTypeCite(doc, target)) r = await placeCite(doc, job.track, job.span, job.key, { waitMs: o.waitMs });
  ui.status("");
  const where = switched ? ` The editor is on ${openName(doc)}.` : "";
  // Where the user ends up: on the cite; when nothing was placed, where they were (or the top of the new file).
  let returnTop = scrollerOf(doc)?.scrollTop ?? null;
  let result: "inserted" | "copied" | "already" | false;
  if (r === "inserted") { ui.toast(`Inserted ${cite}`); result = "inserted"; }
  else if (r === "already") { ui.toast(`\\cite{${job.key}} is already cited there.`); result = "already"; }
  else if (r === "unverified") {
    ui.toast(`The editor did not show the inserted cite; check the sentence before inserting again.${where}`, true);
    return false;
  } else {
    if (r === "not-found") { returnTop = switched ? 0 : startTop; await scrollTo(doc, returnTop); }
    const copied = await ui.copy(cite);
    if (r === "not-found") ui.toast(notFoundMessage(cite, copied, job.where.line) + where, true);
    else ui.toast((copied ? `Could not insert into the editor. ${cite} copied.` : `Could not insert into the editor. Could not copy either; type ${cite} by hand.`) + where, true);
    result = copied ? "copied" : false;
    if (!copied) return false;
  }
  // Also when the cite was only copied: the user has it in the clipboard, the entry still goes to the .bib.
  if (job.bibtex) await addBib(doc, job, ui, o, returnTop);
  else if (result !== "already") ui.toast(`\\cite{${job.key}} is already in this paper's .bib; no entry was added.`);
  return result;
}

/** Add the BibTeX entry to the .bib file (not when the key is already there), then come back: the file of the
 * block is open again and the scroller is where the sentence was. */
async function addBib(doc: Document, job: InsertJob, ui: Ui, o: FlowOpts, returnTop: number | null): Promise<void> {
  const bibtex = job.bibtex!;
  const keep = async (why: string) => {
    const ok = await ui.copy(bibtex);
    ui.toast(`${why} ${ok ? "BibTeX copied to the clipboard." : "Could not copy the BibTeX either."}`);
  };
  /** "... in your clipboard." (the sentence ends with "is"): copied first. */
  const keepText = async (head: string) => {
    const ok = await ui.copy(bibtex);
    ui.toast(ok ? `${head} in your clipboard.` : `${head.replace(/ the BibTeX is$/, "")} Could not copy the BibTeX either.`, true);
  };
  const rows = bibRows(doc);
  if (rows.length === 0) { await keep("No .bib file was found in the file tree (if it is inside a collapsed folder, expand that folder)."); return; }
  const origName = activeFileName(doc);
  if (!origName) { await keep("Could not tell which file is open."); return; }
  // The block's folder decides, not whichever file happens to be open.
  const choice = chooseBibFor(rows, job.where.filePath ?? activeFilePath(doc), job.chosen);
  if (choice.kind !== "use") {
    // The selector is highlighted; the entry waits in the clipboard until a .bib is chosen.
    ui.needBib?.();
    const ok = await ui.copy(bibtex);
    ui.toast(ok ? "Choose a .bib file to add the entry; the BibTeX is in your clipboard."
      : "Choose a .bib file to add the entry. Could not copy the BibTeX either.", true);
    return;
  }
  const name = choice.path;
  const id = `${job.projectId}|${name}|${job.bibKey}`;
  if (o.done.has(id)) { ui.toast(`${job.bibKey} was already added to ${name}.`); return; }
  const res = await addToBib(doc, name, job.bibKey, bibtex, { ...o, status: ui.status });
  ui.status("");
  if (res.status === "open-timeout") {
    // Nothing more is clicked: the user decides what to do.
    await keepText(`Overleaf did not finish opening ${name}. Nothing was added to it; the BibTeX is`);
    return;
  }
  if (res.status === "added" || res.status === "skipped") {
    o.done.add(id);
    ui.toast(res.status === "added" ? `BibTeX added to ${name}.` : `${job.bibKey} was already in ${name}.`);
  } else if (res.status === "not-bib") {
    await keepText(`${name} does not look like a .bib file right now; nothing was added. The BibTeX is`);
  } else {
    await keep(
      res.status === "open-failed" ? `Could not open ${name}.`
        : res.status === "end-failed" ? `Could not reach the end of ${name}.`
        : `Could not add to ${name}.`,
    );
  }
  if (res.restored) { if (returnTop !== null && res.status !== "open-failed") await scrollTo(doc, returnTop); }
  else if (res.status === "added" || res.status === "skipped") {
    ui.toast(`The entry was added to ${name}. Overleaf is still on ${name}; click ${origName} in the file tree to go back.`);
  } else ui.toast(`The editor is still on ${res.stillOn ?? openName(doc)}. Click ${origName} in the file tree to go back.`);
}
