import { test, expect } from "vitest";
import { DocIndex, locate, insertionPoint, citePosition } from "../src/core/locate";
import { RangeTracker, ChangeLog } from "../src/core/ranges";
import { citeEdit, sentenceAt } from "../src/core/latex";

const put = (t: string, at: number, key = "NEW"): string => {
  const e = citeEdit(t, at, key);
  return e ? t.slice(0, e.start) + e.newText + t.slice(e.end) : t;
};
/** Find flow: the range is the sentence at the cursor (first occurrence of `at`). */
const find = (t: string, at: string, key = "NEW"): string => {
  const s = sentenceAt(t, t.indexOf(at));
  return put(t, insertionPoint(t, s), key);
};
/** Find flow with a selection. */
const sel = (t: string, selected: string, key = "NEW"): string => {
  const start = t.indexOf(selected);
  return put(t, insertionPoint(t, { start, end: start + selected.length }), key);
};
/** Scan flow: the scanner's sentence located once on the uploaded snapshot (1-based line). */
const scan = (t: string, sentence: string, line: number, key = "NEW"): string | null => {
  const r = locate(t, sentence, { line: line - 1 }, { maxLineDist: 3, fuzzy: true });
  return r ? put(t, insertionPoint(t, r), key) : null;
};
/** Last resort (no tracked range): fuzzy relocation near the hint. */
const approx = (t: string, sentence: string, hint: { offset?: number; line?: number }, key = "NEW"): string | null => {
  const p = citePosition(t, sentence, null, hint);
  return p ? put(t, p.at, key) : null;
};
const C = "~\\cite{NEW}";

// ---------------------------------------------------------------- rule B: inside the range

test("terminal punctuation: before the last . ? ! 。 in the range", () => {
  expect(find("A b.\nWe train models fast on GPUs. Then.\n", "train")).toBe(`A b.\nWe train models fast on GPUs${C}. Then.\n`);
  expect(find("Why? Does it scale well? Yes it does.\n", "scale")).toBe(`Why? Does it scale well${C}? Yes it does.\n`);
  expect(find("It works! Then.\n", "works")).toBe(`It works${C}! Then.\n`);
  expect(find("模型训练很快。下一句。\n", "训练")).toBe(`模型训练很快${C}。下一句。\n`);
});

test("e.g., decimals and versions mid-sentence do not end it", () => {
  expect(find("Use tools, e.g. Make, for 3.5 GB builds. Next one.\n", "tools"))
    .toBe(`Use tools, e.g. Make, for 3.5 GB builds${C}. Next one.\n`);
  expect(find("We got 3.5 points and v2.0 wins. Next.\n", "got")).toBe(`We got 3.5 points and v2.0 wins${C}. Next.\n`);
  expect(find("Speed is approx.~5 times higher w.r.t. the baseline. Next.\n", "Speed"))
    .toBe(`Speed is approx.~5 times higher w.r.t. the baseline${C}. Next.\n`);
});

test("trailing \\ref, \\eqref and math stay before the cite", () => {
  expect(find("Results are shown in Table~\\ref{tab:main}.\n", "Results")).toBe(`Results are shown in Table~\\ref{tab:main}${C}.\n`);
  expect(find("It runs in time $O(n \\log n)$.\n", "runs")).toBe(`It runs in time $O(n \\log n)$${C}.\n`);
  expect(find("See Eq.~\\eqref{e1}.\n", "See")).toBe(`See Eq.~\\eqref{e1}${C}.\n`);
  expect(find("Runs in $O(n)$.\n", "Runs")).toBe(`Runs in $O(n)$${C}.\n`);
});

test("F4: a . inside a cite's optional note is not the sentence end; the key merges", () => {
  for (const note of ["p.~3", "Thm.~2", "pp.~3--5", "p.\\,3"]) {
    const t = `Models train fast~\\citep[${note}]{a}. Then.\n`;
    const want = `Models train fast~\\citep[${note}]{a,NEW}. Then.\n`;
    expect(find(t, "Models"), note).toBe(want);
    expect(scan(t, "Models train fast.", 1), note).toBe(want);
    expect(approx(t, "Models train fast.", { offset: 0 }), note).toBe(want);
  }
});

