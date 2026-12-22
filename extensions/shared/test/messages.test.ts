import { test, expect } from "vitest";
import { slotStatusText, existingKey, type Slot } from "../src/client";

const slot = (o: Record<string, unknown>) =>
  ({ id: "s1", anchor_text: "a", candidates: [], notes: [], status: "found", ...o }) as unknown as Slot;

test("slotStatusText covers all seven statuses", () => {
  expect(slotStatusText(slot({ status: "found" }))).toBeNull();
  expect(slotStatusText(slot({ status: "none_found" }))).toBe("No verified references found.");
  expect(slotStatusText(slot({ status: "none_needed" }))).toBe("No citation needed");
  expect(slotStatusText(slot({ status: "needs_non_paper_source" }))).toBe("Usually cited as a page");
  expect(slotStatusText(slot({ status: "needs_full_text", property: "p99 latency" })))
    .toBe("Could not confirm from abstracts: p99 latency");
  expect(slotStatusText(slot({ status: "needs_full_text", thing: "Raft" })))
    .toBe("Could not confirm from abstracts: Raft");
  expect(slotStatusText(slot({ status: "author_must_supply", property: "our setup", thing: "t" })))
    .toBe("Only you can supply this: our setup");
  expect(slotStatusText(slot({ status: "reuse_existing", notes: ["existing key: raft14"] })))
    .toBe("Already in your bibliography: \\cite{raft14}");
});

test("existingKey from candidate, then from the note", () => {
  expect(existingKey(slot({ status: "reuse_existing", candidates: [{ existing_bib_key: "k1" }], notes: ["existing key: k2"] }))).toBe("k1");
  expect(existingKey(slot({ status: "reuse_existing", notes: ["x", "existing key: k2"] }))).toBe("k2");
  expect(existingKey(slot({ status: "reuse_existing" }))).toBeNull();
  expect(existingKey(slot({ status: "found", notes: ["existing key: k2"] }))).toBeNull();
});

test("slotStatusText check_needed lists the notes; slotNotes drops the key note", async () => {
  const { slotNotes } = await import("../src/client");
  const s = slot({ status: "check_needed", notes: ["ambiguous: 'CFS' names two different works; both are listed", "check: x"] });
  expect(slotStatusText(s)).toBe(
    "Found candidates but could not confirm them — check: ambiguous: 'CFS' names two different works; both are listed; check: x");
  expect(slotStatusText(slot({ status: "check_needed" }))).toBe("Found candidates but could not confirm them");
  expect(slotNotes(slot({ status: "found", notes: ["a", "existing key: k"] }))).toEqual(["a"]);
  expect(slotNotes(s)).toEqual([]); // already in the status line
});

test("candidateTags marks an unverified identity", async () => {
  const { candidateTags } = await import("../src/client");
  expect(candidateTags({ identity: "unverified" } as any)).toEqual(["identity not verified"]);
  expect(candidateTags({ identity: "verified" } as any)).toEqual(["identity verified"]);
  expect(candidateTags({ identity: null } as any)).toEqual([]);
});

test("candidateTags labels the authors' own papers", async () => {
  const { candidateTags } = await import("../src/client");
  expect(candidateTags({ own_work: true } as any)).toContain("your own work");
  expect(candidateTags({ own_work: false } as any)).not.toContain("your own work");
});
