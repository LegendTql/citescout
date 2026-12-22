// @vitest-environment jsdom
import { test, expect, vi } from "vitest";
import { SentenceTrack, findSentence, placeCite } from "../src/core/place";

const FAST = { waitMs: 30 };

function editor(lines: string[]): Element[] {
  document.body.innerHTML =
    `<div class="cm-content" contenteditable="true">${lines.map((l) => `<div class="cm-line">${l}</div>`).join("")}</div>`;
  return Array.from(document.querySelectorAll(".cm-line"));
}
const rendered = () => Array.from(document.querySelectorAll(".cm-line")).map((l) => l.textContent).join("\n");
/** What a file switch does: CodeMirror renders new .cm-line nodes with the file's text. */
const switchFile = (lines: string[]) => editor(lines);
function caret(node: Node, offset: number) {
  const r = document.createRange();
  r.setStart(node, offset);
  r.collapse(true);
  document.getSelection()!.removeAllRanges();
  document.getSelection()!.addRange(r);
}
/** execCommand stub that edits the text node like the browser would (when `apply`). */
function withExec(apply = true) {
  const calls: Array<{ text: string; at: string }> = [];
  (document as any).execCommand = vi.fn((_c: string, _u: boolean, text: string) => {
    const r = document.getSelection()!.getRangeAt(0);
    calls.push({ text, at: r.startContainer.textContent!.slice(0, r.startOffset) });
    if (apply && r.startContainer === r.endContainer && r.startContainer.nodeType === 3) {
      const t = r.startContainer as Text;
      t.data = t.data.slice(0, r.startOffset) + text + t.data.slice(r.endOffset);
    }
    return true;
  });
  return { calls };
}

test("placeCite puts the cite at the end of the slot's span and updates sentenceNow", async () => {
  editor(["We use Raft for consensus and", "Paxos for logging, as shown."]);
  const sentence = "We use Raft for consensus and\nPaxos for logging, as shown.";
  const track = new SentenceTrack(sentence);
  const { calls } = withExec();
  expect(await placeCite(document, track, [7, 11], "raft14", FAST)).toBe("inserted");
  expect(calls).toEqual([{ text: "~\\cite{raft14}", at: "We use Raft" }]);
  expect(track.now).toBe("We use Raft~\\cite{raft14} for consensus and\nPaxos for logging, as shown.");
});

test("placeCite: span missing or covering the sentence goes before the final punctuation", async () => {
  const s = "Raft is a consensus algorithm.";
  for (const span of [undefined, null, [0, s.length], [0, 5000]] as const) {
    editor([s]);
    const { calls } = withExec();
    expect(await placeCite(document, new SentenceTrack(s), span as any, "k", FAST)).toBe("inserted");
    expect(calls).toEqual([{ text: "~\\cite{k}", at: "Raft is a consensus algorithm" }]);
  }
});

test("second Insert after a file switch (new .cm-line nodes, first cite in the text) merges into \\cite{a,b}", async () => {
  const s = "We use Raft for consensus.";
  editor([s]);
  const track = new SentenceTrack(s);
  const { calls } = withExec();
  expect(await placeCite(document, track, [7, 11], "a", FAST)).toBe("inserted");
  expect(rendered()).toBe("We use Raft~\\cite{a} for consensus.");
  switchFile(["\\begin{document}", "We use Raft~\\cite{a} for consensus.", "\\end{document}"]);
  expect(await placeCite(document, track, [7, 11], "b", FAST)).toBe("inserted");
  expect(calls[1]).toEqual({ text: ",b", at: "We use Raft~\\cite{a" });
  expect(rendered()).toContain("We use Raft~\\cite{a,b} for consensus.");
  expect(rendered()).not.toContain("~\\cite{a}~\\cite{b}");
  expect(track.now).toBe("We use Raft~\\cite{a,b} for consensus.");
  // a third key, and the same key again
  switchFile(["We use Raft~\\cite{a,b} for consensus."]);
  expect(await placeCite(document, track, [7, 11], "c", FAST)).toBe("inserted");
  expect(track.now).toBe("We use Raft~\\cite{a,b,c} for consensus.");
  switchFile([track.now]);
  expect(await placeCite(document, track, [7, 11], "a", FAST)).toBe("already");
});

