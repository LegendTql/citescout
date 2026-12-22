const MAX = 3;

export interface Toasts { show(msg: string, error: boolean): void }

/** Messages at the bottom of the panel: they fade after 4 s, an error stays until clicked. A message equal
 * to one on screen replaces it (its timer restarts); at most MAX are shown, the oldest is dropped. */
export function createToasts(host: HTMLElement, doc: Document): Toasts {
  const timers = new Map<HTMLElement, ReturnType<typeof setTimeout>>();
  const drop = (t: HTMLElement) => {
    clearTimeout(timers.get(t));
    timers.delete(t);
    t.remove();
  };
  return {
    show(msg, error) {
      for (const old of Array.from(host.children) as HTMLElement[]) if (old.textContent === msg) drop(old);
      const t = doc.createElement("div");
      t.className = error ? "toast err" : "toast";
      t.textContent = msg;
      host.append(t);
      // Over the limit: the oldest message that is not an error goes first (an error is a problem the user has
      // not dismissed yet, and must not be pushed out by the notes that follow it).
      while (host.children.length > MAX) {
        const kids = Array.from(host.children) as HTMLElement[];
        drop(kids.find((k) => !k.classList.contains("err")) ?? kids[0]!);
      }
      if (error) t.addEventListener("click", () => drop(t));
      else timers.set(t, setTimeout(() => {
        t.classList.add("out");
        timers.set(t, setTimeout(() => drop(t), 300));
      }, 4000));
    },
  };
}
