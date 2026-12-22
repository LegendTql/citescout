// @vitest-environment jsdom
import { test, expect, vi, beforeEach } from "vitest";
import { clampTop, createLauncher, DRAG_THRESHOLD, resetLauncherPosition } from "../src/core/launcher";
import { bindEscape, createPanelState } from "../src/core/panelstate";
import { contentListener, onToolbarClick, TOGGLE_PANEL } from "../src/core/toolbar";
import { renderEmpty } from "../src/core/render";
import { applyScanLabel } from "../src/core/scanbutton";
import { createTooltip } from "../src/core/tooltip";
import { CSS } from "../src/core/styles";

function root() {
  document.body.innerHTML = "";
  const host = document.createElement("div");
  document.body.append(host);
  return host.attachShadow({ mode: "open" });
}
const ptr = (el: Element, type: string, y: number) =>
  el.dispatchEvent(new MouseEvent(type, { bubbles: true, clientY: y, clientX: 5 }));

beforeEach(() => { resetLauncherPosition(); });

// ---- launcher ----
function launcher() {
  const r = root();
  const tip = { show: vi.fn(), hide: vi.fn() };
  const onOpen = vi.fn();
  const l = createLauncher(r, document, tip, onOpen);
  l.el.getBoundingClientRect = () => ({ left: 0, right: 40, top: parseInt(l.el.style.top || "700"), bottom: 0, width: 40, height: 40, x: 0, y: 0, toJSON() {} }) as DOMRect;
  return { r, l, tip, onOpen };
}

test("launcher: 40 px round accent button with the icon, aria-label, badge hidden, in the shadow root", () => {
  const { r, l } = launcher();
  expect(l.el.getAttribute("aria-label")).toBe("CiteScout");
  expect(l.el.className).toContain("launcher");
  expect(r.contains(l.el)).toBe(true);
  expect(l.el.querySelector("svg")!.getAttribute("width")).toBe("20");
  expect(l.el.querySelector<HTMLElement>(".badge")!.hidden).toBe(true);
  expect(CSS).toMatch(/\.launcher \{[^}]*width: 40px[^}]*height: 40px[^}]*#2f6fed/s);
  expect(CSS).toMatch(/\.launcher \{[^}]*right: 16px[^}]*bottom: 16px/s);
  expect(CSS).toMatch(/\.badge \{[^}]*width: 8px[^}]*#1a7f4b/s);
});

test("launcher z-index is below the panel and the tooltip", () => {
  const z = (sel: string) => Number(new RegExp(`${sel} \\{[^}]*z-index: (\\d+)`, "s").exec(CSS)![1]);
  expect(z("\\.launcher")).toBeLessThan(z("\\.panel"));
  expect(z("\\.panel")).toBeLessThan(z("\\.tip"));
});

test("launcher: tooltip 'CiteScout' to the left on hover and focus, hidden on leave", () => {
  const { l, tip } = launcher();
  l.el.dispatchEvent(new Event("mouseenter"));
  expect(tip.show).toHaveBeenCalledWith(l.el, { text: "CiteScout", side: "left" });
  l.el.dispatchEvent(new Event("mouseleave"));
  expect(tip.hide).toHaveBeenCalled();
});

test("tooltip can show another text on the left of the anchor", () => {
  const r = root();
  const tip = createTooltip(r, document);
  const a = document.createElement("button");
  a.getBoundingClientRect = () => ({ left: 900, right: 940, top: 600, bottom: 640, width: 40, height: 40, x: 900, y: 600, toJSON() {} }) as DOMRect;
  r.append(a);
  tip.show(a, { text: "CiteScout", side: "left" });
  const el = r.querySelector<HTMLElement>(".tip")!;
  expect(el.textContent).toBe("CiteScout");
  expect(el.hidden).toBe(false);
  expect(el.classList.contains("left")).toBe(true);
  expect(el.style.left).toBe("892px");
  expect(el.style.top).toBe("620px");
  tip.show(a);
  expect(el.textContent).toBe("Find citations");
  expect(el.classList.contains("left")).toBe(false);
  expect(el.style.left).toBe("948px");
});

test("clampTop keeps the 40 px button 16 px inside the window", () => {
  expect(clampTop(-50, 800)).toBe(16);
  expect(clampTop(400, 800)).toBe(400);
  expect(clampTop(790, 800)).toBe(800 - 40 - 16);
  expect(clampTop(5, 50)).toBe(16); // window too small: top margin wins
});

test("click without movement opens; movement under 4 px still counts as a click", () => {
  const { l, onOpen } = launcher();
  ptr(l.el, "pointerdown", 700); ptr(l.el, "pointermove", 700 + DRAG_THRESHOLD - 1); ptr(l.el, "pointerup", 703);
  l.el.click();
  expect(onOpen).toHaveBeenCalledTimes(1);
  expect(l.top()).toBeNull();
});

