import { test, expect } from "vitest";
import { sentenceAt, citeEdit, bibFiles, appendBib } from "../src/core/latex";
import { toDiagnostics } from "../src/core/diagnostics";
import { messageForError } from "../src/core/messages";
import { renderFindHtml } from "../src/core/render";
import { ApiError, JobFailed, ServerDown, Timeout, Unauthorized } from "@citescout/shared";
import type { FindResult, ScanResult } from "@citescout/shared";

type Edit = { start: number; end: number; newText: string } | null;
const apply = (t: string, e: Edit) => (e ? t.slice(0, e.start) + e.newText + t.slice(e.end) : t);

test("sentenceAt ignores e.g. and et al.", () => {
  const t = "First one. We use LRU, e.g. in caches, as in Smith et al. and Fig. 3. Next here.";
  const s = sentenceAt(t, t.indexOf("caches"));
  expect(s.text).toBe("We use LRU, e.g. in caches, as in Smith et al. and Fig. 3.");
  expect(t.slice(s.start, s.end)).toBe(s.text);
  expect(sentenceAt(t, t.indexOf("Next")).text).toBe("Next here.");
});

test("sentenceAt does not split inside \\cite and splits on blank line", () => {
  const t = "A \\cite{smith.2020 } b. C\n\nHeading words\n\nD.";
  expect(sentenceAt(t, 3).text).toBe("A \\cite{smith.2020 } b.");
  expect(sentenceAt(t, t.indexOf("C")).text).toBe("C");
  expect(sentenceAt(t, t.indexOf("Heading")).text).toBe("Heading words");
});

test("sentenceAt with 𝜇s and CJK", () => {
  const t = "Latency is 5 𝜇s here. 我们使用缓存! 下一句。 Done?";
  const s = sentenceAt(t, t.indexOf("𝜇") + 2);
  expect(s.text).toBe("Latency is 5 𝜇s here.");
  expect(sentenceAt(t, t.indexOf("缓存")).text).toBe("我们使用缓存!");
  expect(sentenceAt(t, t.length).text).toBe("Done?");
});

test("citeEdit merges into adjacent \\citep{a}", () => {
  const t = "x \\citep{a}.";
  expect(apply(t, citeEdit(t, 11, "b"))).toBe("x \\citep{a,b}.");
  expect(apply("x \\cite{a} ~", citeEdit("x \\cite{a} ~", 12, "b"))).toBe("x \\cite{a,b} ~");
  expect(apply(t, citeEdit(t, 12, "b"))).toBe("x \\citep{a,b}.");
});

test("citeEdit returns null when key present", () => {
  expect(citeEdit("x \\citet{a, b}.", 14, "b")).toBeNull();
});

test("citeEdit inserts ~\\cite before the final period", () => {
  expect(apply("We use LRU.", citeEdit("We use LRU.", 11, "k"))).toBe("We use LRU~\\cite{k}.");
  expect(apply("We use LRU", citeEdit("We use LRU", 10, "k"))).toBe("We use LRU~\\cite{k}");
});

test("bibFiles reads \\bibliography and \\addbibresource, skips comments", () => {
  const src = "\\bibliography{a,b}\n% \\bibliography{c}\n\\addbibresource{x.bib} % \\addbibresource{y.bib}\n50\\% \\bibliography{d.bib}";
  expect(bibFiles(src)).toEqual(["a.bib", "b.bib", "x.bib", "d.bib"]);
});

test("appendBib skips an existing key", () => {
  const e = "@inproceedings{k1,\n title={T}\n}";
  expect(appendBib("@article{k1, title={x}}\n", e)).toBeNull();
  expect(appendBib("@article{k0, title={x}}\n\n\n", e)).toBe("@article{k0, title={x}}\n\n" + e + "\n");
  expect(appendBib("", e)).toBe(e + "\n");
});

