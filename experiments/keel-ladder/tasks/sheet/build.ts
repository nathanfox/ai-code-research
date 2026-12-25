// Compile heldout/stageN.txt into heldout/cases.json.
//
//   node build.ts            write cases.json (expected output from reference/)
//   node build.ts --check    verify cases.json is fresh and second/ agrees on every case
//   node build.ts --print N  print session N's cases with their expected output, for reading
//
// Case format:  "## id | spec sections | what it is for", then the script.
// "@name args" lines are generators, for scripts too long to write out.
import { readFileSync, writeFileSync } from "node:fs";
import { run as reference } from "./reference/sheet.ts";

interface Case { id: string; session: number; sections: string[]; cross: boolean; why: string; script: string; expect: string }

const here = import.meta.dirname;
const SESSION_OF_SECTION: Record<string, number> = { intro: 1, "1": 1, "2": 1, "3": 1, "4": 2, "5": 3, "6": 4, "7": 5 };
/** Commands each session adds. A case may only use commands its session's spec defines. */
const ADDED = [["SET", "CLEAR", "GET", "FORMULA", "SHOW"], ["INSERT", "DELETE"], ["COPY", "MOVE"],
  ["UNDO", "REDO", "BEGIN", "COMMIT", "ROLLBACK"], ["NAME", "UNNAME", "NAMES"]];

const upTo = (n: number, f: (i: number) => string) => Array.from({ length: n }, (_, i) => f(i + 1));
const GENERATORS: Record<string, (n: number) => string[]> = {
  "double": (n) => ["SET A1 1", ...upTo(n, (i) => `SET A${i + 1} =A${i}+A${i}`)],
  "double-chain": (n) => ["SET B1 1", ...upTo(n - 1, (i) => `SET B${i + 1} =IF(B${i},SUM(B${i},B${i}),B${i})`)],
  "counter": (n) => upTo(n, (i) => `SET A1 ${i}`),
};

function parse(session: number): Omit<Case, "expect">[] {
  const chunks = readFileSync(`${here}/heldout/stage${session}.txt`, "utf8").split(/^## /m).slice(1);
  return chunks.map((chunk) => {
    const [head, ...body] = chunk.replace(/\n$/, "").split("\n");
    const [id, refs, why] = head!.split(" | ");
    if (!id || !refs || !why) throw new Error(`bad header: ${head}`);
    const sections = refs.split(" ");
    const sessions = new Set(sections.map((s) => SESSION_OF_SECTION[s.split(".")[0]!]));
    if (sessions.has(undefined)) throw new Error(`${id}: unknown section`);
    if (Math.max(...sessions as Set<number>) !== session) throw new Error(`${id}: sections don't match session ${session}`);
    const lines = body.flatMap((l) => {
      const m = /^@(\S+) (\d+)$/.exec(l);
      return m ? GENERATORS[m[1]!]!(Number(m[2])) : [l];
    });
    const later = new Set(ADDED.slice(session).flat());
    for (const l of lines) {
      if (later.has(l.trim().split(" ")[0]!.toUpperCase())) throw new Error(`${id}: uses a later command: ${l}`);
      if (session < 3 && l.includes("$")) throw new Error(`${id}: uses $ before session 3`);
    }
    return { id, session, sections, cross: sessions.size > 1, why, script: lines.join("\n") + "\n" };
  });
}

const cases: Case[] = [1, 2, 3, 4, 5].flatMap(parse).map((c) => ({ ...c, expect: reference(c.script) }));
if (new Set(cases.map((c) => c.id)).size !== cases.length) throw new Error("duplicate case id");
const json = JSON.stringify(cases, null, 1) + "\n";

const [mode, arg] = process.argv.slice(2);
if (mode === "--print") {
  for (const c of cases.filter((c) => c.session === Number(arg))) {
    console.log(`\n## ${c.id} [${c.sections.join(" ")}] ${c.why}`);
    if (c.script.length > 2000) { console.log(`   (long) -> ...${c.expect.slice(-60).replaceAll("\n", " / ")}`); continue; }
    // Line up each command with its output by running growing prefixes.
    const lines = c.script.trimEnd().split("\n");
    let seen = "";
    for (let i = 0; i < lines.length; i++) {
      const out = reference(lines.slice(0, i + 1).join("\n"));
      const fresh = out.slice(seen.length).trimEnd().replaceAll("\n", " / ");
      seen = out;
      console.log(`   ${lines[i]!.padEnd(38)} ${fresh === "OK" ? "" : "-> " + fresh}`);
    }
  }
} else if (mode === "--check") {
  const { run: second } = await import("./second/sheet.ts");
  let bad = 0;
  if (readFileSync(`${here}/heldout/cases.json`, "utf8") !== json) { console.log("cases.json is stale"); bad++; }
  for (const c of cases) {
    let got: string;
    try { got = second(c.script); } catch (e) { got = `threw ${e}`; }
    if (got === c.expect) continue;
    bad++;
    console.log(`DISAGREE ${c.id}\n--- script\n${c.script.slice(0, 600)}--- reference\n${c.expect.slice(0, 600)}--- second\n${got.slice(0, 600)}`);
  }
  console.log(`${cases.length} cases, ${bad} problems`);
  process.exitCode = bad ? 1 : 0;
} else {
  writeFileSync(`${here}/heldout/cases.json`, json);
  for (let s = 1; s <= 5; s++) {
    const mine = cases.filter((c) => c.session === s);
    console.log(`session ${s}: ${mine.length} cases, ${mine.filter((c) => c.cross).length} combining sessions`);
  }
}
