import { panelKey, validSaved } from "./persist";

export interface Prefs {
  get(projectId: string | null, scope?: string): Promise<{ remembered: string | null }>;
  set(projectId: string, name: string, scope?: string): Promise<void>;
}

export interface StorageLike {
  get(keys: string[]): Promise<Record<string, unknown>>;
  set(items: Record<string, unknown>): Promise<void>;
}

/** v2: choices stored by earlier builds (`bibChoices`, made when a default was preselected) are not reused. */
export const CHOICES = "bibChoice.v2";

/** The .bib choice: one path per Overleaf project and top-level folder (`scope`, "" at the root). Lives in the service worker, because the
 * token's storage area is closed to content scripts. */
export function createPrefs(storage: StorageLike): Prefs {
  const all = async (): Promise<Record<string, unknown>> => {
    const o = await storage.get([CHOICES]);
    return (o[CHOICES] && typeof o[CHOICES] === "object" ? o[CHOICES] : {}) as Record<string, unknown>;
  };
  const keyOf = (projectId: string, scope: string) => (scope ? `${projectId}|${scope}` : projectId);
  return {
    async get(projectId, scope = "") {
      const r = projectId ? (await all())[keyOf(projectId, scope)] : null;
      return { remembered: typeof r === "string" && r ? r : null };
    },
    async set(projectId, name, scope = "") {
      await storage.set({ [CHOICES]: { ...(await all()), [keyOf(projectId, scope)]: name } });
    },
  };
}

export interface SessionLike extends StorageLike {
  remove(keys: string[]): Promise<void>;
}

export interface PanelStore {
  /** The saved panel of a project, or null (none, too old, or malformed). */
  get(projectId: string): Promise<unknown>;
  set(projectId: string, state: unknown): Promise<void>;
  clear(projectId: string): Promise<void>;
}

/** The panel's saved result, per project, in `chrome.storage.session` (gone when the browser closes). When that
 * area does not exist (`session` undefined) nothing is stored and every call quietly does nothing. */
export function createPanelStore(session: SessionLike | undefined, now: () => number = Date.now): PanelStore {
  return {
    async get(projectId) {
      if (!session) return null;
      const key = panelKey(projectId);
      const raw = (await session.get([key]))[key];
      return validSaved(raw, now()) ? raw : null;
    },
    async set(projectId, state) {
      await session?.set({ [panelKey(projectId)]: state });
    },
    async clear(projectId) {
      await session?.remove([panelKey(projectId)]);
    },
  };
}
