import { test, expect } from "vitest";
import { collectProject } from "../src/project";

test("keeps only .tex/.bib/.bbl", () => {
  const p = collectProject(
    [
      { path: "a.tex", text: "x" }, { path: "r.bib", text: "y" }, { path: "a.bbl", text: "z" },
      { path: "img.png", text: "no" }, { path: "notes.md", text: "no" },
    ],
    null,
  );
  expect(Object.keys(p.files).sort()).toEqual(["a.bbl", "a.tex", "r.bib"]);
  expect(p.main).toBeUndefined();
});

test("normalises paths to workspace-relative forward slashes", () => {
  const p = collectProject([{ path: ".\\sec\\a.tex", text: "x" }], null);
  expect(Object.keys(p.files)).toEqual(["sec/a.tex"]);
});

test("at most 500 files", () => {
  const files = Array.from({ length: 600 }, (_, i) => ({ path: `f${i}.tex`, text: "x" }));
  expect(Object.keys(collectProject(files, null).files)).toHaveLength(500);
});

test("drops files over 5 MB (bytes), keeps exactly 5 MB", () => {
  const MB5 = 5 * 1024 * 1024;
  const p = collectProject(
    [
      { path: "big.tex", text: "a".repeat(MB5 + 1) },
      { path: "ok.tex", text: "a".repeat(MB5) },
      { path: "wide.tex", text: "é".repeat(MB5 / 2 + 1) },
    ],
    null,
  );
  expect(Object.keys(p.files)).toEqual(["ok.tex"]);
});

test("main is the active file only if it has \\documentclass", () => {
  const files = [
    { path: "main.tex", text: "\\documentclass{article}" },
    { path: "sec.tex", text: "hello" },
  ];
  expect(collectProject(files, "main.tex").main).toBe("main.tex");
  expect(collectProject(files, "sec.tex").main).toBeUndefined();
  expect(collectProject(files, "missing.tex").main).toBeUndefined();
  expect(collectProject(files, null).main).toBeUndefined();
});
