import { existingKey } from "@citescout/shared";
import type { FindResult, Health, Progress, ScanIssue, ScanResult, Slot } from "@citescout/shared";
import { bibLabels, bibRows, chooseBibFor, keyOfBibtex, topFolder } from "./core/bibfile";
import { renderBibSelector, setInsertsEnabled } from "./core/bibselect";
import { activeFileName, activeFilePath, projectIdFromUrl, selectedEditorText } from "./core/editor";
import { createGate } from "./core/gate";
import { createToasts, type Toasts } from "./core/toasts";
import { iconSvg } from "./core/icon";
import { fabNeeded, watchMenu } from "./core/menu";
import { SentenceTrack } from "./core/place";
import { currentWhere, goInsert, visualMode, type Where } from "./core/goto";
import { CSS } from "./core/styles";
import { createTooltip } from "./core/tooltip";
import { createLauncher } from "./core/launcher";
import { bindEscape, createPanelState } from "./core/panelstate";
import { contentListener } from "./core/toolbar";
import { applyScanLabel } from "./core/scanbutton";
import { runJob } from "./core/jobs";
import type { Req, Res } from "./core/protocol";
import { addExtraButtons, renderEmpty, renderError, renderFind, renderScan, renderScanConfirm, renderTexChooser, revealMore, toggleSuggestions } from "./core/render";
import { friendlyFindError, parseSeveralTex, scanCost } from "./core/text";
import { markDone } from "./core/done";
import { isEditorPath } from "./core/route";
import { applyMarks, createPersister, validSaved, type Marks, type Persister, type SavedPanel } from "./core/persist";

const MAX_CLAIMS = 20;
const MAX_AUDIT = 50;

const host = document.createElement("div");
host.id = "citescout-host";
// Closed in the real build (the page cannot read the panel); open only in the e2e test build.
declare const __CS_E2E__: boolean;
const shadow = host.attachShadow({ mode: typeof __CS_E2E__ !== "undefined" && __CS_E2E__ ? "open" : "closed" });
if (typeof __CS_E2E__ !== "undefined" && __CS_E2E__) host.setAttribute("data-citescout-e2e", "");
const style = document.createElement("style");
style.textContent = CSS;
shadow.append(style);
document.documentElement.append(host);

const tip = createTooltip(shadow, document);

const fab = document.createElement("button");
fab.className = "fab";
fab.textContent = "CiteScout";
fab.hidden = true;
shadow.append(fab);

let panel: HTMLElement | null = null;
/** Bumped when the panel is closed: a job that finishes later belongs to a discarded panel. */
let epoch = 0;
let body: HTMLElement | null = null;
let bibTimer: number | undefined;
let scroll: HTMLElement | null = null;
let toasts: HTMLElement | null = null;
let busy = false;
/** A result block: the find result, or one scan card. Each has its slots, the request they came from and its
 * own placement tracker (the sentence that was sent, which the slots' `span`s refer to, and how it reads now)
 * and where the sentence lives (file path, scroller position or line): Insert goes there first. */
interface Block { requestId: string; slots: Slot[]; track: SentenceTrack; where: Where }
const blocks = new Map<string, Block>();
let scanIssues: ScanIssue[] = [];
/** The path of the file the last scan was of (its cards' sentences live there). */
let scanFile: string | null = null;
/** True while the .bib file is being edited: other panel actions are off. */
let working = false;
/** Insert (cite + .bib edit) runs one at a time; `busy` flips synchronously. */
const gate = createGate((on) => {
  working = on;
  panel?.classList.toggle("working", on);
});
/** The .bib the user picked in this project (only meaningful while the project has several), and the selector. */
let chosen: string | null = null;
/** The top-level folder `chosen` belongs to ("" at the root); the remembered choice is per project and folder. */
let chosenScope = "";
/** The path picked when several project files share the open file's name, per name (this page session). */
const texChoice = new Map<string, string>();
let selHost: HTMLElement | null = null;
let selSig = "";
let findShown = false;
let toastList: Toasts | null = null;
/** `project|file|key` already added (or found) in this page session. */
const bibDone = new Set<string>();
let bibLine: HTMLElement | null = null;

