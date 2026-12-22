// @vitest-environment jsdom
import { test, expect } from "vitest";
import type { FindResult, ScanResult } from "@citescout/shared";
import { renderFind, renderScan } from "../src/core/render";
import { markDone } from "../src/core/done";

const cand = (key: string) => ({
  key, title: `T ${key}`, authors: [], year: 2020, venue: "NSDI", ccf_tier: "A", tier: "ccf", doi: null, arxiv_id: null,
  url: "https://e.com/p", cite_key: key, verdict: "strong", evidence: { quote: "q", where: "abstract", url: null },
  score: 1, bibtex: `@a{${key},}`, existing_bib_key: null,
});
const slot = (id: string, over: object = {}) => ({
  id, anchor_text: "", span: [0, 4], candidates: [], status: "found", page_suggestions: [], notes: [], ...over,
});
const TEXT = "Raft is a consensus protocol. Paxos is older than Raft. We measure latency on ten nodes.";
// spans are offsets into the selected text
const find = (slots: unknown[], sentence = TEXT) =>
  ({ sentence, slots, request_id: "r", cite_command: "\\cite", cost: {}, degraded: [] }) as unknown as FindResult;
const three = () => find([
  slot("s1", { anchor_text: "Raft", span: [0, 4], candidates: [cand("a"), cand("b")] }),
  slot("s2", { anchor_text: "Paxos", span: [30, 35], status: "none_needed" }),
  slot("s3", { anchor_text: "We measure latency on ten nodes.", span: [56, 60], status: "none_found" }),
]);
const mount = (el: HTMLElement) => { document.body.replaceChildren(el); return el; };
const head = (c: Element) => c.querySelector<HTMLButtonElement>(".slot-head")!;
const body = (c: Element) => c.querySelector<HTMLElement>(".slot-body")!;

test("3 slots: found with 2 candidates, none needed, nothing found -> 2 cards and the 'needs no citation' line", () => {
  const el = mount(renderFind(document, three()));
  const cards = el.querySelectorAll(".slot");
  expect(cards).toHaveLength(2);
  expect(el.querySelector(".noneed-line")!.textContent).toContain("1 sentence needs no citation");
  expect(el.querySelector<HTMLElement>(".noneed-list")!.hidden).toBe(true);
  expect(el.querySelector(".noneed-list li")!.textContent).toBe("Paxos is older than Raft.");
  expect(head(cards[0]!).querySelector(".num")!.textContent).toBe("1");
  expect(head(cards[1]!).querySelector(".num")!.textContent).toBe("2");
});

test("no 'none needed' line without such slots; several of them are counted", () => {
  const el = renderFind(document, find([slot("s1", { candidates: [cand("a")] })]));
  expect(el.querySelector(".noneed-line")).toBeNull();
  const two = renderFind(document, find([slot("a", { status: "none_needed" }), slot("b", { status: "none_needed", span: [30, 31] }), slot("c")]));
  expect(two.querySelector(".noneed-line")!.textContent).toContain("2 sentences need no citation");
  const author = renderFind(document, find([slot("a", { status: "author_must_supply" }), slot("b", { candidates: [cand("a")] })]));
  expect(author.querySelectorAll(".slot")).toHaveLength(2);
});

test("the first card with candidates is open, the others closed; a single slot is open", () => {
  const el = mount(renderFind(document, three()));
  const cards = el.querySelectorAll(".slot");
  expect(head(cards[0]!).getAttribute("aria-expanded")).toBe("true");
  expect(body(cards[0]!).hidden).toBe(false);
  expect(head(cards[1]!).getAttribute("aria-expanded")).toBe("false");
  expect(body(cards[1]!).hidden).toBe(true);
  const later = renderFind(document, find([slot("a"), slot("b", { candidates: [cand("x")] }), slot("c", { candidates: [cand("y")] })]));
  const states = Array.from(later.querySelectorAll(".slot-head")).map((h) => h.getAttribute("aria-expanded"));
  expect(states).toEqual(["false", "true", "false"]);
  const one = renderFind(document, find([slot("a")]));
  expect(head(one.querySelector(".slot")!).getAttribute("aria-expanded")).toBe("true");
});

test("header text: the anchor when shorter than its sentence, else the containing sentence; full text in title", () => {
  const el = mount(renderFind(document, three()));
  const cards = el.querySelectorAll(".slot");
  expect(head(cards[0]!).querySelector(".slot-text")!.textContent).toBe("Raft");
  const long = head(cards[1]!).querySelector(".slot-text")!;
  expect(long.textContent).toBe("We measure latency on ten nodes.");
  expect(long.getAttribute("title")).toBe("We measure latency on ten nodes.");
});

