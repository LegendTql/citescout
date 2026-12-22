// @vitest-environment jsdom
import { test, expect } from "vitest";
import type { FindResult, ScanResult } from "@citescout/shared";
import { visibleCount } from "../src/core/limit";
import { renderFind, renderScan, revealMore, toggleSuggestions } from "../src/core/render";
import { kindChip, lineLabel, scanSummary } from "../src/core/scanview";
import { notFoundMessage } from "../src/core/text";
import { markDone } from "../src/core/done";

const cand = (n: number) => ({
  key: `k${n}`, title: `Paper ${n}`, authors: [], year: 2020, venue: "NSDI", ccf_tier: "A", tier: "ccf", doi: null,
  arxiv_id: null, url: null, cite_key: `c${n}`, verdict: "strong", evidence: { quote: "q", where: "a", url: null },
  score: 1, bibtex: `@a{c${n},}`, existing_bib_key: null,
});
const cands = (n: number) => Array.from({ length: n }, (_, i) => cand(i + 1));
const slot = (n: number, over: object = {}) => ({ id: "s1", anchor_text: "Raft", span: [0, 4], candidates: cands(n), status: "found", page_suggestions: [], ...over });
const find = (n: number) => ({ sentence: "Raft is good.", slots: [slot(n)], request_id: "r", cite_command: "\\cite", cost: {}, degraded: [] }) as unknown as FindResult;
const shown = (root: HTMLElement) => Array.from(root.querySelectorAll<HTMLElement>(".cand")).filter((c) => !c.closest("[hidden]"));

test("visibleCount", () => {
  expect(visibleCount(3)).toBe(3);
  expect(visibleCount(5)).toBe(5);
  expect(visibleCount(10)).toBe(5);
  expect(visibleCount(10, 7)).toBe(7);
  expect(visibleCount(0)).toBe(0);
});

test("6 candidates: 5 shown and 'Show 1 more'; 10: 'Show 5 more'; 5: no button", () => {
  const six = renderFind(document, find(6));
  expect(shown(six)).toHaveLength(5);
  expect(six.querySelector<HTMLElement>("[data-action=more]")!.textContent).toBe("Show 1 more");
  expect(renderFind(document, find(10)).querySelector("[data-action=more]")!.textContent).toBe("Show 5 more");
  expect(renderFind(document, find(5)).querySelector("[data-action=more]")).toBeNull();
  expect(renderFind(document, find(2)).querySelector("[data-action=more]")).toBeNull();
});

test("the server's order is kept; clicking reveals all and removes the button", () => {
  const el = renderFind(document, find(8));
  document.body.append(el);
  const order = () => Array.from(el.querySelectorAll(".cand .title")).map((t) => t.textContent);
  expect(order()).toEqual(Array.from({ length: 8 }, (_, i) => `Paper ${i + 1}`));
  revealMore(el.querySelector<HTMLElement>("[data-action=more]")!);
  expect(shown(el)).toHaveLength(8);
  expect(el.querySelector("[data-action=more]")).toBeNull();
  expect(order()).toEqual(Array.from({ length: 8 }, (_, i) => `Paper ${i + 1}`));
});

test("inserted and rejected rows do not reveal hidden ones; Show more still reveals all of them", () => {
  const el = renderFind(document, find(7));
  document.body.append(el);
  markDone(shown(el)[1]!, document, "c2", "inserted");
  shown(el)[0]!.remove(); // reject
  expect(shown(el)).toHaveLength(4);
  expect(el.querySelector("[data-action=more]")!.textContent).toBe("Show 2 more");
  revealMore(el.querySelector<HTMLElement>("[data-action=more]")!);
  expect(shown(el)).toHaveLength(6);
  const rows = Array.from(el.querySelectorAll(".cand"));
  expect(rows.findIndex((r) => r.classList.contains("done"))).toBe(rows.length - 1); // the record stays below the open ones
});