// ---- what survives a page reload (see core/persist.ts) ----
/** What the panel shows: the find result, or a scan (with the find results of its cards), and the markers. */
let shown: "find" | "scan" | null = null;
let findResult: FindResult | null = null;
let scanData: ScanResult | null = null;
const issueFinds = new Map<number, FindResult>();
let marks: Marks = { done: [], rejected: [] };
/** A saved result waiting for the panel to be opened (after a reload). */
let pending: SavedPanel | null = null;
let pers: { id: string; p: Persister } | null = null;
const persister = (): Persister | null => {
  const id = projectIdFromUrl(location.href);
  if (!id) return null;
  if (!pers || pers.id !== id) pers = { id, p: createPersister(send, id) };
  return pers.p;
};
function snapshot(): SavedPanel | null {
  const marksNow = { done: [...marks.done], rejected: [...marks.rejected] };
  const f = blocks.get("find");
  if (shown === "find" && findResult && f) {
    return { v: 1, at: 0, kind: "find", sentence: f.track.sent, where: f.where, result: findResult, marks: marksNow, ...(f.track.cleaned ? { visual: true as const } : {}) };
  }
  if (shown === "scan" && scanData && scanFile) {
    return { v: 1, at: 0, kind: "scan", file: scanFile, result: scanData, finds: Object.fromEntries(issueFinds), marks: marksNow };
  }
  return null;
}
const persist = () => persister()?.schedule(snapshot);
/** A new result replaces what was saved. */
function newResult(kind: "find" | "scan") {
  shown = kind;
  marks = { done: [], rejected: [] };
  issueFinds.clear();
  if (kind === "find") scanData = null; else findResult = null;
}

/** The server job being polled, and whether the user asked to stop it. */
let activeJob: string | null = null;
let cancelRequested = false;

const send = (req: Req | { type: "options" }): Promise<Res> =>
  chrome.runtime.sendMessage(req).catch(() => ({
    ok: false,
    message: "CiteScout: the extension was reloaded; refresh this page.",
  })) as Promise<Res>;

// Keep the editor's focus and selection when a CiteScout control is pressed.
const keepFocus = (e: Event) => e.preventDefault();

/** A message at the bottom of the panel (see core/toasts.ts); errors stay until clicked. */
function toast(msg: string, error = /^could not|^no \.bib|^the editor|failed/i.test(msg)) {
  toastList?.show(msg, error);
}

async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

/** The scan buttons (header and empty state); all follow the open file. */
const scanButtons = new Set<HTMLButtonElement>();

function makeScanButton(): HTMLButtonElement {
  const b = document.createElement("button");
  b.className = "scan";
  b.addEventListener("click", () => void runScan());
  scanButtons.add(b);
  applyScanLabel(b, activeFileName(document), activeFilePath(document));
  return b;
}

/** The panel went away for good (close): drop what belonged to it. */
function destroyPanel() {
  epoch++;
  panel = body = bibLine = scroll = toasts = selHost = toastList = null;
  scanButtons.clear();
  selSig = "";
  findShown = false;
  blocks.clear();
  if (bibTimer !== undefined) clearInterval(bibTimer);
  bibTimer = undefined;
  // Close (×) deletes the saved result too.
  shown = null; findResult = scanData = null; pending = null;
  issueFinds.clear();
  marks = { done: [], rejected: [] };
  persister()?.clear();
}

const launcher = createLauncher(shadow, document, tip, () => state.open());
const state = createPanelState({
  build: buildPanel,
  destroy: destroyPanel,
  launcher: { show: (on) => launcher.setVisible(on), badge: (on) => launcher.setBadge(on) },
});

function headerButton(label: string, text: string, cls: string, onClick: () => void): HTMLButtonElement {
  const b = document.createElement("button");
  b.textContent = text;
  b.className = cls;
  b.dataset.keep = "";
  b.setAttribute("aria-label", label);
  b.addEventListener("click", onClick);
  return b;
}