test("whole-sentence span: the second key merges too", async () => {
  const s = "Raft is good.";
  editor([s]);
  const track = new SentenceTrack(s);
  withExec();
  expect(await placeCite(document, track, [0, s.length], "a", FAST)).toBe("inserted");
  switchFile([track.now]);
  expect(await placeCite(document, track, [0, s.length], "b", FAST)).toBe("inserted");
  expect(track.now).toBe("Raft is good~\\cite{a,b}.");
});

test("slot offsets are mapped through the applied edits (a later slot moves right)", async () => {
  const s = "Raft is fast and Paxos is slow.";
  editor([s]);
  const track = new SentenceTrack(s);
  withExec();
  expect(await placeCite(document, track, [0, 4], "r", FAST)).toBe("inserted");
  switchFile([track.now]);
  const { calls } = withExec();
  expect(await placeCite(document, track, [17, 22], "p", FAST)).toBe("inserted");
  expect(calls[0]!.at).toBe("Raft~\\cite{r} is fast and Paxos");
});

test("the sentence is missing from the rendered lines: nothing inserted", async () => {
  editor(["Something else entirely.", "\\end{document}"]);
  const { calls } = withExec();
  const track = new SentenceTrack("Raft is good.");
  expect(await placeCite(document, track, undefined, "k", FAST)).toBe("not-found");
  expect(calls).toEqual([]);
  expect(track.now).toBe("Raft is good.");
});

test("a caret sitting in \\end{document} is never used", async () => {
  const ls = editor(["\\end{document}"]);
  caret(ls[0]!.firstChild!, ls[0]!.textContent!.length);
  (document.querySelector(".cm-content") as HTMLElement).focus();
  const { calls } = withExec();
  expect(await placeCite(document, new SentenceTrack("Raft is good."), undefined, "k", FAST)).toBe("not-found");
  expect(calls).toEqual([]);
  // and when the sentence is there, the caret is still not where the cite goes
  const ls2 = editor(["Raft is good.", "\\end{document}"]);
  caret(ls2[1]!.firstChild!, ls2[1]!.textContent!.length);
  const w = withExec();
  expect(await placeCite(document, new SentenceTrack("Raft is good."), undefined, "k", FAST)).toBe("inserted");
  expect(w.calls).toEqual([{ text: "~\\cite{k}", at: "Raft is good" }]);
  expect(rendered()).toBe("Raft is good~\\cite{k}.\n\\end{document}");
});

test("two matches: nothing inserted, even if one is nearer", async () => {
  const ls = editor(["Raft is good.", "In between.", "Raft is good."]);
  caret(ls[2]!.firstChild!, 5);
  const { calls } = withExec();
  expect(await placeCite(document, new SentenceTrack("Raft is good."), undefined, "k", FAST)).toBe("not-found");
  expect(calls).toEqual([]);
});

test("whitespace-equivalent match across a soft line break", async () => {
  // sent with a space; the source has a line break there
  editor(["Intro line.", "We use Raft for", "consensus and Paxos.", "\\end{document}"]);
  const s = "We use Raft for consensus and Paxos.";
  expect(findSentence(document, s).kind).toBe("one");
  const { calls } = withExec();
  expect(await placeCite(document, new SentenceTrack(s), [7, 11], "r", FAST)).toBe("inserted");
  expect(calls).toEqual([{ text: "~\\cite{r}", at: "We use Raft" }]);
  // and the other way: sent with "\n", rendered on one line with spaces and a tab
  editor(["We use Raft  for\tconsensus."]);
  const s2 = "We use Raft\nfor consensus.";
  const w = withExec();
  expect(await placeCite(document, new SentenceTrack(s2), [7, 11], "r", FAST)).toBe("inserted");
  expect(w.calls).toEqual([{ text: "~\\cite{r}", at: "We use Raft" }]);
  // an offset after the break maps into the second line
  editor(["We use Raft for", "consensus and Paxos."]);
  const w2 = withExec();
  expect(await placeCite(document, new SentenceTrack(s), [0, s.length], "q", FAST)).toBe("inserted");
  expect(w2.calls).toEqual([{ text: "~\\cite{q}", at: "consensus and Paxos" }]);
});

test("post-check: the editor did not show the new text -> 'unverified', sentenceNow unchanged", async () => {
  editor(["Raft is good."]);
  withExec(false);
  const track = new SentenceTrack("Raft is good.");
  expect(await placeCite(document, track, undefined, "k", FAST)).toBe("unverified");
  expect(track.now).toBe("Raft is good.");
  expect(track.edits).toEqual([]);
});

