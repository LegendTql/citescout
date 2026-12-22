import { iconSvg } from "./icon";
import type { Tooltip } from "./tooltip";

export const LAUNCHER_SIZE = 40;
export const LAUNCHER_MARGIN = 16;
/** Pointer movement (px) from which a press is a drag, not a click. */
export const DRAG_THRESHOLD = 4;

/** The button's top edge, kept inside the window with the margin on both sides (the top margin wins in a tiny window). */
export function clampTop(top: number, viewportHeight: number): number {
  return Math.max(LAUNCHER_MARGIN, Math.min(top, viewportHeight - LAUNCHER_SIZE - LAUNCHER_MARGIN));
}

/** Remembered vertical position for this page session (null = the default, bottom-right corner). */
let rememberedTop: number | null = null;
export const resetLauncherPosition = () => { rememberedTop = null; };

export interface Launcher {
  el: HTMLButtonElement;
  setVisible(on: boolean): void;
  setBadge(on: boolean): void;
  top(): number | null;
}

/** The always-present round button at the right edge: click opens the panel, a vertical drag moves it. */
export function createLauncher(root: ParentNode, doc: Document, tip: Tooltip, onOpen: () => void): Launcher {
  const win = doc.defaultView ?? window;
  const el = doc.createElement("button");
  el.type = "button";
  el.className = "launcher";
  el.setAttribute("aria-label", "CiteScout");
  const badge = doc.createElement("span");
  badge.className = "badge";
  badge.hidden = true;
  el.append(iconSvg(doc, 20), badge);
  const place = (top: number) => {
    rememberedTop = clampTop(top, win.innerHeight);
    el.style.top = `${rememberedTop}px`;
    el.style.bottom = "auto";
  };
  if (rememberedTop !== null) place(rememberedTop);

  const showTip = () => tip.show(el, { text: "CiteScout", side: "left" });
  el.addEventListener("mouseenter", showTip);
  el.addEventListener("focus", showTip);
  el.addEventListener("mouseleave", () => tip.hide());
  el.addEventListener("blur", () => tip.hide());

  let startY = 0;
  let startTop = 0;
  let down = false;
  let dragging = false;
  let swallowClick = false;
  el.addEventListener("pointerdown", (e) => {
    const p = e as PointerEvent;
    down = true;
    dragging = false;
    startY = p.clientY;
    startTop = el.getBoundingClientRect().top;
    try { el.setPointerCapture?.(p.pointerId); } catch { /* not capturable: the drag still works while over the button */ }
  });
  el.addEventListener("pointermove", (e) => {
    if (!down) return;
    const dy = (e as PointerEvent).clientY - startY;
    if (!dragging && Math.abs(dy) < DRAG_THRESHOLD) return;
    if (!dragging) { dragging = true; tip.hide(); }
    place(startTop + dy);
  });
  const end = () => {
    if (!down) return;
    down = false;
    if (dragging) {
      swallowClick = true; // the click the browser fires after this drag must not open the panel
      win.setTimeout(() => { swallowClick = false; }, 0);
    }
    dragging = false;
  };
  el.addEventListener("pointerup", end);
  el.addEventListener("pointercancel", end);
  el.addEventListener("click", () => {
    if (swallowClick) { swallowClick = false; return; }
    tip.hide();
    onOpen();
  });
  win.addEventListener("resize", () => { if (rememberedTop !== null) place(rememberedTop); });
  root.append(el);
  return {
    el,
    setVisible: (on) => { el.hidden = !on; if (!on) tip.hide(); },
    setBadge: (on) => { badge.hidden = !on; },
    top: () => rememberedTop,
  };
}