test("never merges into the next sentence's \\citet", () => {
  expect(find("Models train fast. \\citet{smith} showed more.\n", "train"))
    .toBe(`Models train fast${C}. \\citet{smith} showed more.\n`);
  expect(find("Models train fast.~\\citet{smith} showed.\n", "train"))
    .toBe(`Models train fast${C}.~\\citet{smith} showed.\n`);
  expect(find("Models train fast.\n\\citet{x} showed.\n", "train")).toBe(`Models train fast${C}.\n\\citet{x} showed.\n`);
  expect(scan("Models train fast. \\citet{smith} showed more.\n", "Models train fast.", 1))
    .toBe(`Models train fast${C}. \\citet{smith} showed more.\n`);
});

test("a cite in the middle of the sentence is not merged", () => {
  expect(find("Models~\\cite{a} train fast. Then.\n", "train")).toBe(`Models~\\cite{a} train fast${C}. Then.\n`);
});

test("closing quotes, parentheses and footnotes", () => {
  expect(find("He said ``it is fast.'' Next.\n", "said")).toBe(`He said \`\`it is fast${C}.'' Next.\n`);
  expect(find("Models train fast (see appendix). Next.\n", "train")).toBe(`Models train fast (see appendix)${C}. Next.\n`);
  expect(find("Models train fast\\footnote{On GPUs. Really.}. Next.\n", "train"))
    .toBe(`Models train fast\\footnote{On GPUs. Really.}${C}. Next.\n`);
});

test("F5: no terminal punctuation: end of the last word, never a later sentence (find flow)", () => {
  expect(find("\\begin{itemize}\n\\item Fast training\n\\item Low memory\n\\end{itemize}\nThis shows gains.\n", "Fast"))
    .toBe(`\\begin{itemize}\n\\item Fast training${C}\n\\item Low memory\n\\end{itemize}\nThis shows gains.\n`);
  expect(find("\\begin{itemize}\n\\item Fast training\n\\item Low memory\n\\end{itemize}\nThis shows gains.\n", "Low"))
    .toBe(`\\begin{itemize}\n\\item Fast training\n\\item Low memory${C}\n\\end{itemize}\nThis shows gains.\n`);
  expect(find("The energy is\n\\[ E = mc^2. \\]\nNext sentence here.\n", "energy"))
    .toBe(`The energy is${C}\n\\[ E = mc^2. \\]\nNext sentence here.\n`);
  expect(find("The energy is\n\\begin{equation} E = mc^2. \\end{equation}\nNext sentence here.\n", "energy"))
    .toBe(`The energy is${C}\n\\begin{equation} E = mc^2. \\end{equation}\nNext sentence here.\n`);
  expect(find("Models train slowly\n\\section{Next}\nMore text here.\n", "slowly"))
    .toBe(`Models train slowly${C}\n\\section{Next}\nMore text here.\n`);
  expect(find("Models train quickly.% note\nNext sentence here.\n", "quickly"))
    .toBe(`Models train quickly${C}.% note\nNext sentence here.\n`);
  expect(find("Intro.\n\nModels train fast\n\nNext para.\n", "Models")).toBe(`Intro.\n\nModels train fast${C}\n\nNext para.\n`);
  expect(find("Models train fast", "Models")).toBe(`Models train fast${C}`);
  expect(find("Models train fast\r\n\r\nNext para.\r\n", "Models")).toBe(`Models train fast${C}\r\n\r\nNext para.\r\n`);
  expect(find("Models train \\emph{fast}\n", "Models")).toBe(`Models train \\emph{fast}${C}\n`);
  expect(find("Line one of a verse \\\\\nsecond line % note\n\nNext.\n", "verse"))
    .toBe(`Line one of a verse \\\\\nsecond line${C} % note\n\nNext.\n`);
});

test("rule B never leaves the range: selections", () => {
  expect(sel("A b.\nWe train models fast on GPUs. Then.\n", "train models")).toBe(`A b.\nWe train models${C} fast on GPUs. Then.\n`);
  expect(sel("Models train slowly\n\\section{Next}\nMore text here.\n", "Models train slowly\n\\section{Next}\nMore text here."))
    .toBe(`Models train slowly${C}\n\\section{Next}\nMore text here.\n`);
  expect(sel("We use tools, etc. Then.\n", "We use tools, etc.")).toBe(`We use tools, etc.${C} Then.\n`);
  expect(sel("Models train fast.~\\cite{a} Then.\n", "Models train fast.~\\cite{a}")).toBe("Models train fast.~\\cite{a,NEW} Then.\n");
  expect(sel("Models are \\emph{really fast.} Next.\n", "\\emph{really fast.}")).toBe(`Models are \\emph{really fast.}${C} Next.\n`);
});