test("body shows only the containing sentence, anchor highlighted, never the whole selection", () => {
  const el = mount(renderFind(document, three()));
  const s = body(el.querySelectorAll(".slot")[0]!).querySelector(".sentence")!;
  expect(s.textContent).toBe("Raft is a consensus protocol.");
  expect(s.querySelector("mark")!.textContent).toBe("Raft");
  const third = body(el.querySelectorAll(".slot")[1]!).querySelector(".sentence")!;
  expect(third.textContent).toBe("We measure latency on ten nodes.");
});

test("header click toggles aria-expanded and the body; Insert in the body does not toggle; opening one keeps the others", () => {
  const el = mount(renderFind(document, three()));
  const cards = el.querySelectorAll(".slot");
  head(cards[1]!).click();
  expect(head(cards[1]!).getAttribute("aria-expanded")).toBe("true");
  expect(body(cards[1]!).hidden).toBe(false);
  expect(body(cards[0]!).hidden).toBe(false); // the first stays open
  head(cards[1]!).click();
  expect(body(cards[1]!).hidden).toBe(true);
  body(cards[0]!).querySelector<HTMLButtonElement>("button[data-action=insert]")!.click();
  expect(head(cards[0]!).getAttribute("aria-expanded")).toBe("true");
  expect(body(cards[0]!).hidden).toBe(false);
  expect(head(cards[0]!).tagName).toBe("BUTTON");
});

test("'Selected text (N sentences)' for several sentences, collapsed; absent for one sentence", () => {
  const el = mount(renderFind(document, three()));
  const line = el.querySelector<HTMLButtonElement>(".selected-line")!;
  expect(line.textContent).toContain("Selected text (3 sentences)");
  const box = el.querySelector<HTMLElement>(".selected-text")!;
  expect(box.hidden).toBe(true);
  expect(box.textContent).toBe(TEXT);
  line.click();
  expect(box.hidden).toBe(false);
  expect(line.getAttribute("aria-expanded")).toBe("true");
  const single = renderFind(document, find([slot("a", { candidates: [cand("a")] })], "Raft is a consensus protocol."));
  expect(single.querySelector(".selected-line")).toBeNull();
});

test("count texts: 1 paper, 5 papers, 1 page, nothing", () => {
  const pg = { title: "P", url: "https://x.org", raw_reference: "r", times_cited: 1, bibtex: "@misc{p}" };
  const el = renderFind(document, find([
    slot("a", { candidates: [cand("a")] }),
    slot("b", { candidates: ["1", "2", "3", "4", "5"].map(cand) }),
    slot("c", { page_suggestions: [pg], status: "needs_non_paper_source" }),
    slot("d", { status: "none_found" }),
  ]));
  const counts = Array.from(el.querySelectorAll(".slot-head")).map((h) => h.querySelector(".count")?.textContent ?? null);
  expect(counts).toEqual(["1 paper", "5 papers", "1 page", null]);
});

test("after markDone the header shows '✓ 1 cited'", () => {
  const el = mount(renderFind(document, three()));
  const card = el.querySelector(".slot")!;
  expect(head(card).querySelector(".cited")).toBeNull();
  markDone(card.querySelector<HTMLElement>(".cand"), document, "a", "inserted");
  expect(head(card).querySelector(".cited")!.textContent).toBe("✓ 1 cited");
  markDone(card.querySelectorAll<HTMLElement>(".cand")[0]!, document, "b", "inserted");
  expect(head(card).querySelectorAll(".cited")).toHaveLength(1);
  expect(head(card).querySelector(".cited")!.textContent).toBe("✓ 2 cited");
});

test("scan cards render their slots with the same card renderer", () => {
  const scan = {
    request_id: "r", notes: [], issues: [{
      kind: "missing_citation", file: "a.tex", line: 3, sentence: "Raft is a consensus protocol.", cite_key: null, details: [],
      slots: [slot("s1", { anchor_text: "Raft", candidates: [cand("a")] }), slot("s2", { anchor_text: "protocol", span: [20, 28], status: "none_found" })],
    }],
  } as unknown as ScanResult;
  const el = renderScan(document, scan, "a.tex");
  const box = el.querySelector(".suggest")!;
  expect(box.querySelectorAll(".slot")).toHaveLength(2);
  expect(box.querySelector(".selected-line")).toBeNull();
  expect(box.querySelector(".slot-head .count")!.textContent).toBe("1 paper");
});