function buildPanel(): HTMLElement {
  const p = document.createElement("div");
  panel = p;
  p.className = "panel";
  p.addEventListener("mousedown", (e) => {
    if ((e.target as HTMLElement).closest("button")) keepFocus(e);
  });
  bindEscape(p, () => state.minimise());
  const head = document.createElement("header");
  const brand = document.createElement("span");
  brand.className = "brand";
  brand.append(iconSvg(document, 20), "CiteScout");
  const scan = makeScanButton();
  const gear = headerButton("Options", "\u2699", "hbtn", () => { void send({ type: "options" }); });
  const min = headerButton("Minimise", "\u2013", "hbtn", () => state.minimise());
  const x = headerButton("Close", "\u00d7", "x", () => {
    if (busy) cancelRequested = true; // closing the panel gives up the running job
    state.close();
  });
  head.append(brand, scan, gear, min, x);
  scroll = document.createElement("div");
  scroll.className = "scroll";
  body = document.createElement("div");
  body.className = "body";
  scroll.append(body);
  bibLine = document.createElement("div");
  bibLine.className = "bibline";
  bibLine.hidden = true;
  toasts = document.createElement("div");
  toasts.className = "toasts";
  selHost = document.createElement("div");
  selHost.hidden = true;
  toastList = createToasts(toasts, document);
  p.append(head, selHost, bibLine, scroll, toasts);
  p.addEventListener("click", (e) => void onPanelClick(e));
  shadow.append(p);
  setBody(renderEmpty(document));
  if (pending) { const s = pending; pending = null; void restorePanel(s); }
  // Keeps the scan button, and the .bib selector, current.
  bibTimer = window.setInterval(() => { syncBibSelector(); syncScanButton(); }, 500);
  return p;
}

function setBody(el: HTMLElement | string) {
  if (!body) return;
  body.replaceChildren(typeof el === "string" ? Object.assign(document.createElement("p"), { textContent: el }) : el);
}

/** A progress line with a Cancel button; returns the progress reporter. */
function showProgress(label: string): (p: Progress) => void {
  const wrap = document.createElement("div");
  const line = document.createElement("p");
  line.textContent = label;
  const cancel = document.createElement("button");
  cancel.textContent = "Cancel";
  cancel.addEventListener("click", () => {
    cancelRequested = true;
    cancel.disabled = true;
    line.textContent = "Cancelling...";
  });
  wrap.append(line, cancel);
  setBody(wrap);
  return (p) => {
    if (!cancelRequested) line.textContent = `${label} ${p.stage} ${p.done}/${p.total}`;
  };
}

/** Run a find/scan job: the worker only starts it; this page polls it (one short
 * message per second) so no worker event lasts long. */
async function job(start: Req, label: string, onPartial?: (data: unknown) => void): Promise<Res> {
  cancelRequested = false;
  const res = await runJob(send, start, {
    onProgress: showProgress(label),
    cancelled: () => cancelRequested,
    onJob: (id) => { activeJob = id; },
    ...(onPartial ? { onPartial } : {}),
  });
  state.finished(); // a minimised panel shows the badge on the launcher
  return res;
}

/** The `file` field of a find request: the project path the sentence is in (nothing when it is unknown). */
const fileOf = (path: string | null | undefined): { file?: string } => (path ? { file: path } : {});

async function runFind(text: string) {
  if (busy || gate.busy) return;
  busy = true;
  // A block made in the Visual editor remembers it: its text is the rendered one, so it is placed like a scan card.
  const visual = visualMode(document);
  const where = currentWhere(document); // the file and scroll position the sentence is at, before the panel opens
  blocks.clear();
  findShown = false;
  selSig = "";
  selHost?.replaceChildren();
  if (selHost) selHost.hidden = true;
  state.open(); // also restores a minimised panel
  const mine = epoch;
  let early = false; // an early result is on screen (the search agent still refines)
  let finalArrived = false;
  const show = async (found: FindResult, refining: boolean) => {
    if (refining && finalArrived) return;
    await loadChosen();
    if (mine !== epoch || (refining && finalArrived)) return; // never cover the final result
    blocks.set("find", { requestId: found.request_id, slots: found.slots, track: new SentenceTrack(text, visual), where });
    const view = renderFind(document, found);
    view.dataset.block = "find";
    if (refining) view.prepend(refiningBanner(found));
    setBody(view);
    addExtraButtons(document, panel!);
    findResult = found;
    if (!early) newResult("find"); // the final result keeps what was inserted from the early one
    else if (body) applyMarks(document, body, marks);
    persist();
    findShown = true;
    syncBibSelector();
  };
  let res: Res;
  try {
    res = await job(
      { type: "find", sentence: text, projectId: projectIdFromUrl(location.href), ...fileOf(activeFilePath(document)) },
      "Searching...",
      (data) => {
        if (mine !== epoch) return;
        void show(data as FindResult, true).then(() => { early = true; });
      },
    );
  } finally {
    busy = false;
  }
  if (mine !== epoch) return; // the panel was closed meanwhile
  if (!res.ok) {
    if (early) { body?.querySelector(".refining-banner")?.replaceChildren("Deeper search stopped; these are the first results."); return; }
    setBody(renderError(document, friendlyFindError(res.message)));
    return;
  }
  finalArrived = true;
  await show(res.data as FindResult, false);
}

