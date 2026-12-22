export type PanelStateName = "closed" | "open" | "minimised";

export interface PanelStateDeps {
  /** Create the panel (already attached to the page); called on every open from "closed". */
  build(): HTMLElement;
  /** The panel was discarded (close): drop references, stop timers. */
  destroy(panel: HTMLElement): void;
  launcher: { show(on: boolean): void; badge(on: boolean): void };
}

/** closed -> open <-> minimised; close from either discards the panel. Minimising only hides the same element. */
export function createPanelState(d: PanelStateDeps) {
  let state: PanelStateName = "closed";
  let panel: HTMLElement | null = null;
  d.launcher.show(true);
  d.launcher.badge(false);
  const api = {
    get state() { return state; },
    get panel() { return panel; },
    open(): HTMLElement {
      if (!panel) panel = d.build();
      panel.hidden = false;
      state = "open";
      d.launcher.show(false);
      d.launcher.badge(false);
      return panel;
    },
    minimise() {
      if (state !== "open" || !panel) return;
      panel.hidden = true;
      state = "minimised";
      d.launcher.show(true);
    },
    close() {
      const p = panel;
      panel = null;
      state = "closed";
      if (p) { p.remove(); d.destroy(p); }
      d.launcher.show(true);
      d.launcher.badge(false);
    },
    toggle() {
      if (state === "open") api.minimise();
      else api.open();
    },
    /** A find or scan finished: a minimised panel gets the badge on the launcher. */
    finished() {
      if (state === "minimised") d.launcher.badge(true);
    },
  };
  return api;
}

/** Escape while focus is inside the panel minimises it. */
export function bindEscape(panel: HTMLElement, minimise: () => void): void {
  panel.addEventListener("keydown", (e) => { if (e.key === "Escape") minimise(); });
}
