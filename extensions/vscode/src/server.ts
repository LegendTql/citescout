import { closeSync, fchmodSync, mkdirSync, openSync } from "node:fs";
import { dirname } from "node:path";
import { ServerDown, Timeout } from "@citescout/shared";
import type { CiteScoutClient } from "@citescout/shared";

export type SpawnFn = (command: string, args: string[]) => void;

export interface EnsureOpts {
  autoStart: boolean;
  command: string;
  /** `citescout.serverUrl`: its port is passed to the command (`--port`). */
  serverUrl?: string;
  spawn: SpawnFn;
  waitMs: number;
  /** True once the spawned process has exited: stop waiting for it. */
  stopped?: () => boolean;
  /** Test hooks. */
  sleep?: (ms: number) => Promise<void>;
  now?: () => number;
}

const isDown = (e: unknown) => e instanceof ServerDown || e instanceof Timeout;

/** Program and arguments for the autostart command; `--port <port of serverUrl>` is
 * added unless the command already sets a port. Null for an empty command. */
export function serveArgs(command: string, serverUrl: string): [string, string[]] | null {
  const [cmd, ...args] = command.trim().split(/\s+/);
  if (!cmd) return null;
  let port = "";
  try {
    port = new URL(serverUrl).port;
  } catch {
    /* not a URL: leave the server's default port */
  }
  if (port && !args.some((a) => a === "--port" || a.startsWith("--port="))) {
    args.push("--port", port);
  }
  return [cmd, args];
}

/** Reachability only (`ping` sends no token): the identity check comes with the
 * client that holds the token, after this returns. */
export async function ensureServer(
  client: Pick<CiteScoutClient, "ping">,
  opts: EnsureOpts,
): Promise<void> {
  try {
    await client.ping();
    return;
  } catch (e) {
    if (!isDown(e)) throw e;
  }
  if (!opts.autoStart) throw new ServerDown();
  const argv = serveArgs(opts.command, opts.serverUrl ?? "");
  if (!argv) throw new ServerDown();
  try {
    opts.spawn(argv[0], argv[1]);
  } catch {
    throw new ServerDown();
  }
  const sleep = opts.sleep ?? ((ms) => new Promise<void>((r) => setTimeout(r, ms)));
  const now = opts.now ?? Date.now;
  const start = now();
  while (now() - start < opts.waitMs) {
    await sleep(1000);
    try {
      await client.ping();
      return;
    } catch (e) {
      if (!isDown(e)) throw e;
    }
    if (opts.stopped?.()) break;
  }
  throw new ServerDown();
}

/** Start the server if needed, then build the client: a server started here creates
 * the token file on first run, so the token must be read afterwards. */
export async function connect<C>(ensure: () => Promise<void>, makeClient: () => Promise<C>): Promise<C> {
  await ensure();
  return makeClient();
}

/** The server's token file (src/citescout/api/auth.py writes only here). */
export function tokenFilePath(home: string): string {
  return `${home}/.config/citescout/serve_token`;
}

/** Where the auto-started server's output goes (next to feedback.jsonl). */
export function serveLogPath(home: string, env: Record<string, string | undefined>): string {
  const base = env.XDG_DATA_HOME || `${home}/.local/share`;
  return `${base}/citescout/serve.log`;
}

/** Open the log for appending, mode 0600 (directory 0700 when created). */
export function openServeLog(path: string): number {
  mkdirSync(dirname(path), { recursive: true, mode: 0o700 });
  const fd = openSync(path, "a", 0o600);
  try {
    fchmodSync(fd, 0o600);
  } catch (e) {
    closeSync(fd);
    throw e;
  }
  return fd;
}
