export const TIP_TEXT = "Find citations";

export interface Tooltip {
  show(anchor: Element, opts?: { text?: string; side?: "left" | "right" }): void;
  hide(): void;
}

/** Our own tooltip (Overleaf-style dark label to the right of the anchor). It is created in `root`
 * (the extension's shadow root), so the page's CSS cannot change it. */
export function createTooltip(root: ParentNode & Node, doc: Document): Tooltip {
  const el = doc.createElement("div");
  el.className = "tip";
  el.setAttribute("role", "tooltip");
  el.textContent = TIP_TEXT;
  el.hidden = true;
  root.append(el);
  let anchor: Element | null = null;
  let watch: number | undefined;
  const hide = () => {
    el.hidden = true;
    anchor = null;
    if (watch !== undefined) clearInterval(watch);
    watch = undefined;
  };
  // A scroll anywhere (capture: scrollable inner elements too) moves the button away from the label.
  (doc.defaultView ?? window).addEventListener("scroll", hide, true);
  return {
    show(a, opts) {
      anchor = a;
      const r = a.getBoundingClientRect();
      const left = opts?.side === "left";
      el.textContent = opts?.text ?? TIP_TEXT;
      el.classList.toggle("left", left);
      el.style.left = `${left ? r.left - 8 : r.right + 8}px`;
      el.style.top = `${r.top + r.height / 2}px`;
      el.hidden = false;
      if (watch === undefined) watch = window.setInterval(() => { if (!anchor || !anchor.isConnected) hide(); }, 100);
    },
    hide,
  };
}
