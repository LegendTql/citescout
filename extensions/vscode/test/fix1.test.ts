import { test, expect } from "vitest";
import { issueCode, parseIssueCode } from "../src/core/issues";
import { relativeIn } from "../src/project";
import { tokenFilePath } from "../src/server";

test("issue codes carry a unique index", () => {
  expect(issueCode("missing_citation", 7)).toBe("missing_citation:7");
  expect(parseIssueCode("missing_citation:7")).toEqual({ kind: "missing_citation", index: 7 });
  expect(parseIssueCode({ value: "missing_citation:3", target: {} })).toEqual({ kind: "missing_citation", index: 3 });
  expect(parseIssueCode("plain")).toBeNull();
  expect(parseIssueCode(undefined)).toBeNull();
});

test("relativeIn is single-root", () => {
  expect(relativeIn("/w/a", "/w/a/sec/x.tex")).toBe("sec/x.tex");
  expect(relativeIn("/w/a", "/w/ab/x.tex")).toBeNull();
  expect(relativeIn("/w/a/", "/w/a/x.tex")).toBe("x.tex");
  expect(relativeIn("/w/a", "/w/b/x.tex")).toBeNull();
});

test("token file is only the server's location", () => {
  expect(tokenFilePath("/home/u")).toBe("/home/u/.config/citescout/serve_token");
});
