import * as vscode from "vscode";
import { randomBytes } from "node:crypto";
import type { FindResult } from "@citescout/shared";
import { renderFindHtml } from "./core/render";

export type PanelActionName = "insert" | "reject" | "reuse" | "copybib";
const ACTIONS: readonly unknown[] = ["insert", "reject", "reuse", "copybib"];

/** Resolves true when the action finished and the button should stay disabled. */
export type PanelAction = (action: PanelActionName, slot: string, key: string) => Promise<boolean>;

let current: vscode.WebviewPanel | undefined;
let handler: vscode.Disposable | undefined;

/** Show (or replace the content of) the single review panel. Actions run one at a time. */
export function showPanel(r: FindResult, onAction: PanelAction, done?: ReadonlySet<string>): void {
  if (!current) {
    current = vscode.window.createWebviewPanel(
      "citescout.review", "CiteScout", vscode.ViewColumn.Beside,
      { enableScripts: true, localResourceRoots: [] },
    );
    current.onDidDispose(() => { current = undefined; handler?.dispose(); handler = undefined; });
  }
  const panel = current;
  panel.webview.html = renderFindHtml(r, randomBytes(16).toString("hex"), done);
  panel.reveal(undefined, true);
  handler?.dispose();
  let busy = false;
  handler = panel.webview.onDidReceiveMessage(async (m: unknown) => {
    const msg = m as { action?: unknown; slot?: unknown; key?: unknown };
    if (!(ACTIONS.includes(msg?.action) &&
        typeof msg.slot === "string" && typeof msg.key === "string")) return;
    const { slot, key } = msg as { slot: string; key: string };
    if (busy) {
      void panel.webview.postMessage({ type: "enable", slot, key });
      return;
    }
    busy = true;
    let keep = false;
    try {
      keep = await onAction(msg.action as PanelActionName, slot, key);
    } catch {
      keep = false;
    } finally {
      busy = false;
    }
    if (!keep) void panel.webview.postMessage({ type: "enable", slot, key });
  });
}