test("toDiagnostics maps kinds to severities and 0-based lines", () => {
  const kinds = ["missing_citation", "cite_not_found", "cite_metadata_mismatch",
    "cite_unsupported", "cite_unverified", "cite_not_a_paper"];
  const r = {
    schema_version: "1", request_id: "r", summary: {}, notes: [], cost: { tokens: 0, seconds: 0 },
    issues: kinds.map((kind, i) => ({
      file: "main.tex", line: i + 1, section: "s", sentence: "S", kind,
      cite_key: null, details: ["why"], slots: [],
    })),
  } as unknown as ScanResult;
  const d = toDiagnostics(r);
  expect(d.map((x) => x.severity)).toEqual(
    ["information", "warning", "warning", "warning", "hint", "hint"]);
  expect(d.map((x) => x.line)).toEqual([0, 1, 2, 3, 4, 5]);
  expect(d[1]!.code).toBe("cite_not_found");
  expect(d[1]!.file).toBe("main.tex");
  expect(d[1]!.message).toContain("why");
  expect(d[1]!.issue).toBe(r.issues[1]);
});

test("messageForError ServerDown/Unauthorized/over_cap/Timeout/other", () => {
  const u = "http://127.0.0.1:47321";
  expect(messageForError(new ServerDown(), u)).toBe(
    "CiteScout server not reachable at http://127.0.0.1:47321 — run `citescout serve`.");
  expect(messageForError(new Unauthorized(), u)).toBe(
    "CiteScout rejected the token — run `citescout serve --show-token` and set it with 'CiteScout: Set token'.");
  expect(messageForError(new JobFailed("over_cap", "x"), u)).toBe(
    "Scan stopped: it would exceed the paid-call cap. Lower max claims or raise the cap.");
  expect(messageForError(new Timeout(), u)).toBe(
    "CiteScout server at http://127.0.0.1:47321 did not answer in time — it may be busy; try again.");
  expect(messageForError(new ApiError("bad", "boom", 400), u)).toBe("CiteScout: boom");
  expect(messageForError(new JobFailed("x", "failed"), u)).toBe("CiteScout: failed");
  expect(messageForError("weird", u)).toBe("CiteScout: weird");
});

const cand = (o: Record<string, unknown> = {}) => ({
  key: "k", title: "T", authors: [], year: 2020, venue: "OSDI", ccf_tier: "A", tier: "ccf",
  doi: null, arxiv_id: null, url: "https://x.org/p", cite_key: "smith20", verdict: "strong",
  evidence: { quote: "q", where: "abstract", url: null }, score: 1, bibtex: "@a{}",
  existing_bib_key: null, ...o,
});
const result = (slots: unknown[], sentence = "x") => ({
  schema_version: "1", request_id: "r", sentence, slots, cite_command: "", cost: { tokens: 0, seconds: 0 },
  degraded: [],
}) as unknown as FindResult;

test("renderFindHtml escapes and highlights astral anchor", () => {
  const evil = "<img src=x onerror=alert(1)>";
  const r = result([{
    id: "s1", anchor_text: "𝜇s <b>", span: [0, 1], kind: "term", need_min: 1, need_max: 1,
    status: "found",
    candidates: [
      cand({ title: evil, venue: evil, evidence: { quote: evil, where: "abstract", url: null },
        url: 'javascript:alert(1)', cite_key: 'a"onmouseover="x' }),
      cand({ url: 'https://x.org/?a=1&b="2"' }),
    ],
  }], "Latency of 𝜇s <b> & more");
  const h = renderFindHtml(r, "N0NCE");
  expect(h).toContain("Latency of <mark>𝜇s &lt;b&gt;</mark> &amp; more");
  expect(h).not.toContain("<img");
  expect(h).toContain("&lt;img src=x onerror=alert(1)&gt;");
  expect(h).not.toContain("javascript:");
  expect(h).toContain('href="https://x.org/?a=1&amp;b=&quot;2&quot;"');
  expect(h).toContain('data-key="a&quot;onmouseover=&quot;x"');
  expect(h).toContain('data-action="insert"');
  expect(h).toContain('data-action="reject"');
  expect(h).toContain('data-slot="s1"');
  expect(h).toContain("OSDI");
  expect(h).toMatch(/<script nonce="N0NCE">/);
  expect(h.match(/<script/g)!.length).toBe(1);
});

test("renderFindHtml zero slots message", () => {
  expect(renderFindHtml(result([]), "n")).toContain("No citation needed or found for this text.");
});

test("fix1: sentenceAt handles CRLF paragraph breaks", () => {
  const t = "Second para word\r\n\r\nThird one.";
  expect(sentenceAt(t, 3).text).toBe("Second para word");
  expect(sentenceAt(t, t.indexOf("Third")).text).toBe("Third one.");
});