/** "Refining N spots…" with a button that stops the deeper search (the shown results stay). */
function refiningBanner(found: FindResult): HTMLElement {
  const n = found.slots.filter((s) => s.refining).length;
  const box = document.createElement("div");
  box.className = "refining-banner";
  const text = document.createElement("span");
  text.textContent = `Refining ${n} spot${n === 1 ? "" : "s"}: a deeper search is still running; the list updates when it is done.`;
  const stop = document.createElement("button");
  stop.textContent = "Stop refining";
  stop.addEventListener("click", () => { cancelRequested = true; stop.disabled = true; });
  box.append(text, stop);
  return box;
}

/** The .bib the user picked earlier in this project (one `bibprefs` round trip per result). */
async function loadChosen() {
  chosenScope = topFolder(blockPath());
  const prefs = await send({ type: "bibprefs", projectId: projectIdFromUrl(location.href), scope: chosenScope });
  chosen = prefs.ok ? (prefs.data as { remembered: string | null }).remembered : null;
}

/** "Find citations" on a scan card: the same job as the selection button; the result opens inside the card. */
async function runIssueFind(btn: HTMLButtonElement) {
  if (busy || gate.busy || !body) return;
  const index = Number(btn.dataset.issue);
  const issue = scanIssues[index];
  const card = btn.closest<HTMLElement>(".issue");
  const view = body.firstElementChild;
  if (!issue || !card || !view) return;
  busy = true;
  let res: Res;
  try {
    res = await job({ type: "find", sentence: issue.sentence, projectId: projectIdFromUrl(location.href), ...fileOf(scanFile ?? issue.file) }, "Searching...");
  } finally {
    busy = false;
  }
  if (!body) return; // the panel was closed meanwhile
  body.replaceChildren(view); // the scan result comes back, progress line gone
  if (!res.ok) { toast(friendlyFindError(res.message), true); return; }
  const found = res.data as FindResult;
  if (!showIssueFind(card, btn, found, index)) return;
  issueFinds.set(index, found);
  persist();
  await loadChosen();
  findShown = true;
  syncBibSelector();
}

/** A scan card's own find result opens inside the card. */
function showIssueFind(card: HTMLElement, btn: HTMLButtonElement, found: FindResult, index: number): boolean {
  const issue = scanIssues[index];
  if (!issue) return false;
  blocks.set(`issue-${index}`, { requestId: found.request_id, slots: found.slots, track: new SentenceTrack(issue.sentence, true), where: { filePath: scanFile, scrollTop: null, line: issue.line } });
  const box = card.querySelector<HTMLElement>(".suggest");
  if (!box) return false;
  box.replaceChildren(renderFind(document, found));
  box.hidden = false;
  const n = found.slots.reduce((t, sl) => t + sl.candidates.length, 0);
  btn.className = "toggle";
  btn.dataset.action = "toggle";
  btn.dataset.label = n > 0 ? `Show suggestions (${n})` : "Show suggestions";
  btn.textContent = "Hide suggestions";
  btn.setAttribute("aria-expanded", "true");
  addExtraButtons(document, box);
  return true;
}

/** The scan buttons always name the .tex file that is open (the one a click would scan). */
function syncScanButton() {
  const name = activeFileName(document);
  const path = activeFilePath(document);
  scanButtons.forEach((b) => { if (b.isConnected) applyScanLabel(b, name, path); else scanButtons.delete(b); });
}

