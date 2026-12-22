import { vi } from "vitest";
import { activeFilePath } from "../src/core/editor";
export const LH = 20, VIEW = 10; // line height, rendered lines (clientHeight = 200)
export const A = "ATC26/sections/a.tex", AB = "ATC26/refs.bib", B = "HPCA26/sections/b.tex", BB = "HPCA26/refs.bib";
export const SENT = "We use Raft for consensus.";
const ent = (type: string, id: string) => `<div class="entity" data-file-type="${type}" data-file-id="${id}"></div>`;
const file = (name: string, p: string) =>
  `<li role="treeitem" aria-label="${name}" aria-selected="false" data-p="${p}">${ent("doc", p)}</li>`;
const folder = (name: string, inner: string) =>
  `<li role="treeitem" aria-label="${name}" aria-expanded="true">${ent("folder", name)}</li><ul role="group">${inner}</ul>`;

export interface Opts { stuckAtClick?: number; stuck?: string; loadMs?: number; flickerMs?: number;  open?: string; sentenceAt?: Record<string, number>; resetOnSwitch?: boolean; missingRow?: string; clickWorks?: boolean; }
/** A fake Overleaf: a scroller with a viewport-sized window of `.cm-line`s that re-renders on `scroll`. */
export function fake(o: Opts = {}) {
  const files: Record<string, string[]> = {};
  for (const p of [A, B]) {
    files[p] = Array.from({ length: 80 }, (_, i) => `Filler line ${i} of ${p}.`);
    files[p]![o.sentenceAt?.[p] ?? 20] = SENT;
  }
  files[AB] = ["@article{old,", "  title={Old}", "}"];
  files[BB] = ["@article{old2,", "  title={Old2}", "}"];
  const rows = (name: string, p: string) => (p === o.missingRow ? "" : file(name, p));
  document.body.innerHTML =
    `<ul role="tree">${folder("ATC26", folder("sections", rows("a.tex", A)) + rows("refs.bib", AB))}${folder("HPCA26", folder("sections", rows("b.tex", B)) + rows("refs.bib", BB))}</ul>` +
    `<div class="pane"><div class="cm-editor"><div class="cm-scroller"><div class="cm-content" contenteditable="true"></div></div></div></div>`;
  const scroller = document.querySelector<HTMLElement>(".cm-scroller")!;
  const content = document.querySelector<HTMLElement>(".cm-content")!;
  let open = "";
  let stuck = o.stuck;
  let top = 0;
  const scrolls: number[] = [];
  const events: string[] = [];
  const max = () => Math.max(0, files[open]!.length * LH - 200);
  Object.defineProperty(scroller, "clientHeight", { get: () => 200 });
  Object.defineProperty(scroller, "scrollHeight", { get: () => files[open]!.length * LH });
  Object.defineProperty(scroller, "scrollTop", {
    get: () => top,
    set: (v: number) => { top = Math.min(Math.max(0, v), max()); scrolls.push(v); setTimeout(() => scroller.dispatchEvent(new Event("scroll")), 0); },
  });
  const render = () => {
    const first = Math.floor(top / LH);
    content.replaceChildren(...files[open]!.slice(first, first + VIEW).map((t, k) => {
      const l = Object.assign(document.createElement("div"), { className: "cm-line", textContent: t });
      l.dataset.i = String(first + k);
      l.getBoundingClientRect = () => ({ height: LH }) as DOMRect;
      return l;
    }));
  };
  scroller.addEventListener("scroll", render);
  const select = (p: string) => {
    document.querySelectorAll("li").forEach((x) => x.setAttribute("aria-selected", "false"));
    document.querySelector(`li[data-p="${p}"]`)?.setAttribute("aria-selected", "true");
    open = p; top = 0; render();
  };
  select(o.open ?? A);
  document.querySelector("ul")!.addEventListener("click", (e) => {
    const li = (e.target as Element).closest("li");
    if (!li?.dataset.p) return;
    events.push("click " + li.dataset.p);
    const p = li.dataset.p;
    if (o.clickWorks === false) return;
    if (o.stuckAtClick && events.length === o.stuckAtClick) stuck = p;
    if (p === stuck) {
      // Overleaf marks the row selected at once; the old document stays rendered (and keeps re-rendering)
      document.querySelectorAll("li").forEach((x) => x.setAttribute("aria-selected", "false"));
      li.setAttribute("aria-selected", "true");
      const t = setInterval(() => { content.querySelector(".cm-line")!.textContent += " "; }, 10);
      setTimeout(() => clearInterval(t), o.flickerMs ?? 100);
      return;
    }
    if (o.loadMs) {
      document.querySelectorAll("li").forEach((x) => x.setAttribute("aria-selected", "false"));
      li.setAttribute("aria-selected", "true");
      const ind = Object.assign(document.createElement("div"), { className: "loading-panel", textContent: "Loading…" });
      document.querySelector(".pane")!.append(ind);
      setTimeout(() => { ind.remove(); select(p!); }, o.loadMs);
      return;
    }
    setTimeout(() => select(p!), 20);
  });
  content.addEventListener("keydown", (e) => {
    const k = e as KeyboardEvent;
    if (k.key === "End" && k.ctrlKey) {
      const last = content.querySelectorAll(".cm-line");
      const r = document.createRange();
      r.selectNodeContents(last[last.length - 1]!); r.collapse(false);
      document.getSelection()!.removeAllRanges(); document.getSelection()!.addRange(r);
    }
  });
  const exec = vi.fn((_c: string, _u: boolean, text: string) => {
    const r = document.getSelection()!.getRangeAt(0);
    if (text.includes("\n")) { files[open]!.push(...text.split("\n")); render(); return true; }
    const t = r.startContainer as Text;
    t.data = t.data.slice(0, r.startOffset) + text + t.data.slice(r.endOffset);
    const i = Number((t.parentElement as HTMLElement).dataset.i);
    files[open]![i] = t.data;
    return true;
  });
  (document as any).execCommand = exec;
  const entityEvents: string[] = [];
  document.querySelectorAll(".entity").forEach((e) => ["mousedown", "mouseup", "click"].forEach((t) => e.addEventListener(t, () => entityEvents.push(t))));
  return { entityEvents, files, events, exec, scrolls, scroller, open: () => open, top: () => top, tick: () => scrolls.length };
}

