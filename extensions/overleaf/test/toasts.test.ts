// @vitest-environment jsdom
import { test, expect, vi, beforeEach, afterEach } from "vitest";
import { createToasts } from "../src/core/toasts";

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { vi.useRealTimers(); });
const mk = () => { const host = document.createElement("div"); document.body.append(host); return { host, t: createToasts(host, document) }; };
const texts = (h: HTMLElement) => Array.from(h.querySelectorAll(".toast")).map((e) => e.textContent);

test("identical toasts do not stack: the same text replaces the one on screen and restarts its timer", () => {
  const { host, t } = mk();
  for (let i = 0; i < 4; i++) t.show("Could not switch back.", false);
  expect(texts(host)).toEqual(["Could not switch back."]);
  vi.advanceTimersByTime(3000);
  t.show("Could not switch back.", false);
  vi.advanceTimersByTime(3000); // 6 s after the first, 3 s after the restart
  expect(texts(host)).toEqual(["Could not switch back."]);
  vi.advanceTimersByTime(1500);
  expect(texts(host)).toEqual([]);
});

test("at most 3 toasts, the oldest dropped; errors stay until clicked", () => {
  const { host, t } = mk();
  ["a", "b", "c", "d"].forEach((m) => t.show(m, false));
  expect(texts(host)).toEqual(["b", "c", "d"]);
  t.show("err", true);
  vi.advanceTimersByTime(10_000);
  expect(texts(host)).toEqual(["err"]);
  host.querySelector<HTMLElement>(".toast")!.click();
  expect(texts(host)).toEqual([]);
});