test("fix1: appendBib only sees real entry keys, case-insensitively", () => {
  const e = "@misc{K1,\n title={T}\n}";
  expect(appendBib("@article{a,\n title={see @misc{k1, x}}\n}\n", e)).not.toBeNull();
  expect(appendBib("% @misc{k1,\n", e)).not.toBeNull();
  expect(appendBib("@string{k1 = {x}}\n@string{k1,\n", e)).not.toBeNull();
  expect(appendBib("  @Article{k1,\n  title={x}}\n", e)).toBeNull();
});

test("fix1: sentenceAt on ~200 KB doc is fast", () => {
  const t = "We use \\cite{a.b} caching, e.g. LRU. Next sentence here! ".repeat(3500);
  expect(t.length).toBeGreaterThan(190000);
  const t0 = performance.now();
  const s = sentenceAt(t, 100000);
  for (let i = 0; i < 5; i++) sentenceAt(t, 100000 + i);
  expect((performance.now() - t0) / 6).toBeLessThan(50);
  expect(s.text.endsWith(".") || s.text.endsWith("!")).toBe(true);
  expect(s.text.length).toBeLessThan(60);
  const para = t.replace(/(Next sentence here! ){5}/g, "$&\n\n");
  expect(sentenceAt(para, 100000).text.length).toBeLessThan(60);
});

test("fix1: sentenceAt ignores comments but not \\%", () => {
  const t = "% a comment. more\nReal one.";
  expect(sentenceAt(t, 20).text).toBe("Real one.");
  const u = "It is 5\\% faster. Next.";
  expect(sentenceAt(u, 3).text).toBe("It is 5\\% faster.");
  const v = "A b % note. here\nc d. E.";
  expect(sentenceAt(v, 2).text).toBe("A b % note. here\nc d.");
});

test("fix1: citeEdit empty cite and abbreviations", () => {
  expect(apply("x \\cite{}", citeEdit("x \\cite{}", 9, "b"))).toBe("x \\cite{b}");
  const t = "as in e.g.";
  expect(apply(t, citeEdit(t, t.length, "k"))).toBe("as in e.g.~\\cite{k}");
});

test("fix1: appendBib preserves CRLF", () => {
  expect(appendBib("@a{k0,\r\n x=1}\r\n", "@a{k1,\n x=2}")).toBe(
    "@a{k0,\r\n x=1}\r\n\r\n@a{k1,\r\n x=2}\r\n");
});

test("fix1: render CSP has no unsafe-inline", () => {
  const h = renderFindHtml(result([]), "nn");
  expect(h).not.toContain("unsafe-inline");
  expect(h).toContain("style-src 'nonce-nn'");
  expect(h).toContain('<style nonce="nn">');
});

const pageSlot = (o: Record<string, unknown>) => ({
  id: "s1", anchor_text: "", span: [0, 1], kind: "term", need_min: 1, need_max: 1,
  candidates: [], notes: [], page_suggestions: [], ...o,
});

test("renderFindHtml reuse_existing shows an Insert \\cite button with the existing key", () => {
  const h = renderFindHtml(result([pageSlot({ status: "reuse_existing", notes: ["existing key: raft14"] })]), "n");
  expect(h).toContain("Already in your bibliography: \\cite{raft14}");
  expect(h).toContain('data-action="reuse"');
  expect(h).toContain('data-key="raft14"');
  expect(h).toContain("Insert \\cite{raft14}");
  const h2 = renderFindHtml(result([pageSlot({ status: "reuse_existing",
    candidates: [cand({ existing_bib_key: "k9", cite_key: "other" })] })]), "n");
  expect(h2).toContain('data-action="reuse" data-slot="s1" data-key="k9"');
});

test("renderFindHtml author_must_supply has text and no buttons", () => {
  const h = renderFindHtml(result([pageSlot({ status: "author_must_supply", property: "our setup" })]), "n");
  expect(h).toContain("Only you can supply this: our setup");
  expect(h).not.toContain("<button");
  expect(renderFindHtml(result([pageSlot({ status: "none_needed" })]), "n")).not.toContain("<button");
});