// ---------------------------------------------------------------- scan flow: the reviewer's snippet

const SNIP = `\\begin{document}
We use tools, etc. Next sentence one here.

This was shown by Smith et al. Next sentence two here.

Models are \\emph{really fast.} Next sentence three here.

Models train quickly.% note
Next sentence four here.

The energy is
\\[ E = mc^2. \\]
Next sentence five here.

\\begin{itemize}
\\item Fast training
\\item Low memory
\\end{itemize}
This shows gains.

Models train slowly
\\section{Next}
More text here.

Models train fast~\\citep[p.~3]{a}. Then more.
\\end{document}
`;
// The real scanner's sentences for SNIP (flatten_map + all_sentences), 1-based lines.
const SENTS: [string, number, string, string][] = [
  ["We use tools, etc. Next sentence one here.", 2, "one here.", `one here${C}.`],
  ["This was shown by Smith et al. Next sentence two here.", 4, "two here.", `two here${C}.`],
  ["Models are really fast. Next sentence three here.", 6, "three here.", `three here${C}.`],
  ["Models train quickly.", 8, "quickly.%", `quickly${C}.%`],
  ["Next sentence four here.", 9, "four here.", `four here${C}.`],
  ["The energy is", 11, "energy is\n", `energy is${C}\n`],
  ["Next sentence five here.", 13, "five here.", `five here${C}.`],
  ["Fast training", 16, "Fast training\n", `Fast training${C}\n`],
  ["Low memory", 17, "Low memory\n", `Low memory${C}\n`],
  ["This shows gains.", 19, "gains.", `gains${C}.`],
  ["Models train slowly", 21, "slowly\n", `slowly${C}\n`],
  ["More text here.", 23, "More text here.", `More text here${C}.`],
  ["Models train fast.", 25, "[p.~3]{a}.", "[p.~3]{a,NEW}."],
  ["Then more.", 25, "Then more.", `Then more${C}.`],
];

test("scan: every scanner sentence of the snippet lands in its own sentence", () => {
  for (const [s, line, from, to] of SENTS) {
    expect(scan(SNIP, s, line), s).toBe(SNIP.replace(from, to));
  }
});

test("scan: located once on the snapshot, then mapped through later edits", () => {
  const log = new ChangeLog();
  const snapVersion = 3;
  // Edits made while the scan ran: a line typed at the top, a word typed inside the target sentence.
  log.record("u", 4, [{ rangeOffset: 0, rangeLength: 0, text: "% added\n" }]);
  let live = "% added\n" + SNIP;
  const inside = live.indexOf("Low memory") + 4;
  log.record("u", 5, [{ rangeOffset: inside, rangeLength: 0, text: "peak " }]);
  live = live.slice(0, inside) + "peak " + live.slice(inside);
  const r = locate(SNIP, "Low memory", { line: 16 }, { maxLineDist: 3, fuzzy: true })!;
  const mapped = log.map("u", snapVersion, r)!;
  expect(live.slice(mapped.start, mapped.end)).toBe("Low peak memory");
  expect(put(live, insertionPoint(live, mapped))).toBe(live.replace("Low peak memory\n", `Low peak memory${C}\n`));
});

test("scan: cleaned scanner text (math, macros, ~, \\%, accents) is found exactly", () => {
  const src = "Intro.\nTransformers scale to $10^9$ parameters and \\emph{beyond} in practice.\n";
  expect(scan(src, "Transformers scale to parameters and beyond in practice.", 2))
    .toBe(src.replace("practice.", `practice${C}.`));
  const fig = "Large \\textbf{models}, e.g.~GPT, improve accuracy by 5\\% on hard tasks~\\cite{x} as shown in Fig.~\\ref{f1}.\nNext one.\n";
  expect(scan(fig, "Large models, e.g. GPT, improve accuracy by 5% on hard tasks as shown in Fig..", 1))
    .toBe(fig.replace("\\ref{f1}.", `\\ref{f1}${C}.`));
  const acc = "We use \\(O(n)\\) memory and caf\\'e-style na\\\"ive heuristics.\nNext.\n";
  const r = locate(acc, "We use memory and cafe-style naive heuristics.", { line: 0 }, { maxLineDist: 3, fuzzy: false });
  expect(r).not.toBeNull();
  expect(r!.approx).toBe(false);
  expect(put(acc, insertionPoint(acc, r!))).toBe(acc.replace("heuristics.", `heuristics${C}.`));
});

