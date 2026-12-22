import { test, expect } from "vitest";
import { RangeTracker, ChangeLog, mapSpan } from "../src/core/ranges";

const R = { start: 10, end: 20 };
const ch = (rangeOffset: number, rangeLength: number, text: string) => ({ rangeOffset, rangeLength, text });

test("edits wholly before the range shift it", () => {
  expect(mapSpan(R, ch(0, 0, "abc"))).toEqual({ start: 13, end: 23 });
  expect(mapSpan(R, ch(2, 3, ""))).toEqual({ start: 7, end: 17 });
  expect(mapSpan(R, ch(5, 5, "x"))).toEqual({ start: 6, end: 16 }); // ends exactly at start
  expect(mapSpan(R, ch(10, 0, "ab"))).toEqual({ start: 12, end: 22 }); // insertion at start
});

test("edits inside the range grow or shrink its end", () => {
  expect(mapSpan(R, ch(12, 2, "hello"))).toEqual({ start: 10, end: 23 });
  expect(mapSpan(R, ch(12, 5, ""))).toEqual({ start: 10, end: 15 });
  expect(mapSpan(R, ch(10, 3, ""))).toEqual({ start: 10, end: 17 }); // from the start, not whole
  expect(mapSpan(R, ch(19, 0, "~\\cite{a}"))).toEqual({ start: 10, end: 29 });
});

test("edits after the range (including an insertion at its end) leave it alone", () => {
  expect(mapSpan(R, ch(20, 0, " More."))).toEqual(R);
  expect(mapSpan(R, ch(25, 3, ""))).toEqual(R);
  expect(mapSpan(R, ch(20, 4, "zz"))).toEqual(R);
});

test("an insertion at the end grows the range only when asked", () => {
  expect(mapSpan(R, ch(20, 0, "~\\cite{a}"), true)).toEqual({ start: 10, end: 29 });
});

test("deleting the whole range or crossing its start invalidates it", () => {
  expect(mapSpan(R, ch(10, 10, ""))).toBeNull();
  expect(mapSpan(R, ch(10, 10, "replaced"))).toBeNull();
  expect(mapSpan(R, ch(5, 20, ""))).toBeNull();
  expect(mapSpan(R, ch(8, 4, ""))).toBeNull();
  expect(mapSpan(R, ch(9, 2, "xyz"))).toBeNull();
});

test("an edit crossing the end truncates the range at the edit", () => {
  expect(mapSpan(R, ch(15, 10, "zz"))).toEqual({ start: 10, end: 17 });
});

test("RangeTracker applies a change batch in order, per document", () => {
  const t = new RangeTracker();
  const a = t.add("file:///a.tex", { start: 10, end: 20 });
  const b = t.add("file:///a.tex", { start: 30, end: 40 });
  const c = t.add("file:///b.tex", { start: 10, end: 20 });
  // VS Code applies contentChanges sequentially (multi-cursor edits come last-first).
  t.apply("file:///a.tex", [ch(35, 0, "XX"), ch(0, 0, "Y")]);
  expect(t.get(a)).toEqual({ start: 11, end: 21 });
  expect(t.get(b)).toEqual({ start: 31, end: 43 });
  expect(t.get(c)).toEqual({ start: 10, end: 20 });
  t.apply("file:///a.tex", [ch(11, 10, "")]);
  expect(t.get(a)).toBeNull();
  expect(t.last(a)).toEqual({ start: 11, end: 21 });
  expect(t.get(b)).toEqual({ start: 21, end: 33 });
  t.release(b);
  expect(t.get(b)).toBeNull();
  expect(t.last(b)).toBeUndefined();
});

test("RangeTracker.expectInsert grows ranges ending there for the next change only", () => {
  const t = new RangeTracker();
  const a = t.add("u", { start: 0, end: 6 });
  t.expectInsert("u", 6);
  t.apply("u", [ch(6, 0, "~\\cite{a}")]);
  expect(t.get(a)).toEqual({ start: 0, end: 15 });
  t.apply("u", [ch(15, 0, " typed")]);
  expect(t.get(a)).toEqual({ start: 0, end: 15 });
  t.expectInsert("u", 15);
  t.cancelExpect("u");
  t.apply("u", [ch(15, 0, "x")]);
  expect(t.get(a)).toEqual({ start: 0, end: 15 });
});

test("ChangeLog maps a snapshot range through the edits made after its version", () => {
  const log = new ChangeLog();
  log.record("u", 5, [ch(0, 0, "old ")]); // before the snapshot (version 5)
  log.record("u", 6, [ch(0, 0, "line\n")]);
  log.record("u", 7, [ch(17, 0, "XY")]);
  expect(log.map("u", 5, { start: 10, end: 20 })).toEqual({ start: 15, end: 27 });
  expect(log.map("v", 0, { start: 10, end: 20 })).toEqual({ start: 10, end: 20 });
  log.lose("u");
  expect(log.map("u", 5, { start: 10, end: 20 })).toBeNull();
});

test("closed without saving: ranges whose text changed on disk are dropped, saved ones kept", () => {
  const t = new RangeTracker();
  const live = "Intro. Models train fast typed. Then more.\n";
  const disk = "Intro. Models train fast. Then more.\n";
  const a = t.add("u", { start: 7, end: 31 }); // "Models train fast typed."
  const b = t.add("u", { start: 0, end: 6 }); // "Intro." (same on disk)
  t.closed("u", live);
  expect(t.get(a, disk)).toBeNull();
  expect(t.get(b, disk)).toEqual({ start: 0, end: 6 });
  const c = t.add("v", { start: 0, end: 6 });
  t.closed("v", live);
  expect(t.get(c, live)).toEqual({ start: 0, end: 6 }); // saved: identical text
  t.apply("v", [ch(0, 0, "X")]); // verified ranges keep tracking
  expect(t.get(c)).toEqual({ start: 1, end: 7 });
});
