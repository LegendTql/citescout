// @vitest-environment jsdom
import { test, expect, vi, beforeEach } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const html = readFileSync(resolve(__dirname, "../src/options.html"), "utf8");
const tick = (ms = 0) => new Promise((r) => setTimeout(r, ms));

async function load(health: unknown, stored: Record<string, unknown> = {}) {
  document.documentElement.innerHTML = html.replace(/<script[^>]*><\/script>/, "");
  const set = vi.fn(async () => {});
  const sendMessage = vi.fn(async () => health);
  (globalThis as any).chrome = { storage: { local: { get: async () => stored, set } }, runtime: { sendMessage } };
  vi.resetModules();
  await import("../src/options");
  await tick(5);
  const $ = (id: string) => document.getElementById(id) as HTMLElement;
  return { set, sendMessage, $ };
}

beforeEach(() => { document.documentElement.innerHTML = ""; });

test("page: header, three fields, no Default .bib field, no inline handlers or remote resources", () => {
  expect(html).not.toMatch(/Default \.bib|defaultBib/);
  expect(html).toContain("Connects Overleaf to the CiteScout server running on your machine.");
  expect(html).toContain('src="icons/icon48.png"');
  expect(html).toContain("Test connection");
  expect(html).toContain("Leave on auto unless you are comparing engines.");
  expect(html).not.toMatch(/\son(click|load|error)\s*=/i);
  expect(html).not.toMatch(/(src|href)=["']https?:/i);
  expect(html).not.toMatch(/@import|url\(/);
});

test("Save stores the settings (without any default .bib) and then runs the connection check", async () => {
  const { set, sendMessage, $ } = await load({ ok: true, data: { version: "1.2.3", index_ready: true } });
  ($("server") as HTMLInputElement).value = "http://127.0.0.1:64703";
  ($("token") as HTMLInputElement).value = " tok ";
  $("save").click();
  await tick(5);
  expect(set).toHaveBeenCalledWith({
    serverUrl: "http://127.0.0.1:64703", token: "tok", mode: "auto", prefPreset: "server",
    prefOrder: ["co_cited", "ccf_a", "recent", "cited"],
  });
  expect(sendMessage).toHaveBeenCalledWith({ type: "health" });
  expect($("status").className).toBe("ok");
  expect($("status").textContent).toBe("Connected: CiteScout 1.2.3, index ready");
});

test("Test connection: success without an index; failure shows the message in the error box", async () => {
  let r = await load({ ok: true, data: { version: "0.9", index_ready: false } });
  r.$("test").click();
  await tick(5);
  expect(r.$("status").textContent).toBe("Connected: CiteScout 0.9, no local index");
  expect(r.set).not.toHaveBeenCalled();
  r = await load({ ok: false, message: "CiteScout: that is not your CiteScout server." });
  r.$("test").click();
  await tick(5);
  expect(r.$("status").className).toBe("err");
  expect(r.$("status").textContent).toBe("CiteScout: that is not your CiteScout server.");
});

test("an invalid URL shows the error and saves nothing, no health call", async () => {
  const { set, sendMessage, $ } = await load({ ok: true, data: {} });
  ($("server") as HTMLInputElement).value = "http://localhost:1";
  $("save").click();
  await tick(5);
  expect(set).not.toHaveBeenCalled();
  expect(sendMessage).not.toHaveBeenCalled();
  expect($("status").className).toBe("err");
  expect($("status").textContent).toContain("http://127.0.0.1:<port>");
});

test("the token toggle switches the input type and its label", async () => {
  const { $ } = await load({ ok: true, data: {} }, { token: "secret" });
  const input = $("token") as HTMLInputElement;
  expect(input.type).toBe("password");
  expect(input.value).toBe("secret");
  $("toggle").click();
  expect(input.type).toBe("text");
  expect($("toggle").textContent).toBe("Hide");
  $("toggle").click();
  expect(input.type).toBe("password");
  expect($("toggle").textContent).toBe("Show");
});

test("Custom order: the list shows for Custom, rows can be moved and unchecked, and the order is saved", async () => {
  const { set, $ } = await load({ ok: true, data: { version: "1", index_ready: true } }, {
    prefPreset: "custom", prefOrder: ["recent", "ccf_a"],
  });
  const list = $("prefOrder") as HTMLOListElement;
  expect(list.hidden).toBe(false);
  const names = () => Array.from(list.querySelectorAll("li .name")).map((n) => n.textContent);
  expect(names().slice(0, 2)).toEqual(["Last three years", "CCF-A venue"]);
  expect(list.querySelectorAll("li.off").length).toBe(3); // the unchecked criteria
  // move "CCF-A venue" up, uncheck "Last three years"
  (list.querySelectorAll("li")[1]!.querySelector('button[aria-label^="Move up"]') as HTMLButtonElement).click();
  const recentBox = Array.from(list.querySelectorAll("li")).find((li) => li.textContent?.includes("Last three years"))!
    .querySelector("input") as HTMLInputElement;
  recentBox.checked = false;
  recentBox.dispatchEvent(new Event("change"));
  $("save").click();
  await tick(5);
  expect(set).toHaveBeenCalledWith(expect.objectContaining({ prefPreset: "custom", prefOrder: ["ccf_a"] }));
  const sel = $("prefPreset") as HTMLSelectElement;
  sel.value = "default";
  sel.dispatchEvent(new Event("change"));
  expect(($("prefOrder") as HTMLOListElement).hidden).toBe(true);
});