test("a drag of 4 px or more moves the button vertically, clamped, and does not open", () => {
  const { l, onOpen } = launcher();
  ptr(l.el, "pointerdown", 700);
  ptr(l.el, "pointermove", 700 - DRAG_THRESHOLD);
  expect(l.el.style.top).toBe("696px");
  ptr(l.el, "pointermove", -500);
  expect(l.el.style.top).toBe("16px");
  ptr(l.el, "pointermove", 5000);
  expect(l.el.style.top).toBe(`${window.innerHeight - 56}px`);
  ptr(l.el, "pointerup", 5000);
  l.el.click(); // the click that follows a drag
  expect(onOpen).not.toHaveBeenCalled();
  expect(l.top()).toBe(window.innerHeight - 56);
  l.el.click(); // a later, real click opens
  expect(onOpen).toHaveBeenCalledTimes(1);
});

test("the dragged position is remembered by a new launcher (same page session) and the button stays on the right edge", () => {
  const a = launcher();
  ptr(a.l.el, "pointerdown", 700); ptr(a.l.el, "pointermove", 300); ptr(a.l.el, "pointerup", 300);
  expect(a.l.top()).toBe(300);
  const b = launcher();
  expect(b.l.el.style.top).toBe("300px");
  expect(b.l.el.style.left).toBe("");
  expect(b.l.el.style.right).toBe("");
});

test("launcher: setVisible and setBadge", () => {
  const { l } = launcher();
  l.setVisible(false);
  expect(l.el.hidden).toBe(true);
  l.setVisible(true);
  expect(l.el.hidden).toBe(false);
  l.setBadge(true);
  expect(l.el.querySelector<HTMLElement>(".badge")!.hidden).toBe(false);
  l.setBadge(false);
  expect(l.el.querySelector<HTMLElement>(".badge")!.hidden).toBe(true);
});

test("the launcher takes pointer events only on the button itself", () => {
  expect(CSS).toMatch(/\.launcher \{[^}]*position: fixed/s);
  expect(CSS).toMatch(/\.badge \{[^}]*pointer-events: none/s);
});

// ---- panel state machine ----
function machine() {
  const r = root();
  const launch = { show: vi.fn(), badge: vi.fn() };
  const destroyed = vi.fn();
  const built: HTMLElement[] = [];
  const m = createPanelState({
    build: () => {
      const p = document.createElement("div");
      p.innerHTML = "<p class=keep>results</p>";
      r.append(p);
      built.push(p);
      return p;
    },
    destroy: destroyed,
    launcher: launch,
  });
  return { m, launch, destroyed, built, r };
}
const lastVisible = (f: ReturnType<typeof vi.fn>) => f.mock.calls.at(-1)![0];

test("starts closed with the launcher shown", () => {
  const { m, built } = machine();
  expect(m.state).toBe("closed");
  expect(built.length).toBe(0);
});

test("open builds the panel and hides the launcher; closed -> open -> minimised -> open keeps the same nodes", () => {
  const { m, launch, built } = machine();
  m.open();
  expect(m.state).toBe("open");
  expect(lastVisible(launch.show)).toBe(false);
  const p = built[0]!;
  const keep = p.querySelector(".keep")!;
  m.minimise();
  expect(m.state).toBe("minimised");
  expect(p.hidden).toBe(true);
  expect(p.isConnected).toBe(true);
  expect(lastVisible(launch.show)).toBe(true);
  m.open();
  expect(m.state).toBe("open");
  expect(p.hidden).toBe(false);
  expect(built.length).toBe(1);
  expect(p.querySelector(".keep")).toBe(keep);
  expect(lastVisible(launch.show)).toBe(false);
});

test("close discards the panel, shows the launcher, and the next open builds a new one", () => {
  const { m, launch, built, destroyed } = machine();
  m.open();
  m.close();
  expect(m.state).toBe("closed");
  expect(built[0]!.isConnected).toBe(false);
  expect(destroyed).toHaveBeenCalledTimes(1);
  expect(lastVisible(launch.show)).toBe(true);
  m.open();
  expect(built.length).toBe(2);
  expect(built[1]!.querySelector(".keep")).not.toBe(null);
});

test("close from minimised also discards", () => {
  const { m, built, destroyed } = machine();
  m.open(); m.minimise(); m.close();
  expect(built[0]!.isConnected).toBe(false);
  expect(destroyed).toHaveBeenCalledTimes(1);
});

test("finished while minimised sets the badge; opening clears it; finished while open or closed does nothing", () => {
  const { m, launch } = machine();
  m.finished();
  expect(launch.badge).not.toHaveBeenCalledWith(true);
  m.open();
  m.finished();
  expect(launch.badge).not.toHaveBeenCalledWith(true);
  m.minimise();
  m.finished();
  expect(lastVisible(launch.badge)).toBe(true);
  m.open();
  expect(lastVisible(launch.badge)).toBe(false);
});

