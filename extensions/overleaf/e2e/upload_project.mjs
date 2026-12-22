// Upload the test project zip to the test account (once) and remember its URL in out/project.json.
import { launch, shot, HERE, OUT } from "./lib.mjs";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
const { ctx } = await launch();
const page = await ctx.newPage();
await page.goto("https://www.overleaf.com/project", { waitUntil: "domcontentloaded", timeout: 60000 });
await page.getByRole("button", { name: /essential cookies only/i }).click({ timeout: 8000 }).catch(() => {});
// an empty account shows a "Create a new project" card; one with projects a "New project" button
const card = page.getByText("Create a new project").first();
if (await card.count()) await card.click({ timeout: 15000 });
else await page.getByRole("button", { name: /new project/i }).first().click({ timeout: 15000 });
await page.waitForTimeout(800);
await shot(page, "create-menu");
await page.getByText(/existing project/i).first().click({ timeout: 10000 });
await page.waitForTimeout(1000);
await shot(page, "upload-modal");
const input = page.locator('input[type="file"]').first();
await input.setInputFiles(join(HERE, "fixtures", "citescout-e2e.zip"));
await page.waitForURL(/\/project\/[0-9a-f]{24}/, { timeout: 90000 });
await page.waitForTimeout(6000);
console.log("project url:", page.url());
writeFileSync(join(OUT, "project.json"), JSON.stringify({ url: page.url().replace(/[?#].*/, "") }));
await shot(page, "project-open");
await ctx.close();
