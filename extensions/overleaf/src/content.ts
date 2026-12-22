import { isEditorPath } from "./core/route";

// Only on the editor's own pages (`/project/<id>`); Overleaf is a single-page app, so the page may become one
// later (or stop being one: app.ts hides itself then).
let started = false;
function start(): void {
  if (started || !isEditorPath(location.pathname)) return;
  started = true;
  void import("./app");
}
start();
if (!started) {
  const t = setInterval(() => {
    start();
    if (started) clearInterval(t);
  }, 1000);
}
