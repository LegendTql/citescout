// The placement cases shared with the command line's Python port (`src/citescout/place.py`,
// `tests/test_place.py`): both implementations must give the same answers.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test } from "vitest";
import { citeAt } from "../src/core/cite";
import { insertionPoint, locate } from "../../vscode/src/core/locate";

const CASES = JSON.parse(readFileSync(resolve(__dirname, "../../shared/placement-cases.json"), "utf8"));
const MARK = "▮";

for (const c of CASES.insertion_point) {
  test(`insertion point: ${c.name}`, () => {
    const raw: string = c.text;
    const want = raw.replace("⟦", "").replace("⟧", "").indexOf(MARK);
    const clean = raw.replace(MARK, "");
    const start = clean.indexOf("⟦");
    const end = clean.indexOf("⟧") - 1;
    const text = clean.replace("⟦", "").replace("⟧", "");
    expect(insertionPoint(text, { start, end })).toBe(want);
  });
}

for (const c of CASES.cite_edit) {
  test(`cite edit: ${c.name}`, () => {
    const at = (c.text as string).indexOf(MARK);
    const text = (c.text as string).replace(MARK, "");
    const e = citeAt(text, at, c.key);
    const got = e.kind === "already" ? null : text.slice(0, e.start) + e.newText + text.slice(e.end);
    expect(got).toBe(c.expect);
  });
}

for (const c of CASES.locate) {
  test(`locate: ${c.name}`, () => {
    const got = locate(c.text, c.sentence, { line: c.line - 1 }, { fuzzy: true, maxLineDist: 60 });
    if (c.expect === null) { expect(got).toBeNull(); return; }
    expect(got).not.toBeNull();
    expect((c.text as string).slice(got!.start, got!.end)).toBe(c.expect);
    if (c.expect_start_line !== undefined) {
      expect((c.text as string).slice(0, got!.start).split("\n").length).toBe(c.expect_start_line);
    }
  });
}
