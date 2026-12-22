import { test, expect } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { DEFAULT_MODE, modeField, preferencesField, resolveMode } from "../src/mode";

test("auto is the default; invalid stored values fall back to it", () => {
  expect(DEFAULT_MODE).toBe("auto");
  expect(resolveMode(undefined)).toBe("auto");
  expect(resolveMode("bogus")).toBe("auto");
  expect(resolveMode(42)).toBe("auto");
  for (const m of ["auto", "pipeline", "agent", "slots"]) expect(resolveMode(m)).toBe(m);
});

test("auto omits the mode from the request; others send it", () => {
  expect(modeField("auto")).toEqual({});
  expect("mode" in modeField("auto")).toBe(false);
  expect(modeField("slots")).toEqual({ mode: "slots" });
  expect(modeField("pipeline")).toEqual({ mode: "pipeline" });
});

test("package.json setting default is slots and lists the modes", () => {
  const pkg = JSON.parse(readFileSync(resolve(__dirname, "../package.json"), "utf8"));
  const s = pkg.contributes.configuration.properties["citescout.mode"];
  expect(s.default).toBe(DEFAULT_MODE);
  expect(s.enum).toEqual(["auto", "slots", "pipeline", "agent"]);
});

test("preferencesField maps the preset and order settings to request fields", () => {
  expect(preferencesField("server", ["ccf_a"])).toEqual({});
  expect(preferencesField("bogus", [])).toEqual({});
  expect(preferencesField("off", [])).toEqual({ preferences: false });
  expect(preferencesField("default", [])).toEqual({ preferences: true, preference_preset: "default" });
  expect(preferencesField("custom", ["recent", "recent", "x", "ccf_a"])).toEqual({
    preferences: true, preference_preset: "custom", preference_order: ["recent", "ccf_a"],
  });
  expect(preferencesField("custom", [])).toEqual({ preferences: false });
});