test("scan: exact match is restricted to the issue's line region", () => {
  const far = "Same words here.\n" + "filler line.\n".repeat(25) + "Other text.\n";
  expect(locate(far, "Same words here.", { line: 25 }, { maxLineDist: 3, fuzzy: false })).toBeNull();
  const two = "Same words here.\n" + "filler line.\n".repeat(10) + "Same words here.\n";
  const r = locate(two, "Same words here.", { line: 11 }, { maxLineDist: 3, fuzzy: false })!;
  expect(r.start).toBe(two.lastIndexOf("Same"));
});

// ---------------------------------------------------------------- tracked ranges through the whole insert flow

test("find flow: the tracked range survives typing and repeated inserts merge into {a,b,c}", () => {
  let text = "Intro.\n\nModels train fast. Then more.\n";
  const tr = new RangeTracker();
  const s = sentenceAt(text, text.indexOf("train"));
  const id = tr.add("u", s);
  const edit = (off: number, len: number, ins: string) => {
    text = text.slice(0, off) + ins + text.slice(off + len);
    tr.apply("u", [{ rangeOffset: off, rangeLength: len, text: ins }]);
  };
  edit(0, 0, "New first line.\n"); // typed above
  edit(text.indexOf(". Then") + 1, 0, " Typed after"); // typed right after the period: not part of the range
  for (const k of ["a", "b", "c"]) {
    const p = citePosition(text, "Models train fast.", tr.get(id), { offset: 0 })!;
    expect(p.approx).toBe(false);
    const e = citeEdit(text, p.at, k)!;
    tr.expectInsert("u", e.start);
    edit(e.start, e.end - e.start, e.newText);
  }
  expect(text).toBe("New first line.\nIntro.\n\nModels train fast~\\cite{a,b,c}. Typed after Then more.\n");
});

test("find flow with a selection: repeated inserts merge", () => {
  let text = "We train models fast on GPUs. Then.\n";
  const tr = new RangeTracker();
  const start = text.indexOf("train");
  const id = tr.add("u", { start, end: start + "train models".length });
  for (const k of ["a", "b"]) {
    const p = citePosition(text, "train models", tr.get(id), {})!;
    const e = citeEdit(text, p.at, k)!;
    tr.expectInsert("u", e.start);
    text = text.slice(0, e.start) + e.newText + text.slice(e.end);
    tr.apply("u", [{ rangeOffset: e.start, rangeLength: 0, text: e.newText }]);
  }
  expect(text).toBe("We train models~\\cite{a,b} fast on GPUs. Then.\n");
});

test("a tracked range whose words are gone falls back to approximate relocation", () => {
  const text = "Totally unrelated words here. Models train fast. End.\n";
  const p = citePosition(text, "Models train fast.", { start: 0, end: 29 }, { offset: 30 })!;
  expect(p.approx).toBe(true);
  expect(put(text, p.at)).toBe(`Totally unrelated words here. Models train fast${C}. End.\n`);
});

// ---------------------------------------------------------------- rule C: last-resort fuzzy relocation

test("F3: fuzzy relocation never ends in the next sentence that repeats the last word", () => {
  const old = "One two three four five six seven eight nine ten eleven twelve.";
  const t1 = "Prev here.\nOne two three four six seven eight nine ten eleven twelve. Twelve more.\n";
  expect(approx(t1, old, { line: 1 })).toBe(t1.replace("twelve.", `twelve${C}.`));
  const t2 = "Prev.\nWe train the model on big data. More data helps.\n";
  expect(approx(t2, "We train the model on large data.", { line: 1 })).toBe(t2.replace("big data.", `big data${C}.`));
  const t3 = "Prev.\nWe train the new model on data. The model is fast.\n";
  expect(approx(t3, "We train the model on the data.", { line: 1 })).toBe(t3.replace("on data.", `on data${C}.`));
  const t4 = "Prev here.\nOne two three four five six seven eight nine ten eleven twelve. Next sentence starts.\n";
  expect(approx(t4.replace("five ", ""), old, { line: 1 })).toBe(t4.replace("five ", "").replace("twelve.", `twelve${C}.`));
});

