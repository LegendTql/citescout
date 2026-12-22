import { test, expect } from "vitest";
import { mkdtempSync, readFileSync, statSync, writeSync, closeSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { ServerDown } from "@citescout/shared";
import { connect, ensureServer, openServeLog, serveArgs, serveLogPath } from "../src/server";

function harness(healthyAfterMs: number | null) {
  let t = 0;
  const spawned: [string, string[]][] = [];
  const client: any = {
    ping: async () => {
      if (healthyAfterMs !== null && t >= healthyAfterMs && spawned.length > 0) return { ok: true };
      if (healthyAfterMs === 0) return { ok: true };
      throw new ServerDown();
    },
  };
  const opts = (o: Partial<{ autoStart: boolean }> = {}) => ({
    autoStart: true, command: "citescout serve --port 1", waitMs: 60000,
    spawn: (c: string, a: string[]) => { spawned.push([c, a]); },
    sleep: async (ms: number) => { t += ms; },
    now: () => t,
    ...o,
  });
  return { client, opts, spawned, time: () => t };
}

test("healthy server: no spawn", async () => {
  const h = harness(0);
  await ensureServer(h.client, h.opts());
  expect(h.spawned).toEqual([]);
});

test("spawns once, splits the command, polls until healthy", async () => {
  const h = harness(3000);
  await ensureServer(h.client, h.opts());
  expect(h.spawned).toEqual([["citescout", ["serve", "--port", "1"]]]);
  expect(h.time()).toBe(3000);
});

test("gives up with ServerDown after waitMs, spawning only once", async () => {
  const h = harness(null);
  await expect(ensureServer(h.client, h.opts())).rejects.toBeInstanceOf(ServerDown);
  expect(h.spawned).toHaveLength(1);
  expect(h.time()).toBe(60000);
});

test("autoStart off: ServerDown, no spawn", async () => {
  const h = harness(null);
  await expect(ensureServer(h.client, h.opts({ autoStart: false }))).rejects.toBeInstanceOf(ServerDown);
  expect(h.spawned).toEqual([]);
});

test("spawn failure surfaces as ServerDown", async () => {
  const h = harness(null);
  await expect(
    ensureServer(h.client, { ...h.opts(), spawn: () => { throw new Error("ENOENT"); } }),
  ).rejects.toBeInstanceOf(ServerDown);
});

test("non-connection health errors propagate", async () => {
  const client: any = { ping: async () => { throw new Error("boom"); } };
  await expect(
    ensureServer(client, { autoStart: true, command: "x", waitMs: 10, spawn: () => {} }),
  ).rejects.toThrow("boom");
});

// --- final review fixes --------------------------------------------------------

test("serveArgs adds the port of citescout.serverUrl unless the command sets one", () => {
  expect(serveArgs("citescout serve", "http://127.0.0.1:47400")).toEqual(["citescout", ["serve", "--port", "47400"]]);
  expect(serveArgs("citescout serve", "http://127.0.0.1:47400/")).toEqual(["citescout", ["serve", "--port", "47400"]]);
  expect(serveArgs("  uv  run citescout serve ", "http://127.0.0.1:47321")).toEqual(
    ["uv", ["run", "citescout", "serve", "--port", "47321"]],
  );
  expect(serveArgs("citescout serve --port 1", "http://127.0.0.1:47400")).toEqual(["citescout", ["serve", "--port", "1"]]);
  expect(serveArgs("citescout serve --port=1", "http://127.0.0.1:47400")).toEqual(["citescout", ["serve", "--port=1"]]);
  // no explicit port in the URL: the server default applies
  expect(serveArgs("citescout serve", "http://127.0.0.1")).toEqual(["citescout", ["serve"]]);
  expect(serveArgs("citescout serve", "not a url")).toEqual(["citescout", ["serve"]]);
  expect(serveArgs("   ", "http://127.0.0.1:1")).toBeNull();
});

test("ensureServer spawns the command with the URL's port", async () => {
  const spawned: [string, string[]][] = [];
  let up = false;
  await ensureServer({ ping: async () => { if (!up) throw new ServerDown(); return {} as any; } }, {
    autoStart: true, command: "citescout serve", serverUrl: "http://127.0.0.1:47555", waitMs: 5000,
    spawn: (c, a) => { spawned.push([c, a]); up = true; }, sleep: async () => {},
  });
  expect(spawned).toEqual([["citescout", ["serve", "--port", "47555"]]]);
});

test("serveLogPath follows XDG_DATA_HOME, else ~/.local/share", () => {
  expect(serveLogPath("/home/u", {})).toBe("/home/u/.local/share/citescout/serve.log");
  expect(serveLogPath("/home/u", { XDG_DATA_HOME: "/data" })).toBe("/data/citescout/serve.log");
  expect(serveLogPath("/home/u", { XDG_DATA_HOME: "" })).toBe("/home/u/.local/share/citescout/serve.log");
});

test("openServeLog creates the directory and a 0600 file, appending", () => {
  const dir = mkdtempSync(join(tmpdir(), "cs-log-"));
  const path = join(dir, "a", "b", "serve.log");
  for (const line of ["one\n", "two\n"]) {
    const fd = openServeLog(path);
    writeSync(fd, line);
    closeSync(fd);
  }
  expect(readFileSync(path, "utf8")).toBe("one\ntwo\n");
  if (process.platform !== "win32") expect(statSync(path).mode & 0o777).toBe(0o600);
});

test("connect reads the token only after the server is up (first run creates it)", async () => {
  const order: string[] = [];
  let tokenFile = "";
  const c = await connect(
    async () => { order.push("ensure"); tokenFile = "fresh-token"; },
    async () => { order.push("client"); return { token: tokenFile }; },
  );
  expect(order).toEqual(["ensure", "client"]);
  expect(c.token).toBe("fresh-token");
});

test("ensureServer stops waiting when the spawned process has exited", async () => {
  let t = 0;
  let exited = false;
  const p = ensureServer({ ping: async () => { throw new ServerDown(); } }, {
    autoStart: true, command: "citescout serve", waitMs: 60000,
    spawn: () => {}, stopped: () => exited,
    sleep: async (ms) => { t += ms; if (t >= 3000) exited = true; }, now: () => t,
  });
  await expect(p).rejects.toBeInstanceOf(ServerDown);
  expect(t).toBe(3000);
});