async function runScan() {
  if (busy || gate.busy) return;
  const projectId = projectIdFromUrl(location.href);
  if (!projectId) { setBody("Open a project first."); return; }
  // Only the .tex file that is open is scanned (the server still reads the whole project as context).
  const name = activeFileName(document);
  if (!name || !name.toLowerCase().endsWith(".tex")) { setBody("Open a .tex file to scan it."); return; }
  const found = activeFilePath(document) ?? name;
  // No folder could be read from the tree: use the path the user picked earlier for this name.
  const path = found === name ? texChoice.get(name) ?? name : found;
  const h = await send({ type: "health" });
  if (!h.ok) { setBody(renderError(document, h.message)); return; }
  if (!body) return;
  const before = Array.from(body.childNodes);
  setBody(renderScanConfirm(
    document,
    { file: name, maxClaims: MAX_CLAIMS, maxAudit: MAX_AUDIT, usd: scanCost(h.data as Health, MAX_CLAIMS, MAX_AUDIT) },
    () => void startScan(projectId, name, path),
    () => body?.replaceChildren(...before),
  ));
}

async function startScan(projectId: string, name: string, file: string) {
  if (busy || gate.busy) return;
  busy = true;
  const mine = epoch;
  let res: Res;
  try {
    res = await job(
      { type: "scan", projectId, maxClaims: MAX_CLAIMS, maxAudit: MAX_AUDIT, only: file },
      `Scanning ${file} (downloads the project from Overleaf, then checks it)...`,
    );
  } finally {
    busy = false;
  }
  if (mine !== epoch) return; // the panel was closed meanwhile
  if (!res.ok) {
    // The server could not tell which of several same-named files is open: let the user say so.
    const paths = parseSeveralTex(res.message, name);
    if (paths && paths.length === 1) { texChoice.set(name, paths[0]!); await startScan(projectId, name, paths[0]!); return; }
    if (paths && paths.length > 1) {
      setBody(renderTexChooser(document, name, paths, (p) => { texChoice.set(name, p); void startScan(projectId, name, p); }));
      return;
    }
    setBody(renderError(document, res.message));
    return;
  }
  const data = res.data as ScanResult;
  showScan(data, file);
  scanData = data;
  newResult("scan");
  persist();
  if (data.issues.some((i) => i.slots.length > 0)) {
    await loadChosen();
    findShown = true;
    syncBibSelector();
  }
}

/** The scan result in the panel: one block per card. */
function showScan(data: ScanResult, file: string) {
  blocks.clear();
  scanIssues = data.issues;
  data.issues.forEach((i, n) => blocks.set(`issue-${n}`, { requestId: data.request_id, slots: i.slots, track: new SentenceTrack(i.sentence, true), where: { filePath: file, scrollTop: null, line: i.line } }));
  scanFile = file;
  const box = document.createElement("div");
  const which = document.createElement("div");
  which.className = "scanned";
  which.textContent = `Scan of ${file}`;
  box.append(which, renderScan(document, data, file));
  setBody(box);
  addExtraButtons(document, panel!);
}

/** After a reload: show the saved result again and re-apply what was inserted / rejected. */
async function restorePanel(s: SavedPanel) {
  const mine = epoch;
  try {
    if (s.kind === "find") {
      blocks.set("find", { requestId: s.result.request_id, slots: s.result.slots, track: new SentenceTrack(s.sentence, s.visual === true), where: s.where });
      const view = renderFind(document, s.result);
      view.dataset.block = "find";
      setBody(view);
      addExtraButtons(document, panel!);
      findResult = s.result;
    } else {
      showScan(s.result, s.file);
      scanData = s.result;
      for (const [k, f] of Object.entries(s.finds)) {
        const card = body?.querySelector<HTMLElement>(`.issue[data-block="issue-${k}"]`);
        const btn = card?.querySelector<HTMLButtonElement>('button[data-action="find-issue"]');
        if (card && btn && showIssueFind(card, btn, f, Number(k))) issueFinds.set(Number(k), f);
      }
    }
  } catch {
    blocks.clear();
    setBody(renderEmpty(document));
    return;
  }
  shown = s.kind;
  marks = { done: [...s.marks.done], rejected: [...s.marks.rejected] };
  if (body) applyMarks(document, body, marks);
  if (s.kind === "find" || s.result.issues.some((i) => i.slots.length > 0)) {
    await loadChosen();
    if (mine !== epoch) return;
    findShown = true;
    syncBibSelector();
  }
}

function setBibLine(text: string) {
  if (!bibLine) return;
  bibLine.hidden = text === "";
  bibLine.replaceChildren(text);
}