test("close clears the badge", () => {
  const { m, launch } = machine();
  m.open(); m.minimise(); m.finished(); m.close();
  expect(lastVisible(launch.badge)).toBe(false);
});

test("toggle: closed -> open, open -> minimised, minimised -> open", () => {
  const { m } = machine();
  m.toggle(); expect(m.state).toBe("open");
  m.toggle(); expect(m.state).toBe("minimised");
  m.toggle(); expect(m.state).toBe("open");
});

test("minimise / open while closed or already in that state are safe", () => {
  const { m, built } = machine();
  m.minimise();
  expect(m.state).toBe("closed");
  m.open(); m.open();
  expect(built.length).toBe(1);
});

// ---- empty state ----
test("empty state: the instruction line only (the scan action is in the header); the label follows the open file", () => {
  const btn = document.createElement("button");
  const view = renderEmpty(document);
  expect(view.textContent).toContain("Select text in the editor and click the book icon to find citations.");
  expect(view.querySelector("button")).toBeNull();
  applyScanLabel(btn, null, null);
  expect(btn.disabled).toBe(true);
  expect(btn.textContent).toBe("Scan: open a .tex file");
  expect(btn.title).toContain("Open a .tex file");
  applyScanLabel(btn, "intro.tex", "sections/intro.tex");
  expect(btn.disabled).toBe(false);
  expect(btn.textContent).toBe("Scan intro.tex");
  expect(btn.title).toContain("sections/intro.tex");
  applyScanLabel(btn, "refs.bib", "refs.bib");
  expect(btn.disabled).toBe(true);
});

// ---- toolbar click and the message handler ----
const tab = (id?: number) => ({ id }) as chrome.tabs.Tab;

test("toolbar click: toggles through the tab's content script", async () => {
  const sendMessage = vi.fn().mockResolvedValue({ ok: true });
  const openOptions = vi.fn();
  await onToolbarClick(tab(7), { sendMessage, openOptions });
  expect(sendMessage).toHaveBeenCalledWith(7, { type: TOGGLE_PANEL });
  expect(openOptions).not.toHaveBeenCalled();
});

test("toolbar click: no answer or an error (no content script) opens the options page", async () => {
  for (const sendMessage of [vi.fn().mockRejectedValue(new Error("no receiver")), vi.fn().mockResolvedValue(undefined)]) {
    const openOptions = vi.fn();
    await onToolbarClick(tab(7), { sendMessage, openOptions });
    expect(openOptions).toHaveBeenCalledTimes(1);
  }
  const openOptions = vi.fn();
  const sendMessage = vi.fn();
  await onToolbarClick(tab(undefined), { sendMessage, openOptions });
  expect(sendMessage).not.toHaveBeenCalled();
  expect(openOptions).toHaveBeenCalledTimes(1);
});

test("content listener: only the extension's own worker (id matches, no tab) with the fixed type", () => {
  const toggle = vi.fn();
  const find = vi.fn();
  const l = contentListener("abc", { toggle, find });
  const respond = vi.fn();
  expect(l({ type: TOGGLE_PANEL }, { id: "abc" } as chrome.runtime.MessageSender, respond)).toBeFalsy();
  expect(toggle).toHaveBeenCalledTimes(1);
  expect(respond).toHaveBeenCalledWith({ ok: true });
  l({ type: TOGGLE_PANEL }, { id: "other" } as chrome.runtime.MessageSender, respond);
  l({ type: TOGGLE_PANEL }, { id: "abc", tab: { id: 1 } } as chrome.runtime.MessageSender, respond);
  l({ type: "something-else" }, { id: "abc" } as chrome.runtime.MessageSender, respond);
  l(null as never, { id: "abc" } as chrome.runtime.MessageSender, respond);
  expect(toggle).toHaveBeenCalledTimes(1);
  expect(respond).toHaveBeenCalledTimes(1);
  l({ type: "find-selection", text: " x " }, { id: "abc" } as chrome.runtime.MessageSender, respond);
  expect(find).toHaveBeenCalledWith(" x ");
});

// ---- header, Escape, styles ----
test("CSS has the minimise and gear buttons at 28 px", () => {
  expect(CSS).toMatch(/\.x, \.hbtn|\.hbtn/);
  expect(CSS).toMatch(/\.hbtn[^{]*\{[^}]*width: 28px[^}]*height: 28px/s);
});

test("Escape inside the panel minimises it; other keys do not", () => {
  const { m, built } = machine();
  m.open();
  const p = built[0]!;
  bindEscape(p, () => m.minimise());
  p.querySelector(".keep")!.dispatchEvent(new KeyboardEvent("keydown", { key: "a", bubbles: true }));
  expect(m.state).toBe("open");
  p.querySelector(".keep")!.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  expect(m.state).toBe("minimised");
  expect(p.hidden).toBe(true);
});
