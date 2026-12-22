// @vitest-environment jsdom
import { test, expect, vi, beforeEach } from "vitest";
import { ensureMenuButton, BUTTON_LABEL } from "../src/core/menu";
import { createTooltip } from "../src/core/tooltip";
import { renderBibSelector, setInsertsEnabled } from "../src/core/bibselect";
import { ICON_PATHS, iconSvg } from "../src/core/icon";
import { CSS } from "../src/core/styles";
import { renderFind } from "../src/core/render";
import type { FindResult } from "@citescout/shared";

const MENU = `<div class="editor-floating-menu">
  <button class="editor-floating-menu-button" aria-label="Add comment"><svg/></button></div>`;

function setup() {
  document.body.innerHTML = MENU;
  const host = document.createElement("div");
  document.body.append(host);
  const root = host.attachShadow({ mode: "open" });
  const tip = createTooltip(root, document);
  ensureMenuButton(document, () => {}, tip);
  const btn = document.querySelector<HTMLButtonElement>(".citescout-menu-button")!;
  btn.getBoundingClientRect = () => ({ left: 100, right: 124, top: 200, bottom: 224, width: 24, height: 24, x: 100, y: 200, toJSON() {} }) as DOMRect;
  const tipEl = () => root.querySelector<HTMLElement>(".tip")!;
  return { btn, tipEl, root, tip };
}
const fire = (el: Element, type: string) => el.dispatchEvent(new Event(type, { bubbles: type !== "mouseenter" && type !== "mouseleave" && type !== "focus" && type !== "blur" }));

beforeEach(() => { vi.useRealTimers(); });

test("the button has no title, the new aria-label, the menu-book icon, only Overleaf's classes", () => {
  const { btn } = setup();
  expect(btn.hasAttribute("title")).toBe(false);
  expect(btn.getAttribute("aria-label")).toBe("Find citations (CiteScout)");
  expect(BUTTON_LABEL).toBe("Find citations (CiteScout)");
  expect(btn.className).toBe("editor-floating-menu-button citescout-menu-button");
  expect(btn.getAttribute("style")).toBeNull();
  const svg = btn.querySelector("svg")!;
  expect(svg.getAttribute("viewBox")).toBe("0 0 24 24");
  expect(svg.getAttribute("width")).toBe("24");
  expect(svg.getAttribute("fill")).toBe("currentColor");
  expect(svg.getAttribute("aria-hidden")).toBe("true");
  const ds = Array.from(svg.querySelectorAll("path")).map((p) => p.getAttribute("d"));
  expect(ds).toEqual(ICON_PATHS);
  expect(ds[0]).toMatch(/^M21 5c-1\.11-\.35-2\.33-\.5-3\.5-\.5/);
  expect(ds[1]).toMatch(/^M17\.5 10\.5c\.88 0 1\.73\.09 2\.5\.26V9\.24/);
  expect(iconSvg(document, 20).getAttribute("width")).toBe("20");
});

test("tooltip: shown on mouseenter to the right, centred, 8 px gap; text 'Find citations'", () => {
  const { btn, tipEl } = setup();
  expect(tipEl().hidden).toBe(true);
  fire(btn, "mouseenter");
  expect(tipEl().hidden).toBe(false);
  expect(tipEl().textContent).toBe("Find citations");
  expect(tipEl().style.left).toBe("132px");
  expect(tipEl().style.top).toBe("212px");
  fire(btn, "mouseleave");
  expect(tipEl().hidden).toBe(true);
});

test("tooltip: focus shows, blur / mousedown / scroll hide", () => {
  const { btn, tipEl } = setup();
  for (const hide of [() => fire(btn, "blur"), () => fire(btn, "mousedown"), () => window.dispatchEvent(new Event("scroll"))]) {
    fire(btn, "focus");
    expect(tipEl().hidden).toBe(false);
    hide();
    expect(tipEl().hidden).toBe(true);
  }
});

test("tooltip: hidden when the button leaves the DOM", async () => {
  const { btn, tipEl } = setup();
  fire(btn, "mouseenter");
  btn.remove();
  await new Promise((r) => setTimeout(r, 300));
  expect(tipEl().hidden).toBe(true);
});

