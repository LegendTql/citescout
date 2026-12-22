import { DEFAULT_MODE, modeField, preferencesField, resolveMode, type Mode } from "./mode";
import * as vscode from "vscode";
import { spawn } from "node:child_process";
import { webcrypto } from "node:crypto";
import { closeSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { homedir } from "node:os";
import {
  CiteScoutClient, ServerDown, existingKey, type FindResult, type Health, type ProjectInfo, type ScanIssue,
} from "@citescout/shared";
import { sentenceAt, citeEdit, bibFiles, appendBib } from "./core/latex";
import { toDiagnostics } from "./core/diagnostics";
import { messageForError } from "./core/messages";
import { collectProject, relativeIn } from "./project";
import { connect, ensureServer, openServeLog, serveLogPath, tokenFilePath } from "./server";
import { DocIndex, citePosition, locate } from "./core/locate";
import { ChangeLog, RangeTracker, type Span } from "./core/ranges";
import { issueCode, parseIssueCode } from "./core/issues";
import { showPanel, type PanelActionName } from "./panel";

const TOKEN_KEY = "citescout.token";
const LATEX = [{ language: "latex" }, { language: "tex" }];

let secrets: vscode.SecretStorage;
let diagnostics: vscode.DiagnosticCollection;
/** Issues of the last scan, by index in ScanResult.issues (carried in Diagnostic.code). */
let lastScan: { requestId: string; folder: vscode.Uri; issues: ScanIssue[]; refs: SentenceRef[] } | undefined;

/** A sentence's source range, tracked through every edit (exact anchor). */
interface SentenceRef {
  /** RangeTracker id; undefined when the sentence could not be anchored. */
  id?: number;
  /** The anchor came from a fuzzy match: tell the user to check the result. */
  approx?: boolean;
}
const tracker = new RangeTracker();
/** Change logs of requests in flight (snapshot offsets are mapped through them at the end). */
const logs = new Set<ChangeLog>();
/** The find target shown in the panel (its range is released when the panel shows another). */
let panelFindRef: SentenceRef | undefined;

function releaseRef(ref: SentenceRef | undefined): void {
  if (ref?.id !== undefined) tracker.release(ref.id);
  if (ref) ref.id = undefined;
}

const cfg = () => vscode.workspace.getConfiguration("citescout");
const mode = (): Mode => resolveMode(cfg().get<string>("mode", DEFAULT_MODE));
const preferences = () =>
  preferencesField(cfg().get<string>("preferencePreset", "server"), cfg().get<string[]>("preferenceOrder", []));
const serverUrl = () => cfg().get<string>("serverUrl", "http://127.0.0.1:47321");

async function readToken(): Promise<string> {
  const stored = await secrets.get(TOKEN_KEY);
  if (stored) return stored.trim();
  try {
    return (await readFile(tokenFilePath(homedir()), "utf8")).trim();
  } catch {
    return "";
  }
}

const newClient = (token: string) =>
  new CiteScoutClient({
    baseUrl: serverUrl(), token, crypto: webcrypto as unknown as Pick<Crypto, "getRandomValues" | "subtle">,
  });

const logPath = () => serveLogPath(homedir(), process.env);

/** True while an auto-started server process is alive (no second spawn meanwhile). */
let spawned = false;

/** Make sure a server answers, then build the client. The token is read only now: on a
 * first run the server started here has just created the token file. */
async function connectClient(): Promise<CiteScoutClient> {
  return connect(
    () =>
      ensureServer(newClient(""), {
        autoStart: cfg().get<boolean>("autoStart", true) && !spawned,
        command: cfg().get<string>("serveCommand", "citescout serve"),
        serverUrl: serverUrl(),
        waitMs: 60000,
        stopped: () => !spawned,
        spawn: (cmd, args) => {
          // The server's output (startup errors such as a missing API key) goes to a log.
          const log = openServeLog(logPath());
          let child;
          try {
            child = spawn(cmd, args, { detached: true, stdio: ["ignore", log, log], windowsHide: true });
          } finally {
            closeSync(log);
          }
          spawned = true;
          child.on("exit", () => { spawned = false; });
          child.on("error", (err) => {
            spawned = false;
            void vscode.window.showErrorMessage(
              `CiteScout: could not start \`${cmd}\` (${err.message}). Install it, fix the 'citescout.serveCommand' setting, or run \`citescout serve\` yourself.`,
            );
          });
          child.unref();
        },
      }),
    async () => newClient(await readToken()),
  );
}

const isAbort = (e: unknown) => e instanceof Error && e.name === "AbortError";
async function fail(e: unknown): Promise<void> {
  if (isAbort(e)) return;
  let msg = messageForError(e, serverUrl());
  if (e instanceof ServerDown && cfg().get<boolean>("autoStart", true)) {
    msg += ` If it was started automatically, see ${logPath()}.`;
  }
  void vscode.window.showErrorMessage(msg);
}

/** The project is the workspace folder containing `uri` (first folder if none does). */
function projectFolder(uri?: vscode.Uri): vscode.WorkspaceFolder | undefined {
  return (uri && vscode.workspace.getWorkspaceFolder(uri)) ?? vscode.workspace.workspaceFolders?.[0];
}

/** Text and relative path of the open buffers inside `folder` (saved or not). */
async function gatherProject(folder: vscode.WorkspaceFolder, active: vscode.TextDocument | undefined) {
  const found = await vscode.workspace.findFiles(
    new vscode.RelativePattern(folder, "**/*.{tex,bib,bbl}"), "**/{node_modules,.*}/**", 600,
  );
  const open = new Map<string, vscode.TextDocument>();
  for (const d of vscode.workspace.textDocuments) {
    if (d.uri.scheme !== "file" || d.isClosed || !/\.(tex|bib|bbl)$/i.test(d.uri.path)) continue;
    if (relativeIn(folder.uri.path, d.uri.path) === null) continue;
    open.set(d.uri.toString(), d);
  }
  const all = new Map<string, vscode.Uri>();
  for (const u of found) all.set(u.toString(), u);
  for (const [k, d] of open) all.set(k, d.uri);
  const files: { path: string; text: string }[] = [];
  /** Per uploaded path: the document key and its version when read (0 = read from disk). */
  const meta = new Map<string, { key: string; version: number }>();
  for (const [k, uri] of all) {
    const path = relativeIn(folder.uri.path, uri.path);
    if (path === null) continue;
    const od = open.get(k);
    let text = od?.getText();
    let version = od?.version ?? 0;
    if (text === undefined) {
      version = 0;
      try {
        text = Buffer.from(await vscode.workspace.fs.readFile(uri)).toString("utf8");
      } catch { continue; }
    }
    files.push({ path, text });
    meta.set(path, { key: k, version });
  }
  const activePath = active ? relativeIn(folder.uri.path, active.uri.path) : null;
  if (files.length > 500) {
    void vscode.window.showWarningMessage("CiteScout: more than 500 LaTeX files; only the first 500 are used.");
  }
  return { files, meta, body: collectProject(files, activePath) };
}

async function upload(
  client: CiteScoutClient, folder: vscode.WorkspaceFolder, active: vscode.TextDocument | undefined,
): Promise<{ info: ProjectInfo; files: Map<string, string>; meta: Map<string, { key: string; version: number }> }> {
  const { files, meta, body } = await gatherProject(folder, active);
  const info = await client.uploadProject(body, body.main ?? undefined);
  return { info, files: new Map(files.map((f) => [f.path, f.text])), meta };
}

interface Target {
  folder: vscode.Uri;
  uri: vscode.Uri;
  /** The text the find ran on (source text, or the scanner's cleaned sentence). */
  sentence: string;
  /** Its tracked source range (shared with lastScan for scan issues). */
  ref: SentenceRef;
  /** Last-resort hint when the range is gone (offset for find, line for scan issues). */
  hint: { offset?: number; line?: number };
  info: ProjectInfo;
  files: Map<string, string>;
}

async function pickBib(t: Target): Promise<vscode.Uri | undefined> {
  const mainRel = t.info.main ?? "";
  const dir = mainRel.includes("/") ? mainRel.slice(0, mainRel.lastIndexOf("/") + 1) : "";
  let names = bibFiles(t.files.get(mainRel) ?? "").map((b) => dir + b);
  if (names.length === 0) names = [...t.info.bib_files];
  names = [...new Set(names)];
  if (names.length === 0) return undefined;
  let chosen = names[0]!;
  if (names.length > 1) {
    const pick = await vscode.window.showQuickPick(names, { placeHolder: "Append the BibTeX entry to which .bib file?" });
    if (!pick) throw new vscode.CancellationError();
    chosen = pick;
  }
  return vscode.Uri.joinPath(t.folder, chosen);
}

/** Returns true when the click was fully handled (button stays disabled). */
async function handleAction(
  client: CiteScoutClient, r: Pick<FindResult, "request_id" | "slots">, t: Target,
  action: PanelActionName, slotId: string, key: string,
): Promise<boolean> {
  const slot = r.slots.find((s) => s.id === slotId);
  if (!slot) return false;
  if (action === "copybib") {
    const page = slot.page_suggestions?.[Number(key)];
    if (!page) return false;
    await vscode.env.clipboard.writeText(page.bibtex);
    void vscode.window.showInformationMessage("CiteScout: BibTeX copied to the clipboard.");
    return false; // the button stays usable
  }
  // A `reuse_existing` slot inserts the author's own key: no candidate, never any BibTeX.
  const reuseKey = action === "reuse" ? existingKey(slot) : null;
  if (action === "reuse" && (!reuseKey || reuseKey !== key)) return false;
  const cand = action === "reuse"
    ? undefined
    : slot.candidates.find((c) => c.cite_key === key);
  if (action !== "reuse" && !cand) return false;
  const feedback = (a: "insert" | "reject") =>
    cand
      ? client.feedback({
        request_id: r.request_id, slot_id: slot.id, candidate_key: cand.cite_key,
        action: a, client: "vscode",
      }).catch(() => { /* feedback is best effort */ })
      : Promise.resolve();

  if (action === "reject" && cand) {
    await feedback("reject");
    return true;
  }
  try {
    // Everything that awaits comes first; the edit is computed from live text afterwards.
    const doc = await vscode.workspace.openTextDocument(t.uri);
    let bibUri: vscode.Uri | undefined;
    let bibDoc: vscode.TextDocument | undefined;
    if (cand && !cand.existing_bib_key) {
      bibUri = await pickBib(t);
      if (bibUri) {
        try { bibDoc = await vscode.workspace.openTextDocument(bibUri); } catch { /* new file */ }
      }
    }
    // ---- no awaits from here to applyEdit ----
    const text = doc.getText();
    const docKey = t.uri.toString();
    const tracked = t.ref.id !== undefined ? tracker.get(t.ref.id, text) : null;
    const last = t.ref.id !== undefined ? tracker.last(t.ref.id) : undefined;
    const pos = citePosition(text, t.sentence, tracked, last ? { offset: last.start } : t.hint);
    if (!pos) {
      void vscode.window.showWarningMessage("CiteScout: the sentence is no longer in the document — run Find citations again.");
      return false;
    }
    const approx = pos.approx || t.ref.approx === true;
    if (pos.approx) {
      // Re-anchored by a fuzzy match: track that range from now on.
      if (t.ref.id !== undefined) tracker.release(t.ref.id);
      t.ref.id = tracker.add(docKey, pos.span);
    }
    const insertKey = reuseKey ?? cand!.existing_bib_key ?? cand!.cite_key;
    const edit = new vscode.WorkspaceEdit();
    const ce = citeEdit(text, pos.at, insertKey);
    let clipboard: string | undefined;
    if (ce) {
      edit.replace(t.uri, new vscode.Range(doc.positionAt(ce.start), doc.positionAt(ce.end)), ce.newText);
    }
    let note = ce ? "" : "Key already cited there.";
    if (cand && !cand.existing_bib_key) {
      if (bibUri) {
        const bibText = bibDoc?.getText() ?? "";
        const next = appendBib(bibText, cand.bibtex);
        if (next !== null) {
          const keep = bibText.trimEnd().length;
          if (!bibDoc) {
            edit.createFile(bibUri, { ignoreIfExists: true });
            edit.insert(bibUri, new vscode.Position(0, 0), next);
          } else {
            // Only the trailing whitespace is replaced: the entry is added at the end.
            edit.replace(
              bibUri,
              new vscode.Range(bibDoc.positionAt(keep), bibDoc.positionAt(bibText.length)),
              next.slice(keep),
            );
          }
        }
      } else {
        clipboard = cand.bibtex;
        note = "No .bib file found; BibTeX copied to clipboard.";
      }
    }
    // A cite added at the very end of the range (no terminal punctuation) belongs to it.
    if (ce) tracker.expectInsert(docKey, ce.start);
    if (!(await vscode.workspace.applyEdit(edit))) {
      tracker.cancelExpect(docKey);
      void vscode.window.showErrorMessage("CiteScout: could not apply the edit.");
      return false;
    }
    if (clipboard !== undefined) await vscode.env.clipboard.writeText(clipboard);
    await feedback("insert");
    if (note) void vscode.window.showInformationMessage(`CiteScout: ${note}`);
    if (approx && ce) {
      t.ref.approx = false;
      const at = ce.start;
      void vscode.window.showWarningMessage(
        "CiteScout: approximate position — check the result.", "Show",
      ).then(async (choice) => {
        if (choice !== "Show") return;
        const d = await vscode.workspace.openTextDocument(t.uri);
        const r = t.ref.id !== undefined ? tracker.get(t.ref.id) : null;
        const sel = r ? new vscode.Range(d.positionAt(r.start), d.positionAt(r.end)) : new vscode.Range(d.positionAt(at), d.positionAt(at));
        await vscode.window.showTextDocument(d, { selection: sel });
      });
    }
    return true;
  } catch (e) {
    if (!(e instanceof vscode.CancellationError)) await fail(e);
    return false;
  }
}

function withProgress<T>(
  title: string, fn: (report: (p: { stage: string; done: number; total: number }) => void, signal: AbortSignal) => Promise<T>,
): Thenable<T> {
  return vscode.window.withProgress(
    { location: vscode.ProgressLocation.Notification, title, cancellable: true },
    (progress, token) => {
      const ctl = new AbortController();
      token.onCancellationRequested(() => ctl.abort());
      let last = 0;
      return fn((p) => {
        const pct = p.total > 0 ? Math.round((100 * p.done) / p.total) : 0;
        progress.report({ message: p.stage, increment: Math.max(0, pct - last) });
        last = Math.max(last, pct);
      }, ctl.signal);
    },
  );
}

async function findCommand(): Promise<void> {
  const ed = vscode.window.activeTextEditor;
  if (!ed) return void vscode.window.showInformationMessage("CiteScout: open a LaTeX file first.");
  const doc = ed.document;
  const folder = projectFolder(doc.uri);
  if (!folder) return void vscode.window.showInformationMessage("CiteScout: open the LaTeX project as a workspace folder first.");
  let sentence: string;
  let span: Span;
  if (!ed.selection.isEmpty) {
    sentence = doc.getText(ed.selection);
    span = { start: doc.offsetAt(ed.selection.start), end: doc.offsetAt(ed.selection.end) };
  } else {
    const s = sentenceAt(doc.getText(), doc.offsetAt(ed.selection.active));
    sentence = s.text;
    span = { start: s.start, end: s.end };
  }
  if (sentence.trim() === "") {
    return void vscode.window.showInformationMessage(
      "CiteScout: no sentence at the cursor — select the text to cite.",
    );
  }
  // Anchor the sentence now; the range follows every edit made while the find runs.
  const ref: SentenceRef = { id: tracker.add(doc.uri.toString(), span) };
  let shown = false;
  try {
    await withProgress("CiteScout: finding citations", async (report, signal) => {
      const client = await connectClient();
      const { info, files } = await upload(client, folder, doc);
      const t: Target = { folder: folder.uri, uri: doc.uri, sentence, ref, hint: { offset: span.start }, info, files };
      // buttons used in this find stay used when the early result is replaced by the final one
      const done = new Set<string>();
      const show = (res: FindResult) => {
        if (!shown) showTarget(ref, true);
        showPanel(res, async (a, s, k) => {
          const keep = await handleAction(client, res, t, a, s, k);
          if (keep) done.add(`${s}|${k}`);
          return keep;
        }, done);
        shown = true;
      };
      const r = await client.find(
        {
          sentence, project_id: info.project_id, k: 5, ...modeField(mode()), ...preferences(),
          paper: `vscode:${folder.uri.fsPath}`, // the paper's session
        }, report, signal,
        (early) => show(early),
      );
      show(r);
    });
  } catch (e) {
    await fail(e);
  } finally {
    if (!shown) releaseRef(ref);
  }
}

/** The panel now shows `ref`: release the previous find's range (scan ranges belong to lastScan). */
function showTarget(ref: SentenceRef, isFind: boolean): void {
  if (panelFindRef && panelFindRef !== ref) releaseRef(panelFindRef);
  panelFindRef = isFind ? ref : undefined;
}

/** Anchor each missing-citation sentence once, on the snapshot that was uploaded for its file. */
function anchorIssues(
  issues: ScanIssue[], files: Map<string, string>, meta: Map<string, { key: string; version: number }>,
  log: ChangeLog,
): SentenceRef[] {
  const indexes = new Map<string, DocIndex>();
  return issues.map((issue) => {
    if (issue.kind !== "missing_citation") return {};
    const text = files.get(issue.file);
    const m = meta.get(issue.file);
    if (text === undefined || !m) return {};
    let idx = indexes.get(issue.file);
    if (!idx) indexes.set(issue.file, idx = new DocIndex(text));
    const r = locate(idx, issue.sentence, { line: issue.line - 1 }, { maxLineDist: 3, fuzzy: true });
    if (!r) return {};
    const now = log.map(m.key, m.version, r);
    return now ? { id: tracker.add(m.key, now), approx: r.approx } : {};
  });
}

async function scanCommand(): Promise<void> {
  const active = vscode.window.activeTextEditor?.document;
  const folder = projectFolder(active?.uri);
  if (!folder) return void vscode.window.showInformationMessage("CiteScout: open a LaTeX project folder first.");
  const maxClaims = cfg().get<number>("maxClaims", 20);
  const maxAudit = cfg().get<number>("maxAudit", 50);
  try {
    const client = await withProgress("CiteScout: preparing scan", async () => connectClient());
    // Prices only; no token or file is sent before the dialog. The identity is checked
    // again after it (the user may take any time to answer), right before the upload.
    const h: Health = await client.health();
    // Not an upper bound: claim detection and real token use vary (docs/interfaces.md).
    const usd = maxClaims * h.per_claim_usd + maxAudit * h.per_audit_usd;
    const ok = await vscode.window.showWarningMessage(
      `Scan up to ${maxClaims} claims and ${maxAudit} citation checks (about $${usd.toFixed(2)})`,
      { modal: true }, "Scan",
    );
    if (ok !== "Scan") return;
    await client.health(); // fresh identity check, after the dialog and before the upload
    // Record edits from before the snapshot is read until the sentences are anchored.
    const log = new ChangeLog();
    logs.add(log);
    let result;
    let refs: SentenceRef[];
    try {
      let snap: Awaited<ReturnType<typeof upload>> | undefined;
      result = await withProgress("CiteScout: scanning", async (report, signal) => {
        snap = await upload(client, folder, active);
        return client.scan(
          { project_id: snap.info.project_id, max_claims: maxClaims, max_audit: maxAudit, ...modeField(mode()), ...preferences(),
            paper: `vscode:${folder.uri.fsPath}` },
          report, signal,
        );
      });
      refs = anchorIssues(result.issues, snap!.files, snap!.meta, log);
    } finally {
      logs.delete(log);
    }
    diagnostics.clear();
    for (const ref of lastScan?.refs ?? []) releaseRef(ref);
    lastScan = { requestId: result.request_id, folder: folder.uri, issues: result.issues, refs };
    const byFile = new Map<string, vscode.Diagnostic[]>();
    toDiagnostics(result).forEach((d, i) => {
      const uri = vscode.Uri.joinPath(folder.uri, d.file);
      const range = new vscode.Range(d.line, 0, d.line, Number.MAX_SAFE_INTEGER);
      const diag = new vscode.Diagnostic(range, d.message, {
        error: vscode.DiagnosticSeverity.Error, warning: vscode.DiagnosticSeverity.Warning,
        information: vscode.DiagnosticSeverity.Information, hint: vscode.DiagnosticSeverity.Hint,
      }[d.severity]);
      diag.code = issueCode(d.code, i);
      diag.source = "CiteScout";
      const list = byFile.get(uri.toString()) ?? [];
      list.push(diag);
      byFile.set(uri.toString(), list);
    });
    for (const [u, list] of byFile) diagnostics.set(vscode.Uri.parse(u), list);
    void vscode.window.showInformationMessage(`CiteScout: scan finished, ${result.issues.length} issue(s).`);
  } catch (e) {
    await fail(e);
  }
}

async function showIssue(uri: vscode.Uri, index: number): Promise<void> {
  const scan = lastScan;
  const issue = scan?.issues[index];
  if (!scan || !issue) return;
  try {
    const doc = await vscode.workspace.openTextDocument(uri);
    const hint = { line: Math.min(Math.max(0, issue.line - 1), doc.lineCount - 1) };
    const ref = scan.refs[index] ?? {};
    const text = doc.getText();
    const tracked = ref.id !== undefined ? tracker.get(ref.id, text) : null;
    const last = ref.id !== undefined ? tracker.last(ref.id) : undefined;
    if (!citePosition(text, issue.sentence, tracked, last ? { offset: last.start } : hint)) {
      void vscode.window.showWarningMessage("CiteScout: that sentence is no longer in the document — scan again.");
      return;
    }
    const folder = projectFolder(uri);
    if (!folder) return;
    const { client, info, files } = await withProgress("CiteScout: preparing", async () => {
      const client = await connectClient();
      return { client, ...(await upload(client, folder, doc)) };
    });
    const r = { request_id: scan.requestId, slots: issue.slots };
    const t: Target = { folder: scan.folder, uri, sentence: issue.sentence, ref, hint, info, files };
    showTarget(ref, false);
    showPanel(
      { schema_version: "1", request_id: scan.requestId, sentence: issue.sentence, slots: issue.slots } as unknown as FindResult,
      (a, s, k) => handleAction(client, r, t, a, s, k),
    );
  } catch (e) {
    await fail(e);
  }
}

export function activate(ctx: vscode.ExtensionContext): void {
  secrets = ctx.secrets;
  diagnostics = vscode.languages.createDiagnosticCollection("citescout");
  ctx.subscriptions.push(
    vscode.workspace.onDidChangeTextDocument((e) => {
      if (e.contentChanges.length === 0) return;
      const key = e.document.uri.toString();
      const changes = e.contentChanges.map((c) => ({ rangeOffset: c.rangeOffset, rangeLength: c.rangeLength, text: c.text }));
      tracker.apply(key, changes);
      for (const log of logs) log.record(key, e.document.version, changes);
    }),
    vscode.workspace.onDidCloseTextDocument((d) => {
      const key = d.uri.toString();
      for (const log of logs) log.lose(key);
      // Closed without saving, it reopens with the disk text: its ranges are re-checked then.
      let text: string | undefined;
      try { text = d.getText(); } catch { text = undefined; }
      tracker.closed(key, text);
    }),
    vscode.workspace.onDidOpenTextDocument((d) => tracker.opened(d.uri.toString(), d.getText())),
    diagnostics,
    vscode.commands.registerCommand("citescout.find", findCommand),
    vscode.commands.registerCommand("citescout.scan", scanCommand),
    vscode.commands.registerCommand("citescout.showIssue", showIssue),
    vscode.commands.registerCommand("citescout.setToken", async () => {
      const t = await vscode.window.showInputBox({
        prompt: "CiteScout server token (from `citescout serve --show-token`)",
        password: true, ignoreFocusOut: true,
      });
      if (t === undefined) return;
      if (t.trim() === "") await secrets.delete(TOKEN_KEY);
      else await secrets.store(TOKEN_KEY, t.trim());
      void vscode.window.showInformationMessage("CiteScout: token saved.");
    }),
    vscode.languages.registerCodeActionsProvider(LATEX, {
      provideCodeActions(doc, _range, context) {
        const out: vscode.CodeAction[] = [];
        for (const d of context.diagnostics) {
          const code = parseIssueCode(d.code);
          if (d.source !== "CiteScout" || code?.kind !== "missing_citation") continue;
          const a = new vscode.CodeAction("CiteScout: find citations for this sentence", vscode.CodeActionKind.QuickFix);
          a.diagnostics = [d];
          a.command = { command: "citescout.showIssue", title: a.title, arguments: [doc.uri, code.index] };
          out.push(a);
        }
        return out;
      },
    }, { providedCodeActionKinds: [vscode.CodeActionKind.QuickFix] }),
  );
}

export function deactivate(): void {}