/** The file the shown results belong to: its top-level folder decides the .bib (not the file open right now). */
function blockPath(): string | null {
  for (const b of blocks.values()) return b.where.filePath ?? activeFilePath(document);
  return activeFilePath(document);
}

/** The visible .bib selector (several .bib files): shown with a find result; nothing is preselected,
 * Insert waits for the user's pick. One .bib (or none): no selector, nothing to choose. */
function syncBibSelector() {
  if (!panel || !selHost || !findShown) return;
  const rows = bibRows(document);
  const scope = topFolder(blockPath());
  if (scope !== chosenScope) { chosen = null; void loadChosen(); } // another top-level folder: its own remembered choice
  const paths = rows.map((r) => r.path);
  if (chosen && !paths.includes(chosen)) chosen = null; // a stored path missing from the tree is ignored
  const choice = chooseBibFor(rows, blockPath(), chosen);
  const need = choice.kind === "ask";
  const sig = choice.kind === "ask" ? `${choice.paths.join("|")}#${chosen ?? ""}` : "";
  if (sig !== selSig) {
    selSig = sig;
    selHost.hidden = !need;
    selHost.replaceChildren(...(choice.kind === "ask" ? [renderBibSelector(document, choice.paths, chosen, pickBib, bibLabels(rows))] : []));
  }
  setInsertsEnabled(panel, !need);
}

/** An Insert found no .bib chosen: make the selector visible and highlighted, and bring it into view. */
function attendBibSelector() {
  syncBibSelector();
  const box = selHost?.querySelector<HTMLElement>(".bibsel");
  if (!selHost || !box) return;
  selHost.hidden = false;
  box.classList.add("attn", "flash");
  box.scrollIntoView?.({ block: "nearest" });
  setTimeout(() => box.classList.remove("flash"), 1500);
}

function pickBib(path: string) {
  chosen = path;
  const projectId = projectIdFromUrl(location.href);
  if (projectId) void send({ type: "setbib", projectId, name: path, scope: topFolder(blockPath()) });
  syncBibSelector();
}

/** Insert (cite, then the BibTeX unless the project has it): goes to the block's file and sentence first (see
 * core/goto.ts). The gate closes synchronously: a second click while this runs is ignored. */
function insertWithBib(block: Block, span: unknown, key: string, bibtex: string | null, bibKey: string): Promise<"inserted" | "copied" | "already" | false> {
  return gate.run(async () => {
    try {
      return await goInsert(document, {
        track: block.track, span, key, bibtex, bibKey, where: block.where, chosen, projectId: projectIdFromUrl(location.href),
      }, { status: setBibLine, toast, copy, needBib: attendBibSelector }, {
        done: bibDone, mac: /Mac/i.test(navigator.platform),
      });
    } catch (e) {
      // Never silent: whatever went wrong, the user is told (the gate opens again in `finally`).
      toast(`Could not finish the insert: ${e instanceof Error ? e.message : String(e)}`, true);
      return false;
    } finally {
      setBibLine("");
    }
  }).then((v) => (v === "inserted" || v === "copied" || v === "already" ? v : false));
}

