import { CiteScoutClient } from "@citescout/shared";
import { loadConfig, prefFields } from "./config";
import { zipUrl } from "./core/editor";
import { handle, type Req } from "./core/protocol";
import { createPanelStore, createPrefs, type SessionLike } from "./core/prefs";
import { onToolbarClick } from "./core/toolbar";

const prefs = createPrefs(chrome.storage.local);
// The panel's saved result: session storage (gone when the browser closes); absent in a browser without it.
const panels = createPanelStore(chrome.storage.session as unknown as SessionLike | undefined);
const MENU_ID = "citescout-find";

// The token lives in storage.local: keep content scripts (Overleaf pages) from reading it.
void chrome.storage.local.setAccessLevel?.({ accessLevel: "TRUSTED_CONTEXTS" })?.catch(() => {});

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: MENU_ID,
    title: "CiteScout: find citations",
    contexts: ["selection"],
    documentUrlPatterns: ["https://www.overleaf.com/project/*"],
  });
});

// The toolbar icon toggles the panel on an Overleaf project tab, and opens the options page on any other tab.
chrome.action.onClicked.addListener((tab) => {
  void onToolbarClick(tab, {
    sendMessage: (id, msg) => chrome.tabs.sendMessage(id, msg),
    openOptions: () => { void chrome.runtime.openOptionsPage(); },
  });
});

chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (info.menuItemId !== MENU_ID || tab?.id === undefined) return;
  chrome.tabs.sendMessage(tab.id, { type: "find-selection", text: info.selectionText ?? "" }).catch(() => {});
});

/** The project zip comes from overleaf.com with the user's session cookie, nowhere else. */
async function fetchZip(projectId: string): Promise<ArrayBuffer> {
  const res = await fetch(zipUrl(projectId), { credentials: "include" });
  if (!res.ok) {
    throw new Error(`could not download the project from Overleaf (HTTP ${res.status}); are you logged in?`);
  }
  return res.arrayBuffer();
}

chrome.runtime.onMessage.addListener((msg: Req | { type: "options" }, sender, sendResponse) => {
  if (sender.id !== chrome.runtime.id) return false;
  if (msg.type === "options") {
    void chrome.runtime.openOptionsPage();
    sendResponse({ ok: true, data: null });
    return false;
  }
  // Every message is short (start a job, one poll, one cancel): the content script
  // drives long jobs, so no worker event outlives Chrome's per-event limit.
  void (async () => {
    try {
      const cfg = await loadConfig();
      const client = new CiteScoutClient({ baseUrl: cfg.serverUrl, token: cfg.token });
      sendResponse(await handle(msg, { client, fetchZip, baseUrl: cfg.serverUrl, mode: cfg.mode, preference: prefFields(cfg.prefPreset, cfg.prefOrder), prefs, panels }));
    } catch {
      sendResponse({
        ok: false,
        message: "CiteScout is not configured: open the extension's options and set the server URL and token.",
      });
    }
  })();
  return true; // async response
});