test("renderFindHtml page suggestions: http(s) link only, Copy BibTeX, no Insert", () => {
  const h = renderFindHtml(result([pageSlot({ status: "needs_non_paper_source", page_suggestions: [
    { title: "Good <b>", url: "https://x.org/a", raw_reference: "r", times_cited: 3, bibtex: "@misc{a}" },
    { title: "Evil", url: "javascript:alert(1)", raw_reference: "r", times_cited: 1, bibtex: "@misc{b}" },
  ] })]), "n");
  expect(h).toContain('href="https://x.org/a"');
  expect(h).toContain("Good &lt;b&gt;");
  expect(h).not.toContain("javascript:");
  expect(h).toContain("Evil");
  expect(h.match(/data-action="copybib"/g)!.length).toBe(2);
  expect(h).toContain('data-key="1"');
  expect(h).not.toContain('data-action="insert"');
});

test("renderFindHtml identity and property tags on candidates", () => {
  const h = renderFindHtml(result([pageSlot({ status: "found", candidates: [
    cand({ identity: "verified", property_confirmed: false })] })]), "n");
  expect(h).toContain("identity verified");
  expect(h).toContain("not confirmed from the abstract");
  const h2 = renderFindHtml(result([pageSlot({ status: "found", candidates: [cand()] })]), "n");
  expect(h2).not.toContain("identity verified");
  expect(h2).not.toContain("not confirmed");
});

test("renderFindHtml shows slot notes, check_needed text and the unverified tag", () => {
  const h = renderFindHtml(result([pageSlot({ status: "check_needed",
    notes: ["ambiguous: 'CFS' names two different works; both are listed"],
    candidates: [cand({ identity: "unverified" })] })]), "n");
  expect(h).toContain("Found candidates but could not confirm them — check: ambiguous: &#39;CFS&#39;");
  expect(h).toContain("identity not verified");
  const h2 = renderFindHtml(result([pageSlot({ status: "found",
    notes: ["what the sentence says about it was not checked (abstract only)", "existing key: k"],
    candidates: [cand({ identity: "verified" })] })]), "n");
  expect(h2).toContain('class="note">what the sentence says about it was not checked (abstract only)');
  expect(h2).not.toContain("existing key: k");
});

test("renderFindHtml shows what the slot's form asks for and folds the rest", () => {
  const cands = Array.from({ length: 8 }, (_, i) => cand({ cite_key: `k${i}`, title: `Paper ${i}` }));
  const slot = (needMax: number) => ({
    id: "s1", anchor_text: "x", span: [0, 1], kind: "class", need_min: 1, need_max: needMax,
    status: "found", candidates: cands,
  });
  const one = renderFindHtml(result([slot(1)]), "N");
  const [open = "", folded = ""] = one.split("<details");
  expect(open.match(/data-action="insert"/g)!.length).toBe(3); // one work: 3 shown
  expect(folded).toContain("Show 5 more");
  expect(folded.match(/data-action="insert"/g)!.length).toBe(5);
  const all = renderFindHtml(result([slot(10)]), "N");
  expect(all).not.toContain("<details"); // 8 of at most 10: nothing folded
});

test("an early result shows a refining banner and label; used buttons stay disabled", async () => {
  const { renderFindHtml } = await import("../src/core/render");
  const cand = (k: string) => ({
    cite_key: k, title: "T", venue: "OSDI", year: 2020, ccf_tier: "A", tier: "ccf", verdict: "supports",
    evidence: { quote: "q", where: "abstract", url: null }, url: null, bibtex: "@x{" + k + "}",
  });
  const r: any = {
    request_id: "r", sentence: "Raft is used.", cite_command: "", cost: { tokens: 0, seconds: 0 }, degraded: [],
    slots: [{ id: "s1", anchor_text: "Raft", span: [0, 4], kind: "topic", need_min: 1, need_max: 5,
      status: "found", candidates: [cand("a"), cand("b")], notes: [], page_suggestions: [], refining: true }],
  };
  const html = renderFindHtml(r, "n", new Set(["s1|a"]));
  expect(html).toContain("Refining 1 spot");
  expect(html).toContain('class="refining"');
  expect(html).toMatch(/data-key="a" disabled/);
  expect(html).not.toMatch(/data-key="b" disabled/);
  const final = renderFindHtml({ ...r, slots: [{ ...r.slots[0], refining: false }] }, "n");
  expect(final).not.toContain("Refining");
});
