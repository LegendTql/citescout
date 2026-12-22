import { build } from "esbuild";
import { copyFileSync, mkdirSync, readdirSync, rmSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(fileURLToPath(import.meta.url));
// `E2E=1 node build.mjs` writes a test build to dist-e2e/: identical, except that the panel's
// shadow root is open so the end-to-end checks (e2e/) can read it.
const e2e = process.env.E2E === "1";
const dist = resolve(root, e2e ? "dist-e2e" : "dist");
rmSync(dist, { recursive: true, force: true });
mkdirSync(dist, { recursive: true });

await build({
  entryPoints: {
    background: resolve(root, "src/background.ts"),
    content: resolve(root, "src/content.ts"),
    options: resolve(root, "src/options.ts"),
  },
  outdir: dist,
  bundle: true,
  format: "esm", // the service worker is declared "type": "module"
  target: "chrome110",
  platform: "browser",
  logLevel: "warning",
  define: { __CS_E2E__: e2e ? "true" : "false" },
});
copyFileSync(resolve(root, "manifest.json"), resolve(dist, "manifest.json"));
copyFileSync(resolve(root, "src/options.html"), resolve(dist, "options.html"));
mkdirSync(resolve(dist, "icons"), { recursive: true });
for (const f of readdirSync(resolve(root, "icons"))) {
  if (f.endsWith(".png")) copyFileSync(resolve(root, "icons", f), resolve(dist, "icons", f));
}
