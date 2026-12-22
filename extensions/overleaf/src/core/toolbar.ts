/** The service worker -> content script message of a toolbar-icon click. */
export const TOGGLE_PANEL = "toggle-panel";

export interface ToolbarDeps {
  sendMessage(tabId: number, msg: { type: string }): Promise<unknown>;
  openOptions(): void;
}

/** Toolbar icon: toggle the panel through the tab's content script; no tab, an error (no content script
 * there) or no answer means this is not a project page: open the options page. */
export async function onToolbarClick(tab: { id?: number } | undefined, d: ToolbarDeps): Promise<void> {
  if (tab?.id === undefined) { d.openOptions(); return; }
  let answer: unknown;
  try {
    answer = await d.sendMessage(tab.id, { type: TOGGLE_PANEL });
  } catch {
    answer = undefined;
  }
  if (!answer) d.openOptions();
}

/** The content script's `chrome.runtime.onMessage` listener: only the extension's own service worker (same id,
 * no `sender.tab`) and only the fixed message types are acted on. */
export function contentListener(
  extensionId: string,
  actions: { toggle(): void; find(text: string): void },
) {
  return (msg: { type?: string; text?: string } | null, sender: { id?: string; tab?: unknown }, respond: (r: unknown) => void): boolean | void => {
    if (sender.id !== extensionId || sender.tab !== undefined || !msg || typeof msg !== "object") return;
    if (msg.type === TOGGLE_PANEL) { actions.toggle(); respond({ ok: true }); return; }
    if (msg.type === "find-selection") actions.find(typeof msg.text === "string" ? msg.text : "");
  };
}
