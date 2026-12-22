import { test, expect, beforeAll } from "vitest";
import { execFileSync } from "node:child_process";
import { readFileSync, existsSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(__dirname, "..");
const manifest = JSON.parse(readFileSync(resolve(root, "manifest.json"), "utf8"));

beforeAll(() => {
  execFileSync("node", ["build.mjs"], { cwd: root });
}, 60_000);

test("manifest is MV3 with exactly the allowed permissions", () => {
  expect(manifest.manifest_version).toBe(3);
  expect(manifest.name).toBe("CiteScout for Overleaf");
  expect(manifest.permissions).toEqual(["storage", "contextMenus", "clipboardWrite"]);
  expect(manifest.host_permissions).toEqual(["http://127.0.0.1/*", "https://www.overleaf.com/*"]);
  expect(manifest.background).toEqual({ service_worker: "background.js", type: "module" });
  expect(manifest.content_scripts).toEqual([
    { matches: ["https://www.overleaf.com/project/*"], js: ["content.js"] },
  ]);
  expect(manifest.options_page).toBe("options.html");
  expect(manifest.icons).toEqual({ "16": "icons/icon16.png", "32": "icons/icon32.png", "48": "icons/icon48.png", "128": "icons/icon128.png" });
  expect(manifest.action).toEqual({ default_title: "CiteScout", default_icon: { "16": "icons/icon16.png", "32": "icons/icon32.png" } });
  expect(JSON.stringify(manifest)).not.toContain("<all_urls>");
  expect(manifest.content_security_policy).toBeUndefined();
});

test("build output exists and uses chrome.storage.local only", () => {
  for (const f of ["manifest.json", "background.js", "content.js", "options.html", "options.js"]) {
    expect(existsSync(resolve(root, "dist", f)), f).toBe(true);
  }
  for (const f of ["icon16.png", "icon32.png", "icon48.png", "icon128.png"]) {
    expect(existsSync(resolve(root, "dist/icons", f)), f).toBe(true);
  }
  for (const f of ["background.js", "content.js", "options.js"]) {
    const src = readFileSync(resolve(root, "dist", f), "utf8");
    expect(src, f).not.toMatch(/storage\.sync/);
    expect(src, f).not.toMatch(/\beval\(|new Function\(/);
  }
  expect(readFileSync(resolve(root, "dist/background.js"), "utf8")).toMatch(/storage\.local/);
  expect(readFileSync(resolve(root, "dist/options.html"), "utf8")).not.toMatch(/<script[^>]*src=["']https?:/);
});
