import { citeEdit, isAbbrev } from "../../../vscode/src/core/latex";

/** What to do at an insertion point: put this edit in, or the key is already cited right there. */
export type CiteAt = { kind: "edit"; start: number; end: number; newText: string } | { kind: "already" };

const NAMES = "cite|citep|citet|autocite|parencite|textcite";
/** A cite command with its optional `[..]` arguments and its key list; group 1 = the keys. */
const CITE_BODY = `\\\\(?:${NAMES})\\*?(?:\\[[^\\]]*\\])*\\{([^}]*)\\}`;
const CITE_AFTER = new RegExp(CITE_BODY, "y");
const CITE_BEFORE = new RegExp(`${CITE_BODY}$`);
const GAP = /[ \t\r\n~]/;

/** `citeEdit` of the VS Code extension only looks at what comes BEFORE the point (and knows fewer commands).
 * Here a cite command that directly follows or directly precedes the point (only spaces, tabs, a line break or
 * `~` between) takes the key: already in it -> nothing to insert; else the key joins its list. Anything else
 * (a cite two words away) is left alone and `citeEdit` decides. */
export function citeAt(text: string, at: number, key: string): CiteAt {
  const join = (keys: string, close: number): CiteAt => {
    if (keys.split(",").some((k) => k.trim() === key)) return { kind: "already" };
    return { kind: "edit", start: close, end: close, newText: keys.trim() === "" ? key : `,${key}` };
  };
  // before: the same punctuation step as citeEdit (a point after "." "," ";" is moved in front of it)
  let p = at;
  if (p > 0 && ".,;".includes(text[p - 1]!) && !(text[p - 1] === "." && isAbbrev(text, p - 1))) p--;
  let q = p;
  while (q > 0 && GAP.test(text[q - 1]!)) q--;
  const before = CITE_BEFORE.exec(text.slice(0, q));
  if (before) return join(before[1]!, q - 1);
  let a = at;
  while (a < text.length && GAP.test(text[a]!)) a++;
  CITE_AFTER.lastIndex = a;
  const after = CITE_AFTER.exec(text);
  if (after) return join(after[1]!, a + after[0].length - 1);
  const e = citeEdit(text, at, key);
  return e ? { kind: "edit", ...e } : { kind: "already" };
}
