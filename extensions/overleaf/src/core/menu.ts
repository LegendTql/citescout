import { selectedEditorText } from "./editor";
import { iconSvg } from "./icon";
import type { Tooltip } from "./tooltip";

// ---- Overleaf-specific: everything that was guessed from Overleaf's source lives here. ----
/** The selection menu (overleaf/overleaf `main`, editor-floating-menu): `div.editor-floating-menu`; its
 * children are `button.editor-floating-menu-button` and `div.editor-floating-menu-divider` siblings. */
export const MENU_SELECTOR = "div.editor-floating-menu";
export const MENU_BUTTON_CLASS = "editor-floating-menu-button";
export const MENU_DIVIDER_CLASS = "editor-floating-menu-divider";
export const OUR_BUTTON_CLASS = "citescout-menu-button";
export const BUTTON_LABEL = "Find citations (CiteScout)";

export const menuPresent = (doc: Document): boolean => doc.querySelector(MENU_SELECTOR) !== null;

/** The old "CiteScout" pill is only for when Overleaf shows no selection menu. */
export const fabNeeded = (doc: Document): boolean => !menuPresent(doc) && selectedEditorText(doc) !== null;

function makeButton(doc: Document, onActivate: () => void, tip?: Tooltip): HTMLButtonElement {
  const b = doc.createElement("button");
  b.type = "button";
  b.className = `${MENU_BUTTON_CLASS} ${OUR_BUTTON_CLASS}`;
  b.setAttribute("aria-label", BUTTON_LABEL);
  b.append(iconSvg(doc, 24));
  // Our own tooltip (in the extension's shadow root), not the browser's `title` one.
  if (tip) {
    b.addEventListener("mouseenter", () => tip.show(b));
    b.addEventListener("focus", () => tip.show(b));
    b.addEventListener("mouseleave", () => tip.hide());
    b.addEventListener("blur", () => tip.hide());
  }
  // Act on mousedown: Overleaf's own handler closes the menu on a document mousedown, and the
  // default action would move focus out of the editor (losing the selection).
  b.addEventListener("mousedown", (e) => {
    e.preventDefault();
    e.stopPropagation();
    tip?.hide();
    onActivate();
  });
  b.addEventListener("click", (e) => e.preventDefault());
  return b;
}

/** Add our divider + button to every selection menu that lacks one; returns how many were added. */
export function ensureMenuButton(doc: Document, onActivate: () => void, tip?: Tooltip): number {
  let added = 0;
  doc.querySelectorAll(MENU_SELECTOR).forEach((menu) => {
    if (menu.querySelector(`.${OUR_BUTTON_CLASS}`)) return;
    const divider = doc.createElement("div");
    divider.className = MENU_DIVIDER_CLASS;
    menu.append(divider, makeButton(doc, onActivate, tip));
    added++;
  });
  return added;
}

/** Keep the button in the menu as Overleaf re-renders it (React replaces the menu's children/node). */
export function watchMenu(doc: Document, onActivate: () => void, tip?: Tooltip): MutationObserver {
  const obs = new MutationObserver(() => { ensureMenuButton(doc, onActivate, tip); });
  obs.observe(doc.documentElement, { childList: true, subtree: true });
  ensureMenuButton(doc, onActivate, tip);
  return obs;
}