test("execCommand refusing is 'refused' and the sentence is left alone", async () => {
  editor(["Raft is good."]);
  (document as any).execCommand = vi.fn(() => false);
  const track = new SentenceTrack("Raft is good.");
  expect(await placeCite(document, track, undefined, "k", FAST)).toBe("refused");
  expect(track.now).toBe("Raft is good.");
});

test("findSentence: exact first, then whitespace-equivalent; many / none", () => {
  editor(["a b", "a  b"]);
  expect(findSentence(document, "a b").kind).toBe("one"); // exact wins over the looser second line
  editor(["x a b y", "a  b"]);
  expect(findSentence(document, "a b").kind).toBe("one");
  editor(["a b", "a b"]);
  expect(findSentence(document, "a b").kind).toBe("many");
  expect(findSentence(document, "zzz").kind).toBe("none");
  document.body.innerHTML = "<p>no editor</p>";
  expect(findSentence(document, "a").kind).toBe("none");
});

// ---- scan cards: the sentence is the scanner's cleaned text ----
const SRC = "We use \\emph{Raft}~\\ref{fig:a} with $x$ nodes to agree.";
const CLEAN = "We use Raft with nodes to agree.";

test("cleaned sentence (\\emph, $x$, ~, \\ref in the source) is located; the cite lands before the final period", async () => {
  editor(["\\section{Intro}", SRC, "", "Other text."]);
  const { calls } = withExec();
  const track = new SentenceTrack(CLEAN, true);
  expect(await placeCite(document, track, [0, 3], "raft14", FAST)).toBe("inserted");
  expect(calls).toEqual([{ text: "~\\cite{raft14}", at: "We use \\emph{Raft}~\\ref{fig:a} with $x$ nodes to agree" }]);
  expect(rendered()).toContain("nodes to agree~\\cite{raft14}.");
});

test("cleaned sentence: a second Insert from the same card merges into \\cite{a,b}", async () => {
  editor([SRC]);
  const { calls } = withExec();
  const track = new SentenceTrack(CLEAN, true);
  expect(await placeCite(document, track, null, "a", FAST)).toBe("inserted");
  // a file switch re-renders the lines
  switchFile([rendered()]);
  expect(await placeCite(document, track, null, "b", FAST)).toBe("inserted");
  expect(rendered()).toContain("nodes to agree~\\cite{a,b}.");
  expect(rendered().match(/\\cite/g)).toHaveLength(1);
  expect(calls).toHaveLength(2);
});

test("cleaned sentence: the same words twice in the rendered text -> nothing inserted", async () => {
  editor([SRC, "Elsewhere.", "We use Raft with nodes to agree."]);
  const { calls } = withExec();
  const before = rendered();
  expect(await placeCite(document, new SentenceTrack(CLEAN, true), null, "k", FAST)).toBe("not-found");
  expect(calls).toHaveLength(0);
  expect(rendered()).toBe(before);
});

test("cleaned sentence: not in the rendered lines -> not-found, no edit; no fuzzy guess for a near match", async () => {
  editor(["Completely different text here."]);
  const { calls } = withExec();
  expect(await placeCite(document, new SentenceTrack(CLEAN, true), null, "k", FAST)).toBe("not-found");
  editor(["We use Raft with nodes to agree on logs."]); // the sentence is only the start of a longer one
  expect(await placeCite(document, new SentenceTrack(CLEAN, true), null, "k", FAST)).toBe("not-found");
  editor(["Moreover we use Raft with nodes to agree."]); // ... or only the end of a longer one
  expect(await placeCite(document, new SentenceTrack(CLEAN, true), null, "k", FAST)).toBe("not-found");
  editor(["Done before. We use Raft with nodes to agree."]); // but a sentence after another one is fine
  expect(await placeCite(document, new SentenceTrack(CLEAN, true), null, "k", FAST)).toBe("inserted");
  expect(calls).toHaveLength(1); // only the last, whole-sentence case edited anything
});

test("cleaned sentence: an unverified edit is reported", async () => {
  editor([SRC]);
  withExec(false);
  expect(await placeCite(document, new SentenceTrack(CLEAN, true), null, "k", FAST)).toBe("unverified");
});