test("fuzzy: one word changed, deleted or inserted does not shift the cite", () => {
  const prev = "Prev here.\n";
  const next = " Next one.\n";
  const old = "One two three four five six seven eight nine ten eleven twelve.";
  const cases = [
    "One two three four five six seven eight nine ten eleven TWELFTH.",
    "One two three four six seven eight nine ten eleven twelve.",
    "One two three four five NEW six seven eight nine ten eleven twelve.",
    "One two three four five six seven eight nine ten eleven NEW twelve.",
    "One two three four five six seven eight nine ten eleven twelve extra.",
  ];
  for (const body of cases) {
    const t = prev + body + next;
    const p = citePosition(t, old, null, { line: 1 })!;
    expect(p.approx, body).toBe(true);
    expect(put(t, p.at), body).toBe(prev + body.replace(/\.$/, `${C}.`) + next);
  }
});

test("fuzzy is bounded to the paragraph around the hint", () => {
  const old = "One two three four five six seven eight nine ten eleven twelve.";
  const t = "One two three four six seven eight nine ten eleven twelve.\n\nOther paragraph here.\n";
  expect(approx(t, old, { line: 2 })).toBeNull();
  const items = "\\begin{itemize}\n\\item Fast training on GPUs\n\\item Low memory use overall\n\\end{itemize}\n";
  expect(approx(items, "Low memory used overall", { line: 2 })).toBe(items.replace("overall\n", `overall${C}\n`));
});

test("fuzzy rejects a reordered sentence with the same words, and deleted sentences", () => {
  const t = "Prev.\nThe model of the paper is in the results of the table.\n";
  expect(approx(t, "The results of the model in the paper are in the table.", { line: 1 })).toBeNull();
  expect(approx("Completely different text here.", "Models train fast.", { offset: 0 })).toBeNull();
  expect(citePosition("x", "  ", null, { offset: 0 })).toBeNull();
});

test("identical sentences: nearest to the hint wins", () => {
  const t = "Same words here.\n\nmiddle text.\n\nSame words here.\n";
  const second = t.lastIndexOf("Same");
  expect(citePosition(t, "Same words here.", null, { offset: second + 2 })!.at).toBe(t.length - 2);
  expect(citePosition(t, "Same words here.", null, { offset: 1 })!.at).toBe(15);
  expect(citePosition(t, "Same words here.", null, { line: 4 })!.at).toBe(t.length - 2);
});

test("astral characters and unicode letters", () => {
  const t = "Emoji \u{1D4D0}\u{1D4D1} café naïve 😀 works.";
  const r = locate(t, "emoji \u{1D4D0}\u{1D4D1} café naïve works.", { offset: 0 })!;
  expect(r.start).toBe(0);
  expect(insertionPoint(t, r)).toBe(t.length - 1);
});

// ---------------------------------------------------------------- performance

test("~200 KB document stays fast", () => {
  const para = "We train large language models on \\emph{web} data with $O(n)$ memory~\\cite{a,b} and see Fig.~\\ref{f}. % note\n";
  let t = "";
  let i = 0;
  while (t.length < 200_000) t += para.replace("web", "web" + i++) + (i % 5 === 0 ? "\n" : "");
  const target = `web${i - 3}}`;
  const line = t.slice(0, t.indexOf(target)).split("\n").length - 1;
  const lines = Array.from({ length: 20 }, (_, k) => t.slice(0, t.indexOf(`web${i - 3 - k}}`)).split("\n").length - 1);
  const idx = new DocIndex(t);
  let t0 = performance.now();
  for (let k = 0; k < 20; k++) {
    const r = locate(idx, `We train large language models on web${i - 3 - k} data with memory and see Fig.`, { line: lines[k] }, { maxLineDist: 3, fuzzy: true });
    expect(r).not.toBeNull();
    insertionPoint(t, r!);
  }
  const scanMs = performance.now() - t0;
  t0 = performance.now();
  expect(citePosition(t, "Totally different words nowhere in this document at all.", null, { line: 1500 })).toBeNull();
  expect(citePosition(t, `We train huge language models on web${i - 3} data with memory and see Fig.`, null, { line })).not.toBeNull();
  const fallbackMs = performance.now() - t0;
  const tr = new RangeTracker();
  for (let k = 0; k < 100; k++) tr.add("u", { start: k * 1000, end: k * 1000 + 100 });
  t0 = performance.now();
  for (let k = 0; k < 2000; k++) tr.apply("u", [{ rangeOffset: 50_000 + k, rangeLength: 0, text: "x" }]);
  const trackMs = performance.now() - t0;
  expect(scanMs).toBeLessThan(500);
  expect(fallbackMs).toBeLessThan(300);
  expect(trackMs).toBeLessThan(200);
});

