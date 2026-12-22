import type { Health } from "@citescout/shared";
import {
  CRITERIA, CRITERION_LABELS, DEFAULT_SERVER, type Criterion, type Mode, loadConfig, normalizeMode,
  normalizePreset, validServerUrl,
} from "./config";

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;

function show(kind: "ok" | "err", text: string) {
  const box = $("status");
  box.hidden = false;
  box.className = kind;
  box.textContent = text;
}

async function init() {
  const cfg = await loadConfig();
  $<HTMLInputElement>("server").value = cfg.serverUrl;
  $<HTMLInputElement>("token").value = cfg.token;
  $<HTMLSelectElement>("mode").value = cfg.mode;
  $<HTMLSelectElement>("prefPreset").value = cfg.prefPreset;
  // checked criteria in the saved order, then the unchecked ones
  rows = [
    ...cfg.prefOrder.map((c) => ({ c, on: true })),
    ...CRITERIA.filter((c) => !cfg.prefOrder.includes(c)).map((c) => ({ c, on: false })),
  ];
  renderOrder();
}

/** The custom order: every criterion, checked ones count, top first. */
let rows: { c: Criterion; on: boolean }[] = [];

/** Swap row `i` with row `j` (both in range) and redraw. */
function move(i: number, j: number) {
  const a = rows[i], b = rows[j];
  if (!a || !b) return;
  rows[i] = b;
  rows[j] = a;
  renderOrder();
}

function renderOrder() {
  const list = $<HTMLOListElement>("prefOrder");
  list.hidden = $<HTMLSelectElement>("prefPreset").value !== "custom";
  list.replaceChildren();
  let rank = 0;
  rows.forEach((r, i) => {
    const li = document.createElement("li");
    li.className = r.on ? "" : "off";
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = r.on;
    box.setAttribute("aria-label", `Use: ${CRITERION_LABELS[r.c]}`);
    box.addEventListener("change", () => { r.on = box.checked; renderOrder(); });
    const num = document.createElement("span");
    num.className = "rank";
    num.textContent = r.on ? `${++rank}.` : "";
    const name = document.createElement("span");
    name.className = "name";
    name.textContent = CRITERION_LABELS[r.c];
    const up = document.createElement("button");
    up.type = "button"; up.textContent = "↑"; up.disabled = i === 0;
    up.setAttribute("aria-label", `Move up: ${CRITERION_LABELS[r.c]}`);
    up.addEventListener("click", () => { move(i, i - 1); });
    const down = document.createElement("button");
    down.type = "button"; down.textContent = "↓"; down.disabled = i === rows.length - 1;
    down.setAttribute("aria-label", `Move down: ${CRITERION_LABELS[r.c]}`);
    down.addEventListener("click", () => { move(i, i + 1); });
    li.append(box, num, name, up, down);
    list.append(li);
  });
}

/** The same check the panel uses: the `health` message (the service worker also does the identity check). */
async function testConnection() {
  const box = $("status");
  box.hidden = false;
  box.className = "";
  box.textContent = "Testing…";
  let res: { ok: boolean; message?: string; data?: unknown };
  try {
    res = await chrome.runtime.sendMessage({ type: "health" });
  } catch {
    res = { ok: false, message: "CiteScout: the extension was reloaded; refresh this page." };
  }
  if (!res || !res.ok) { show("err", res?.message ?? "CiteScout: no answer from the extension."); return; }
  const h = res.data as Health;
  show("ok", `Connected: CiteScout ${h.version}, ${h.index_ready ? "index ready" : "no local index"}`);
}

/** Validate and store the settings; false (nothing saved) when the URL is not allowed. */
async function save(): Promise<boolean> {
  const serverUrl = $<HTMLInputElement>("server").value.trim() || DEFAULT_SERVER;
  if (!validServerUrl(serverUrl)) {
    show("err", "The server URL must be http://127.0.0.1:<port> (use 127.0.0.1, not localhost).");
    return false;
  }
  const token = $<HTMLInputElement>("token").value.trim();
  const mode: Mode = normalizeMode($<HTMLSelectElement>("mode").value);
  const prefPreset = normalizePreset($<HTMLSelectElement>("prefPreset").value);
  const prefOrder = rows.filter((r) => r.on).map((r) => r.c);
  await chrome.storage.local.set({ serverUrl, token, mode, prefPreset, prefOrder });
  return true;
}

$("save").addEventListener("click", async () => {
  if (await save()) await testConnection();
});
$("test").addEventListener("click", () => void testConnection());
$("prefPreset").addEventListener("change", () => renderOrder());
$("toggle").addEventListener("click", () => {
  const input = $<HTMLInputElement>("token");
  const hidden = input.type === "password";
  input.type = hidden ? "text" : "password";
  $("toggle").textContent = hidden ? "Hide" : "Show";
});

void init();
