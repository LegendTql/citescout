// Configure the extension (server URL + token) through its own options page, as a user would.
import { SERVER, token } from "./lib.mjs";
export async function configure(ctx, extId) {
  const p = await ctx.newPage();
  await p.goto(`chrome-extension://${extId}/options.html`);
  const inputs = p.locator("input");
  await p.locator('input[type="text"], input[type="url"], input:not([type])').first().fill(SERVER);
  await p.locator('input[type="password"]').first().fill(token());
  await p.getByRole("button", { name: /^save$/i }).click();
  await p.waitForTimeout(2500);
  const status = (await p.locator("body").innerText()).split("\n").filter((l) => /connected|not reachable|not your|error|invalid/i.test(l)).slice(0, 2);
  await p.close();
  return status.join(" | ");
}