test("scanSummary wording for 0 / 1 / several of each part", () => {
  const i = (kind: string) => ({ kind }) as any;
  expect(scanSummary([], "a.tex")).toBe("No problems found in a.tex.");
  expect(scanSummary([i("missing_citation")], "a.tex")).toBe("1 sentence may need a citation");
  expect(scanSummary([i("cite_not_found")], "a.tex")).toBe("1 problem with an existing citation");
  expect(scanSummary([i("missing_citation"), i("missing_citation"), i("missing_citation"), i("cite_unsupported")], "a.tex"))
    .toBe("3 sentences may need a citation · 1 problem with an existing citation");
  expect(scanSummary([i("missing_citation"), i("cite_unverified"), i("cite_not_a_paper")], "a.tex"))
    .toBe("1 sentence may need a citation · 2 problems with existing citations");
});

test("kind labels and tones, unknown kind shows its raw name", () => {
  expect(kindChip("missing_citation")).toEqual({ text: "Needs a citation", tone: "warn" });
  expect(kindChip("cite_not_found", ["key not in .bib"])).toEqual({ text: "Key not in your .bib", tone: "warn" });
  expect(kindChip("cite_not_found")).toEqual({ text: "Reference not found", tone: "warn" });
  expect(kindChip("cite_metadata_mismatch")).toEqual({ text: "Reference details look wrong", tone: "muted" });
  expect(kindChip("cite_unsupported")).toEqual({ text: "May not support the sentence", tone: "warn" });
  expect(kindChip("cite_unverified")).toEqual({ text: "Could not verify", tone: "muted" });
  expect(kindChip("cite_not_a_paper")).toEqual({ text: "Not a paper", tone: "muted" });
  expect(kindChip("brand_new")).toEqual({ text: "brand_new", tone: "muted" });
});

test("lineLabel: 'Line n' for the scanned file, 'file:n' otherwise", () => {
  expect(lineLabel("a.tex", 22, "a.tex")).toBe("Line 22");
  expect(lineLabel("sec/b.tex", 3, "a.tex")).toBe("sec/b.tex:3");
});

const issue = (over: object = {}) => ({ file: "a.tex", line: 22, section: "intro", sentence: "Raft is good.", kind: "missing_citation",
  cite_key: null, details: [], slots: [slot(2)], ...over });
const scan = (issues: unknown[], notes: string[] = []) => ({ schema_version: "1", request_id: "scan-1", issues, summary: {}, notes, cost: {} }) as unknown as ScanResult;

test("scan: summary line, one card per issue in order, chip, line, clamped sentence with full title, notes footer", () => {
  const long = "x".repeat(300);
  const el = renderScan(document, scan([issue(), issue({ file: "b.tex", line: 3, sentence: long, kind: "cite_unsupported", cite_key: "smith20", details: ["Abstract says otherwise", "Second"], slots: [] })], ["quiet note"]), "a.tex");
  expect(el.querySelector(".scan-summary")!.textContent).toBe("1 sentence may need a citation · 1 problem with an existing citation");
  const cards = el.querySelectorAll<HTMLElement>(".issue");
  expect(cards).toHaveLength(2);
  expect(cards[0]!.querySelector(".chip")!.textContent).toBe("Needs a citation");
  expect(cards[0]!.querySelector(".chip")!.className).toContain("warn");
  expect(cards[0]!.querySelector(".where")!.textContent).toBe("Line 22");
  expect(cards[1]!.querySelector(".where")!.textContent).toBe("b.tex:3");
  expect(cards[1]!.querySelector(".chip")!.textContent).toBe("May not support the sentence");
  const s = cards[1]!.querySelector(".issue-sentence")!;
  expect(s.getAttribute("title")).toBe(long);
  expect(s.textContent).toBe(long);
  expect(cards[1]!.querySelector(".issue-key")!.textContent).toBe("smith20");
  expect(cards[1]!.querySelector(".issue-key")!.className).toContain("mono");
  expect(Array.from(cards[1]!.querySelectorAll(".issue-detail")).map((d) => d.textContent)).toEqual(["Abstract says otherwise", "Second"]);
  expect(cards[0]!.querySelector(".issue-key")).toBeNull();
  expect(el.querySelector(".scan-notes")!.textContent).toContain("quiet note");
  expect(renderScan(document, scan([]), "a.tex").textContent).toContain("No problems found in a.tex.");
});

