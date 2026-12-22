export const NEED_BIB = "Choose a .bib file first";

/** Buttons that add the cite and the BibTeX entry: they wait for the .bib choice. */
const INSERTS = "button[data-action=insert], button[data-action=page-insert]";

/** The visible .bib selector (several .bib files): a label and one radio-style pill per file. Nothing is
 * selected until the user picks (`selected` null): the box then gets the attention style (`attn`). */
export function renderBibSelector(
  doc: Document, names: string[], selected: string | null, onPick: (name: string) => void,
  labels: Record<string, string> = {},
): HTMLElement {
  const box = doc.createElement("div");
  box.className = selected ? "bibsel" : "bibsel attn";
  box.setAttribute("role", "radiogroup");
  box.setAttribute("aria-label", "Add BibTeX entries to");
  const label = doc.createElement("div");
  label.className = "bibsel-label";
  label.textContent = "Add BibTeX entries to:";
  const pills = doc.createElement("div");
  pills.className = "bibsel-pills";
  for (const n of names) {
    const b = doc.createElement("button");
    b.type = "button";
    b.className = n === selected ? "pill on" : "pill";
    b.setAttribute("role", "radio");
    b.setAttribute("aria-checked", String(n === selected));
    b.dataset.bib = n;
    const m = doc.createElement("span");
    m.className = "mono";
    m.textContent = labels[n] ?? n;
    b.append(m);
    b.addEventListener("click", () => onPick(n));
    pills.append(b);
  }
  box.append(label, pills);
  return box;
}

/** Enable the Insert buttons, or (`enabled` false) disable them with the "Choose a .bib file first" tooltip. */
export function setInsertsEnabled(root: ParentNode, enabled: boolean): void {
  root.querySelectorAll<HTMLButtonElement>(INSERTS).forEach((b) => {
    b.disabled = !enabled;
    if (enabled) b.removeAttribute("title");
    else b.title = NEED_BIB;
    if (enabled) b.removeAttribute("data-needbib");
    else b.dataset.needbib = "";
  });
}
