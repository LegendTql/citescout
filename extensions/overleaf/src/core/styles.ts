/** All CSS of the panel, toast, tooltip and fallback pill; it lives in the extension's own shadow root. */
export const CSS = `
:host { all: initial; }
*, *::before, *::after { box-sizing: border-box; }
button { font: inherit; cursor: pointer; color: inherit; }
button:disabled { opacity: .5; pointer-events: none; }
button:focus-visible, a:focus-visible { outline: 2px solid #2f6fed; outline-offset: 2px; }

.fab { position: fixed; z-index: 2147483647; padding: 4px 10px; border: 1px solid #e3e6ea; border-radius: 999px;
  background: #ffffff; color: #1b222c; font: 600 13px/20px "Noto Sans", system-ui, sans-serif;
  box-shadow: 0 2px 8px rgba(27,34,44,.18); }
.fab:hover { background: #f6f8fa; }

.tip { position: fixed; z-index: 2147483647; transform: translateY(-50%); background: #1b222c; color: #ffffff;
  font: 500 14px/20px "Noto Sans", system-ui, sans-serif; padding: 6px 12px; border-radius: 6px;
  box-shadow: 0 2px 8px rgba(0,0,0,.3); pointer-events: none; white-space: nowrap; }
.tip.left { transform: translate(-100%, -50%); }
.tip[hidden] { display: none; }
.tip.left::before { left: auto; right: -6px; border-right: 0; border-left: 6px solid #1b222c; }
.tip::before { content: ""; position: absolute; left: -6px; top: 50%; margin-top: -6px; width: 0; height: 0;
  border-top: 6px solid transparent; border-bottom: 6px solid transparent; border-right: 6px solid #1b222c; }

.launcher { position: fixed; z-index: 2147483645; right: 16px; bottom: 16px; width: 40px; height: 40px; padding: 0;
  border: 0; border-radius: 50%; background: #2f6fed; color: #ffffff; display: flex; align-items: center;
  justify-content: center; box-shadow: 0 4px 12px rgba(27,34,44,.3); touch-action: none; }
.launcher:hover { background: #245bd0; }
.launcher[hidden] { display: none; }
.badge { position: absolute; top: 0; right: 0; width: 8px; height: 8px; border-radius: 50%; background: #1a7f4b;
  border: 1px solid #ffffff; pointer-events: none; }
.badge[hidden] { display: none; }
.panel[hidden] { display: none; }
.panel { position: fixed; z-index: 2147483646; top: 60px; right: 16px; width: 400px; max-height: min(82vh, 760px);
  display: flex; flex-direction: column; overflow: hidden; background: #ffffff; color: #1b222c;
  border: 1px solid #e3e6ea; border-radius: 12px; box-shadow: 0 12px 32px rgba(27,34,44,.18);
  font: 14px/1.5 "Noto Sans", system-ui, -apple-system, "Segoe UI", sans-serif; }
header { position: sticky; top: 0; z-index: 1; display: flex; gap: 8px; align-items: center; flex: none;
  padding: 10px 12px; background: #ffffff; border-bottom: 1px solid #e3e6ea; }
header .brand { display: flex; align-items: center; gap: 8px; flex: 1; font-size: 15px; font-weight: 600; color: #1b222c; }
header .brand svg { color: #2f6fed; flex: none; }
.scan { padding: 3px 10px; border: 1px solid #e3e6ea; border-radius: 8px; background: #ffffff; color: #1b222c;
  font-size: 13px; font-weight: 500; }
.scan:hover { background: #f6f8fa; }
.scan { max-width: 230px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.scan:disabled { opacity: .55; cursor: default; }
.scanned { font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: .04em; color: #5d6879; margin: 0 0 8px; }
.hbtn, .x { width: 28px; height: 28px; padding: 0; border: 0; border-radius: 8px; background: transparent; color: #5d6879;
  font-size: 20px; line-height: 28px; text-align: center; }
.hbtn:hover, .x:hover { background: #f6f8fa; }
.hbtn { font-size: 16px; line-height: 28px; text-align: center; }

.bibline { flex: none; padding: 6px 12px; background: #f6f8fa; border-bottom: 1px solid #e3e6ea; color: #5d6879; font-size: 13px; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12.5px; }

.scroll { flex: 1; min-height: 0; overflow-y: auto; padding: 12px; scrollbar-width: thin; scrollbar-color: #c8cdd4 transparent; }
.scroll::-webkit-scrollbar { width: 8px; }
.scroll::-webkit-scrollbar-thumb { background: #c8cdd4; border-radius: 4px; }
.body p { margin: 8px 0; }

.bibsel { flex: none; padding: 10px 12px; background: #f6f8fa; border-bottom: 1px solid #e3e6ea; }
.bibsel.flash { animation: cs-flash 0.5s ease-in-out 3; }
@keyframes cs-flash { 50% { background: #cfe0ff; } }
.bibsel.attn { background: #eaf1ff; border: 2px solid #2f6fed; }
.bibsel-label { font-size: 13px; font-weight: 600; color: #1b222c; margin-bottom: 6px; }
.bibsel-pills { display: flex; flex-wrap: wrap; gap: 6px; }
.pill { padding: 4px 12px; border: 1px solid #c8cdd4; border-radius: 999px; background: #ffffff; color: #1b222c; }
.pill:hover { border-color: #2f6fed; }
.pill.on { background: #2f6fed; border-color: #2f6fed; color: #ffffff; }
.pill.on:hover { background: #245bd0; }
button[data-needbib]:disabled { pointer-events: auto; cursor: not-allowed; }

.sentence { margin: 0 0 8px; padding: 10px 12px; background: #f6f8fa; border-radius: 8px; border-left: 3px solid #2f6fed;
  overflow-wrap: anywhere; }
mark { background: #fff3bf; color: inherit; border-radius: 3px; padding: 0 1px; }
.slot { margin: 0 0 10px; border: 1px solid #e3e6ea; border-left: 3px solid #c8cdd4; border-radius: 10px; background: #ffffff; overflow: hidden; }
.slot.bar-good { border-left-color: #1a7f4b; }
.slot.bar-warn { border-left-color: #8a5a00; }
.slot.bar-muted { border-left-color: #5d6879; }
.slot-head { display: flex; align-items: center; gap: 8px; width: 100%; padding: 8px 10px; border: 0; background: transparent;
  text-align: left; color: #1b222c; font-size: 13.5px; }
.slot-head:hover { background: #f6f8fa; }
.num { flex: none; width: 20px; height: 20px; border-radius: 50%; background: #eef1f5; color: #5d6879; font-size: 11.5px;
  font-weight: 600; line-height: 20px; text-align: center; }
.slot-text { flex: 1; min-width: 0; overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.count { flex: none; font-size: 12px; color: #5d6879; white-space: nowrap; }
.refining { flex: none; font-size: 11px; color: #8a5a00; background: #fff4d6; border-radius: 999px; padding: 1px 7px; white-space: nowrap; }
.refining-banner { display: flex; align-items: center; gap: 8px; margin: 0 0 10px; padding: 8px 10px; border-radius: 8px; background: #fff8e6; color: #6b4a00; font-size: 12.5px; }
.refining-banner span { flex: 1; }
.cited { flex: none; font-size: 12px; font-weight: 600; color: #1a7f4b; white-space: nowrap; }
.chev { flex: none; color: #5d6879; transition: transform .15s; transform: rotate(-90deg); }
[aria-expanded="true"] > .chev { transform: none; }
.slot-head .chip { flex: none; }
.slot-body { padding: 0 12px 12px; border-top: 1px solid #e3e6ea; }
.slot-body[hidden], .selected-text[hidden], .noneed-list[hidden] { display: none; }
.slot-body > .sentence { margin-top: 10px; }
.selected-line, .noneed-line { display: flex; align-items: center; justify-content: space-between; gap: 8px; width: 100%; margin: 0 0 10px;
  padding: 4px 0; border: 0; background: transparent; color: #5d6879; font-size: 13px; text-align: left; }
.noneed-line { margin: 4px 0 0; }
.selected-text { margin: 0 0 10px; padding: 8px 10px; max-height: 160px; overflow-y: auto; background: #f6f8fa; border-radius: 8px;
  color: #5d6879; font-size: 13px; white-space: pre-wrap; overflow-wrap: anywhere; }
.noneed-list { margin: 4px 0 0; padding-left: 18px; color: #5d6879; font-size: 13px; }
.noneed-list li { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chip { display: inline-block; border-radius: 999px; padding: 1px 8px; font-size: 11.5px; font-weight: 600;
  letter-spacing: 0; text-transform: none; line-height: 1.5; }
.chip.good { background: #e6f6ed; color: #1a7f4b; }
.chip.warn { background: #fff4d6; color: #8a5a00; }
.chip.muted { background: #f6f8fa; color: #5d6879; }
.none, .note { color: #5d6879; font-size: 13px; }

.cand { border-top: 1px solid #e3e6ea; padding: 14px 0; }
.cand:last-child { padding-bottom: 2px; }
.cand.done { padding: 10px 0; }
.cand.done > :not(.done-line) { opacity: .6; }
.done-line { margin-top: 4px; font-size: 13px; font-weight: 600; color: #1a7f4b; }
.cand.copied .done-line { color: #8a5a00; }
.title { font-size: 15px; font-weight: 600; }
.title a { color: #1b222c; text-decoration: none; }
.title a:hover { text-decoration: underline; }
.meta { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 6px; margin-top: 2px; font-size: 13px; color: #5d6879; }
blockquote { margin: 8px 0 0; padding-left: 10px; border-left: 2px solid #e3e6ea; color: #5d6879; font-size: 13px;
  font-style: italic; display: -webkit-box; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }

.actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 10px; }
.actions button, .pages button { padding: 6px 14px; border: 1px solid #e3e6ea; border-radius: 8px; background: #ffffff;
  color: #1b222c; font-size: 14px; font-weight: 500; }
.actions button:hover, .pages button:hover { background: #f6f8fa; }
.actions button.primary, .pages button.primary { background: #2f6fed; border-color: #2f6fed; color: #ffffff; font-weight: 600; }
.actions button.primary:hover, .pages button.primary:hover { background: #245bd0; border-color: #245bd0; }
.actions button.reject { margin-left: auto; border-color: transparent; background: transparent; color: #5d6879; }
.actions button.reject:hover { background: #f6f8fa; color: #1b222c; }
.working button[data-action], .working .scan { opacity: .5; pointer-events: none; }
.pages { list-style: none; margin: 8px 0 0; padding: 0; }
.pages li { border-top: 1px solid #e3e6ea; padding: 10px 0; }
.pages a { color: #1b222c; font-weight: 600; text-decoration: none; }
.pages a:hover { text-decoration: underline; }
.cs-error { color: #b3261e; padding: 4px 0; }
.scan-summary { margin: 0 0 10px; font-size: 14px; font-weight: 600; }
.issue { margin: 0 0 12px; padding: 10px 12px; border: 1px solid #e3e6ea; border-radius: 8px; background: #ffffff; }
.issue-head { display: flex; align-items: center; gap: 8px; }
.issue .where { font-size: 12.5px; color: #5d6879; }
.issue-sentence { margin: 6px 0 0; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden;
  overflow-wrap: anywhere; }
.issue-key { margin-top: 4px; color: #1b222c; }
.issue-detail, .issue-hint { margin-top: 4px; font-size: 13px; color: #5d6879; }
.issue .toggle, .issue .outline { margin-top: 8px; padding: 4px 12px; border: 1px solid #e3e6ea; border-radius: 8px;
  background: #ffffff; color: #1b222c; font-size: 13px; font-weight: 500; }
.issue .toggle:hover, .issue .outline:hover { background: #f6f8fa; }
.issue .outline { border-color: #2f6fed; color: #2f6fed; }
.issue .suggest { margin-top: 10px; }
.suggest[hidden], .more-rest[hidden] { display: none; }
.more { margin-top: 6px; padding: 2px 0; border: 0; background: transparent; color: #2f6fed; font-size: 13px; font-weight: 500; }
.more:hover { text-decoration: underline; }
.scan-notes { margin-top: 12px; }
.scan-notes p { margin: 4px 0; font-size: 12.5px; color: #5d6879; }

.confirm { padding: 12px; border: 1px solid #e3e6ea; border-radius: 8px; background: #ffffff; }
.confirm-title { font-size: 15px; font-weight: 600; }
.confirm p { margin: 8px 0; }
.confirm-actions, .confirm-paths { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
.confirm-paths { flex-direction: column; align-items: stretch; }
.confirm button { padding: 6px 14px; border: 1px solid #e3e6ea; border-radius: 8px; background: #ffffff; color: #1b222c;
  font-size: 14px; font-weight: 500; text-align: left; overflow-wrap: anywhere; }
.confirm button:hover { background: #f6f8fa; }
.confirm button.primary { background: #2f6fed; border-color: #2f6fed; color: #ffffff; font-weight: 600; text-align: center; }
.confirm button.primary:hover { background: #245bd0; border-color: #245bd0; }
.confirm button.outline { border-color: #2f6fed; color: #2f6fed; }
.confirm-actions button.outline { text-align: center; }

.toasts { flex: none; padding: 0 12px 12px; }
.toast { margin-top: 6px; padding: 8px 12px; background: #1b222c; color: #ffffff; border-radius: 8px; font-size: 13px;
  line-height: 1.4; transition: opacity .3s; }
.toast.err { cursor: pointer; }
.toast.out { opacity: 0; }
`;