test("scan: a card with candidates has a closed toggle 'Show suggestions (N)' and renders the slots when opened", () => {
  const el = renderScan(document, scan([issue({ slots: [slot(2), slot(1, { id: "s2" })] })]), "a.tex");
  document.body.append(el);
  const btn = el.querySelector<HTMLButtonElement>("[data-action=toggle]")!;
  expect(btn.textContent).toBe("Show suggestions (3)");
  const box = el.querySelector<HTMLElement>(".suggest")!;
  expect(box.hidden).toBe(true);
  expect(el.querySelector("[data-action=find-issue]")).toBeNull();
  // the slots are rendered exactly like a find result
  expect(box.querySelectorAll(".slot")).toHaveLength(2);
  expect(box.querySelectorAll(".slot-head")).toHaveLength(2);
  expect(box.querySelector("button[data-action=insert]")!.getAttribute("data-slot")).toBe("s1");
  toggleSuggestions(btn);
  expect(box.hidden).toBe(false);
  expect(btn.textContent).toBe("Hide suggestions");
  toggleSuggestions(btn);
  expect(box.hidden).toBe(true);
  expect(btn.textContent).toBe("Show suggestions (3)");
});

test("scan: Show more works inside a card (6 candidates)", () => {
  const el = renderScan(document, scan([issue({ slots: [slot(6)] })]), "a.tex");
  expect(el.querySelector("[data-action=more]")!.textContent).toBe("Show 1 more");
});

test("scan: missing_citation with page suggestions only gets the toggle '(pages)'; without anything, or with empty slots, 'Find citations'", () => {
  const pages = [{ title: "Raft site", url: "https://raft.github.io", bibtex: "@misc{raft,}" }];
  const el = renderScan(document, scan([
    issue({ slots: [slot(0, { page_suggestions: pages, status: "needs_non_paper_source" })] }),
    issue({ slots: [slot(0, { status: "none_found" })] }),
    issue({ slots: [] }),
    issue({ kind: "cite_unsupported", cite_key: "k", slots: [] }),
  ]), "a.tex");
  const cards = el.querySelectorAll<HTMLElement>(".issue");
  expect(cards[0]!.querySelector("[data-action=toggle]")!.textContent).toBe("Show suggestions (pages)");
  for (const i of [1, 2]) {
    const b = cards[i]!.querySelector<HTMLElement>("[data-action=find-issue]")!;
    expect(b.textContent).toBe("Find citations");
    expect(b.dataset.issue).toBe(String(i));
    expect(cards[i]!.querySelector("[data-action=toggle]")).toBeNull();
  }
  expect(cards[3]!.querySelector("button")).toBeNull(); // cite_* kinds have no suggestion buttons
});

test("not-found message carries the line hint", () => {
  expect(notFoundMessage("~\\cite{a}", true)).toBe(
    "Could not find the sentence in the editor (scrolled away or edited). ~\\cite{a} copied.");
  expect(notFoundMessage("~\\cite{a}", true, 22)).toBe(
    "Could not find the sentence in the editor (scrolled away or edited). ~\\cite{a} copied. Scroll to line 22 and try again.");
  expect(notFoundMessage("~\\cite{a}", false, 22)).toContain("Scroll to line 22 and try again.");
  expect(notFoundMessage("~\\cite{a}", false)).toContain("Could not copy either");
});

test("each slot shows what its form asks for: at least 3, at most 10", () => {
  const withNeed = (n: number, needMax: number) =>
    ({ ...find(n), slots: [slot(n, { need_max: needMax })] }) as unknown as FindResult;
  expect(shown(renderFind(document, withNeed(8, 1)))).toHaveLength(3); // one work
  expect(shown(renderFind(document, withNeed(8, 5)))).toHaveLength(5); // examples
  expect(shown(renderFind(document, withNeed(12, 10)))).toHaveLength(10); // all prior work
  expect(shown(renderFind(document, find(8)))).toHaveLength(5); // no need_max: the default
});