async function onPanelClick(e: Event) {
  const b = (e.target as HTMLElement).closest<HTMLButtonElement>("button[data-action]");
  if (!b) return;
  if (b.dataset.action === "more") { revealMore(b); return; }
  if (b.dataset.action === "toggle") { toggleSuggestions(b); return; }
  if (b.dataset.action === "find-issue") { await runIssueFind(b); return; }
  const blockId = b.closest<HTMLElement>("[data-block]")?.dataset.block ?? "";
  const block = blocks.get(blockId);
  if (!block || gate.busy) return;
  const slot = block.slots.find((s) => s.id === b.dataset.slot);
  if (!slot) return;
  if (b.dataset.action === "copybib") {
    const page = slot.page_suggestions?.[Number(b.dataset.key)];
    if (page) toast((await copy(page.bibtex)) ? "BibTeX copied to the clipboard." : "Could not copy the BibTeX.");
    return;
  }
  if (b.dataset.action === "page-insert") {
    const page = slot.page_suggestions?.[Number(b.dataset.key)];
    const key = page ? keyOfBibtex(page.bibtex) : null;
    if (!page) return;
    if (!key) { toast((await copy(page.bibtex)) ? "No key in that BibTeX; copied it to the clipboard." : "Could not copy the BibTeX."); return; }
    await insertWithBib(block, slot.span, key, page.bibtex, key);
    return;
  }
  if (b.dataset.action === "reuse") {
    const key = existingKey(slot);
    if (key && key === b.dataset.key) await insertWithBib(block, slot.span, key, null, key);
    return;
  }
  const cand = slot.candidates.find((c) => c.cite_key === b.dataset.key);
  if (!cand) return;
  const feedback = (action: "insert" | "reject") =>
    void send({
      type: "feedback",
      fb: { request_id: block.requestId, slot_id: slot.id, candidate_key: cand.cite_key, action, client: "overleaf" },
    });
  switch (b.dataset.action) {
    case "reject":
      feedback("reject");
      b.closest<HTMLElement>(".cand")?.remove();
      marks.rejected.push({ block: blockId, slot: slot.id, cand: cand.cite_key });
      persist();
      break;
    case "insert": {
      const key = cand.existing_bib_key ?? cand.cite_key;
      // `existing_bib_key`: the paper's own .bib (the one its main file names) has the paper: nothing to add.
      const needBib = cand.existing_bib_key ? null : cand.bibtex;
      const row = b.closest<HTMLElement>(".cand");
      const how = await insertWithBib(block, slot.span, key, needBib, keyOfBibtex(cand.bibtex) ?? cand.cite_key);
      if (how) {
        feedback("insert");
        markDone(row, document, key, how); // stays as a record, compact, below the open candidates
        marks.done.push({ block: blockId, slot: slot.id, cand: cand.cite_key, key, kind: how });
        persist();
      }
      break;
    }
    case "bibtex":
      toast((await copy(cand.bibtex)) ? "BibTeX copied to the clipboard." : "Could not copy the BibTeX.");
      break;
  }
}

// Fallback pill: only when Overleaf shows no selection menu of its own (the button then lives in that menu).
const FAB_DELAY_MS = 400;
let fabTimer: number | undefined;
function updateFab() {
  const rect = document.getSelection()?.rangeCount ? document.getSelection()!.getRangeAt(0).getBoundingClientRect() : null;
  if (!rect || !fabNeeded(document)) { fab.hidden = true; return; }
  fab.hidden = false;
  fab.style.top = `${Math.max(4, rect.bottom + 6)}px`;
  fab.style.left = `${Math.max(4, Math.min(rect.left, window.innerWidth - 100))}px`;
}
/** The selection must have stayed put for FAB_DELAY_MS before the pill may show. */
function scheduleFab() {
  fab.hidden = true;
  clearTimeout(fabTimer);
  fabTimer = window.setTimeout(updateFab, FAB_DELAY_MS);
}
function findSelection() {
  if (!isEditorPath(location.pathname)) return;
  const text = selectedEditorText(document);
  fab.hidden = true;
  if (text) void runFind(text);
}
fab.addEventListener("mousedown", keepFocus);
fab.addEventListener("click", findSelection);
document.addEventListener("selectionchange", scheduleFab);
// The button in Overleaf's own selection menu (re-added whenever Overleaf re-renders the menu).
watchMenu(document, findSelection, tip);
// Leaving the page gives up the running job: cancel it on the server (best effort).
window.addEventListener("pagehide", () => {
  if (activeJob) void send({ type: "cancel", jobId: activeJob });
});

// Overleaf is a single-page app: when the page stops being the editor (back to the project list), hide everything.
setInterval(() => {
  const on = isEditorPath(location.pathname);
  host.style.display = on ? "" : "none";
  if (!on) fab.hidden = true;
}, 1000);

// After a reload: a saved result of this project is offered through the launcher's badge; the panel stays closed.
{
  const id = projectIdFromUrl(location.href);
  if (id) {
    void send({ type: "panelload", projectId: id }).then((res) => {
      const saved = res.ok ? validSaved(res.data, Date.now()) : null;
      if (!saved || shown || busy || pending) return;
      if (state.state === "closed") { pending = saved; launcher.setBadge(true); }
      else void restorePanel(saved); // opened before the answer came
    });
  }
}

chrome.runtime.onMessage.addListener(contentListener(chrome.runtime.id, {
  toggle: () => state.toggle(),
  find: (msg) => {
    const text = selectedEditorText(document) ?? msg.trim();
    if (text) void runFind(text);
  },
}));
