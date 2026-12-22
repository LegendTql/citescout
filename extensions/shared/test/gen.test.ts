import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { compile } from "json-schema-to-typescript";
import { test, expect } from "vitest";

const here = dirname(fileURLToPath(import.meta.url));

test("generated api.d.ts is up to date", async () => {
  const schema = JSON.parse(readFileSync(resolve(here, "../schema.json"), "utf8"));
  const out = await compile(schema, "schema", {
    unreachableDefinitions: true,
    cwd: resolve(here, ".."),
  });
  const committed = readFileSync(resolve(here, "../src/api.d.ts"), "utf8");
  expect(committed).toBe(out);
  expect(out).toContain("export interface FindRequest");
});