// ---------------------------------------------------------------- round 5: multi-sentence brace groups, ellipsis

const txt = (t: string, at: string) => sentenceAt(t, t.indexOf(at)).text;

test("find inside a multi-sentence group (\\added, \\textcolor) stays in the cursor's sentence", () => {
  const a = "Pre here. \\added{We train fast. We also scale well.} Post here.\n";
  expect(find(a, "train")).toBe(`Pre here. \\added{We train fast${C}. We also scale well.} Post here.\n`);
  expect(find(a, "scale")).toBe(`Pre here. \\added{We train fast. We also scale well${C}.} Post here.\n`);
  expect(txt(a, "Post")).toBe("Post here.");
  expect(find(a, "Post")).toBe(`Pre here. \\added{We train fast. We also scale well.} Post here${C}.\n`);
  expect(txt(a, "Pre")).toBe("Pre here.");
  const tc = "Pre here. \\textcolor{blue}{We train fast. We also scale well.} Post here.\n";
  expect(find(tc, "also")).toBe(`Pre here. \\textcolor{blue}{We train fast. We also scale well${C}.} Post here.\n`);
});

test("find inside {\\color ...} with three sentences", () => {
  const t = "{\\color{blue} We train fast. We also scale well. Third one here.}\n";
  expect(txt(t, "scale")).toBe("We also scale well.");
  expect(find(t, "scale")).toBe(`{\\color{blue} We train fast. We also scale well${C}. Third one here.}\n`);
  expect(find(t, "Third")).toBe(`{\\color{blue} We train fast. We also scale well. Third one here${C}.}\n`);
});

test("nested groups: the innermost multi-sentence group around the cursor wins", () => {
  const t = "Intro. \\textit{First claim here. Second \\emph{claim} holds.} Done.\n";
  expect(find(t, "First")).toBe(`Intro. \\textit{First claim here${C}. Second \\emph{claim} holds.} Done.\n`);
  expect(find(t, "claim}")).toBe(`Intro. \\textit{First claim here. Second \\emph{claim} holds${C}.} Done.\n`);
  const n = "\\added{\\textit{A one. B two.} C three.}\n";
  expect(find(n, "B two")).toBe(`\\added{\\textit{A one. B two${C}.} C three.}\n`);
  expect(find(n, "C three")).toBe(`\\added{\\textit{A one. B two.} C three${C}.}\n`);
  expect(find("Models train fast\\footnote{On GPUs. Really.}. Next.\n", "GPUs"))
    .toBe(`Models train fast\\footnote{On GPUs${C}. Really.}. Next.\n`);
});

test("single-sentence groups and cite keys with dots are not split", () => {
  expect(find("Models are \\emph{really fast.} Next sentence here.\n", "Models"))
    .toBe(`Models are \\emph{really fast.} Next sentence here${C}.\n`);
  expect(find("As shown~\\cite{smith.2020}. Next.\n", "shown")).toBe("As shown~\\cite{smith.2020,NEW}. Next.\n");
  expect(find("See Sec.~\\ref{sec.intro} for more. Next.\n", "See")).toBe(`See Sec.~\\ref{sec.intro} for more${C}. Next.\n`);
  expect(find("Models train fast~\\citep[Thm.~2]{a.b}. Then.\n", "train")).toBe("Models train fast~\\citep[Thm.~2]{a.b,NEW}. Then.\n");
});

test("ellipsis: the cite goes before it", () => {
  expect(find("We wait... Then more.\n", "wait")).toBe(`We wait${C}... Then more.\n`);
  expect(find("We wait...", "wait")).toBe(`We wait${C}...`);
  expect(sel("Then we wait... and go on.\n", "Then we wait...")).toBe(`Then we wait${C}... and go on.\n`);
});