test("tooltip lives in the shadow root, not in the page; CSS has Overleaf's look", () => {
  const { root, btn } = setup();
  fire(btn, "mouseenter");
  expect(root.querySelector(".tip")).not.toBeNull();
  expect(document.querySelector(".tip")).toBeNull();
  expect(CSS).toMatch(/\.tip\s*\{[^}]*background:\s*#1b222c/);
  expect(CSS).toMatch(/\.tip\s*\{[^}]*font:\s*500 14px\/20px "Noto Sans", system-ui, sans-serif/);
  expect(CSS).toMatch(/\.tip\s*\{[^}]*padding:\s*6px 12px/);
  expect(CSS).toMatch(/\.tip\s*\{[^}]*border-radius:\s*6px/);
  expect(CSS).toMatch(/\.tip\s*\{[^}]*box-shadow:\s*0 2px 8px rgba\(0,\s*0,\s*0,\s*\.3\)/);
  expect(CSS).toMatch(/\.tip\s*\{[^}]*pointer-events:\s*none/);
  expect(CSS).toMatch(/\.tip\s*\{[^}]*position:\s*fixed/);
});

// ---- .bib selector ----
test("selector: label, one monospace pill per .bib, nothing selected -> attention style", () => {
  const pick = vi.fn();
  const el = renderBibSelector(document, ["sample-base.bib", "software.bib"], null, pick);
  expect(el.className).toContain("attn");
  expect(el.textContent).toContain("Add BibTeX entries to:");
  const pills = Array.from(el.querySelectorAll<HTMLButtonElement>("button.pill"));
  expect(pills.map((p) => p.textContent)).toEqual(["sample-base.bib", "software.bib"]);
  expect(pills.every((p) => p.getAttribute("aria-checked") === "false" && !p.className.includes("on"))).toBe(true);
  expect(pills[0]!.querySelector(".mono")).not.toBeNull();
  expect(el.querySelector("select")).toBeNull();
  pills[1]!.click();
  expect(pick).toHaveBeenCalledWith("software.bib");
});

test("selector: the picked pill is selected and the attention style is gone", () => {
  const el = renderBibSelector(document, ["a.bib", "b.bib"], "b.bib", () => {});
  expect(el.className).not.toContain("attn");
  const on = el.querySelectorAll("button.pill.on");
  expect(on).toHaveLength(1);
  expect(on[0]!.textContent).toBe("b.bib");
  expect(on[0]!.getAttribute("aria-checked")).toBe("true");
});

test("Insert buttons: disabled with 'Choose a .bib file first' until a choice, then enabled", () => {
  document.body.innerHTML = `<div><button data-action="insert">Insert</button><button data-action="page-insert">Insert</button>
    <button data-action="bibtex">BibTeX</button><button data-action="reject">Reject</button></div>`;
  setInsertsEnabled(document.body, false);
  const q = (a: string) => document.querySelector<HTMLButtonElement>(`[data-action=${a}]`)!;
  for (const a of ["insert", "page-insert"]) { expect(q(a).disabled).toBe(true); expect(q(a).title).toBe("Choose a .bib file first"); }
  expect(q("bibtex").disabled).toBe(false);
  expect(q("reject").disabled).toBe(false);
  setInsertsEnabled(document.body, true);
  for (const a of ["insert", "page-insert"]) { expect(q(a).disabled).toBe(false); expect(q(a).hasAttribute("title")).toBe(false); }
});

test("selector CSS: accent border and soft background for the attention style; no modal chooser left", () => {
  expect(CSS).toMatch(/\.bibsel\.attn\s*\{[^}]*background:\s*#eaf1ff/);
  expect(CSS).toMatch(/\.bibsel\.attn\s*\{[^}]*border:\s*2px solid #2f6fed/);
  expect(CSS).toMatch(/\.pill\.on\s*\{[^}]*background:\s*#2f6fed[^}]*color:\s*#ffffff/);
  expect(CSS).not.toContain(".chooser");
});

// ---- panel restyle ----
test("panel CSS tokens and sizes", () => {
  for (const c of ["#1b222c", "#5d6879", "#e3e6ea", "#f6f8fa", "#2f6fed", "#245bd0", "#eaf1ff", "#1a7f4b", "#e6f6ed", "#8a5a00", "#fff4d6", "#fff3bf"]) {
    expect(CSS.toLowerCase()).toContain(c);
  }
  expect(CSS).toMatch(/\.panel\s*\{[^}]*width:\s*400px/);
  expect(CSS).toContain("min(82vh, 760px)");
  expect(CSS).toMatch(/\.panel\s*\{[^}]*border-radius:\s*12px/);
  expect(CSS).toContain("0 12px 32px rgba(27,34,44,.18)");
  expect(CSS).toContain('font: 14px/1.5 "Noto Sans", system-ui, -apple-system, "Segoe UI", sans-serif');
  expect(CSS).not.toMatch(/https?:|url\(|@import/);
});

const cand = (over: object = {}) => ({
  key: "k", title: "A title", authors: [], year: 2020, venue: "NSDI", ccf_tier: "A", tier: "ccf", doi: null, arxiv_id: null,
  url: "https://e.com/p", cite_key: "k1", verdict: "strong", evidence: { quote: "some quote", where: "abstract", url: null },
  score: 1, bibtex: "@a{k1,}", existing_bib_key: null, ...over,
});
const res = (slots: unknown[]) => ({ sentence: "Raft is good.", slots, request_id: "r", cite_command: "\\cite", cost: {}, degraded: [] }) as unknown as FindResult;

test("render: every slot is a card with a header and a status chip; chip colours by status", () => {
  const one = renderFind(document, res([{ id: "s1", anchor_text: "Raft", candidates: [cand()], status: "found" }]));
  expect(one.querySelector(".slot-head")).not.toBeNull();
  const el = renderFind(document, res([
    { id: "s1", anchor_text: "Raft", candidates: [cand()], status: "found" },
    { id: "s2", anchor_text: "good", candidates: [], status: "check_needed" },
    { id: "s3", anchor_text: "is", candidates: [], status: "needs_full_text" },
    { id: "s4", anchor_text: "x", candidates: [], status: "none_found" },
  ]));
  const heads = Array.from(el.querySelectorAll(".slot-head"));
  expect(heads).toHaveLength(4);
  const chips = heads.map((h) => h.querySelector(".chip")!.className);
  expect(chips[0]).toContain("good");
  expect(chips[1]).toContain("warn");
  expect(chips[2]).toContain("warn");
  expect(chips[3]).toContain("muted");
});

test("render: candidate chips, evidence title, primary Insert, Reject pushed right", () => {
  const el = renderFind(document, res([{ id: "s1", anchor_text: "Raft", candidates: [cand({ evidence: { quote: "q".repeat(500), where: "a", url: null } }), cand({ ccf_tier: null, tier: "other", verdict: "weak", cite_key: "k2" })], status: "found" }]));
  const chips = Array.from(el.querySelectorAll(".cand")[0]!.querySelectorAll(".chip")).map((c) => [c.textContent, c.className]);
  expect(chips.find((c) => c[0] === "CCF A")![1]).toContain("good");
  expect(chips.find((c) => c[0] === "strong")![1]).toContain("good");
  const second = Array.from(el.querySelectorAll(".cand")[1]!.querySelectorAll(".chip")).map((c) => [c.textContent, c.className]);
  expect(second.find((c) => c[0] === "weak")![1]).toContain("muted");
  expect(second.find((c) => c[0] === "other")![1]).toContain("muted");
  expect(el.querySelector("blockquote")!.getAttribute("title")).toBe("q".repeat(500));
  const ins = el.querySelector<HTMLElement>("button[data-action=insert]")!;
  expect(ins.className).toContain("primary");
  expect(el.querySelector<HTMLElement>("button[data-action=reject]")!.className).toContain("reject");
});

test("markDone keeps an inserted candidate as a compact record below the open ones", async () => {
  const { markDone } = await import("../src/core/done");
  document.body.innerHTML = `<div id="list">
    <div class="cand" id="a"><a>Paper A</a><blockquote>q</blockquote><div class="actions"><button>Insert</button></div></div>
    <div class="cand" id="b"><a>Paper B</a><div class="actions"><button>Insert</button></div></div>
    <div class="cand" id="c"><a>Paper C</a><div class="actions"><button>Insert</button></div></div>
    <div class="pages">pages</div></div>`;
  const a = document.getElementById("a")!;
  markDone(a, document, "smith2020", "inserted");
  expect(a.classList.contains("done")).toBe(true);
  expect(a.querySelector(".actions")).toBeNull();
  expect(a.querySelector("blockquote")).toBeNull();
  expect(a.querySelector(".done-line")!.textContent).toBe("✓ Inserted as \\cite{smith2020}");
  expect(a.querySelector("a")!.textContent).toBe("Paper A"); // the title stays
  const ids = Array.from(document.querySelectorAll("#list > *")).map((e) => e.id || e.className);
  expect(ids).toEqual(["b", "c", "a", "pages"]); // below the open candidates, above other sections
  markDone(a, document, "smith2020", "inserted"); // idempotent
  expect(a.querySelectorAll(".done-line").length).toBe(1);
});

test("markDone says so when the cite was only copied", async () => {
  const { markDone } = await import("../src/core/done");
  document.body.innerHTML = `<div><div class="cand" id="a"><div class="actions"></div></div></div>`;
  const a = document.getElementById("a")!;
  markDone(a, document, "k1", "copied");
  expect(a.classList.contains("copied")).toBe(true);
  expect(a.querySelector(".done-line")!.textContent).toContain("copied to the clipboard");
  markDone(null, document, "k1", "inserted"); // no element: no error
});


test("a refining slot shows a refining label; a final one does not", () => {
  const early = renderFind(document, res([{ id: "s1", anchor_text: "Raft", candidates: [cand()], status: "found", refining: true } as any]));
  expect(early.querySelector(".slot-head .refining")?.textContent).toBe("refining\u2026");
  const final = renderFind(document, res([{ id: "s1", anchor_text: "Raft", candidates: [cand()], status: "found" }]));
  expect(final.querySelector(".refining")).toBeNull();
});
