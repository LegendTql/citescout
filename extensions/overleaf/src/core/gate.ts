/** Runs one async action at a time. `busy` flips synchronously when `run` is called, so a double
 * click never starts the action twice; a call made while busy is ignored (resolves undefined). */
export function createGate(onChange: (busy: boolean) => void = () => {}) {
  let busy = false;
  return {
    get busy() { return busy; },
    async run<T>(fn: () => Promise<T>): Promise<T | undefined> {
      if (busy) return undefined;
      busy = true;
      onChange(true);
      try {
        return await fn();
      } finally {
        busy = false;
        onChange(false);
      }
    },
  };
}
