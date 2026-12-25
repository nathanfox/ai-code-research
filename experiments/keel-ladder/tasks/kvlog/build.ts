// Compile heldout/cases.ts into heldout/cases.json, and check the grader.
//
//   node build.ts             write cases.json
//   node build.ts --check     cases.json is fresh, and the reference and second/ pass every case
//   node build.ts --mutants   every planted bug in mutants.ts is caught by a hidden case
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { ROWS } from "./heldout/cases.ts";
import { MUTANTS } from "./mutants.ts";

const here = import.meta.dirname;
const SESSION: Record<string, number> = { "1": 1, "2": 1, "3": 1, "4": 2, "5": 3, "6": 4, "7": 5 };
const NEEDS: Record<string, number> = { compact: 2, tx: 3, clock: 4, touch: 4, expiresAt: 4 };

function latest(steps: unknown[]): number {
  return Math.max(1, ...(steps as unknown[][]).map((s) => Math.max(NEEDS[s[0] as string] ?? 1, s[0] === "set" && s.length > 3 ? 4 : 1, s[0] === "tx" ? latest(s[1] as unknown[]) : 1)));
}

const cases = ROWS.map(([id, refs, why, mode, script]) => {
  const sections = refs.split(" ");
  const sessions = new Set(sections.map((s) => SESSION[s.split(".")[0]!]!));
  const session = Math.max(...sessions);
  if (latest(script) > session) throw new Error(`${id}: uses a call from a later session`);
  if (mode === "errors" && session < 5) throw new Error(`${id}: disk errors come in session 5`);
  return { id, session, sections, cross: sessions.size > 1, why, mode, script };
});
if (new Set(cases.map((c) => c.id)).size !== cases.length) throw new Error("duplicate case id");
const json = JSON.stringify(cases, null, 1) + "\n";

function runCase(store: string, c: unknown): Promise<string> {
  return new Promise((resolve) => {
    const p = spawn(process.execPath, [`${here}/heldout/runner.ts`, store], { stdio: ["pipe", "pipe", "pipe"] });
    let out = "";
    const timer = setTimeout(() => { out = "fail: timed out"; p.kill("SIGKILL"); }, 60000);
    p.stdout.on("data", (d: Buffer) => { out += d; });
    p.stderr.on("data", (d: Buffer) => { out += d; });
    p.on("close", () => { clearTimeout(timer); resolve(out.trim()); });
    p.stdin.on("error", () => {});
    p.stdin.end(JSON.stringify(c));
  });
}

/** Runs all cases, 8 at a time. Returns the failures. */
async function runAll(store: string, list = cases, stopAtFirst = false): Promise<{ id: string; out: string }[]> {
  const bad: { id: string; out: string }[] = [];
  const queue = [...list];
  await Promise.all(Array.from({ length: 8 }, async () => {
    for (let c = queue.shift(); c; c = queue.shift()) {
      const start = Date.now();
      const out = await runCase(store, c);
      if (Date.now() - start > 5000) console.log(`   slow: ${c.id} ${Date.now() - start} ms`);
      if (out !== "pass") { bad.push({ id: c.id, out }); if (stopAtFirst) queue.length = 0; }
    }
  }));
  return bad;
}

const mode = process.argv[2];
if (mode === "--check") {
  let bad = 0;
  if (readFileSync(`${here}/heldout/cases.json`, "utf8") !== json) { console.log("cases.json is stale"); bad++; }
  for (const dir of ["reference", "second"]) {
    if (!existsSync(`${here}/${dir}/store.ts`)) { console.log(`no ${dir}/store.ts`); continue; }
    const failures = await runAll(`${here}/${dir}/store.ts`);
    for (const f of failures) console.log(`${dir} ${f.id}: ${f.out.slice(0, 900)}\n`);
    console.log(`${dir}: ${cases.length - failures.length} of ${cases.length} pass`);
    bad += failures.length;
  }
  process.exitCode = bad ? 1 : 0;
} else if (mode === "--mutants") {
  const source = readFileSync(`${here}/reference/store.ts`, "utf8");
  const dir = mkdtempSync(`${tmpdir()}/kvlog-mutants-`);
  try {
    let missed = 0;
    for (const [name, session, ...edits] of MUTANTS) {
      let text = source;
      for (const [from, to] of edits) {
        if (text.split(from).length !== 2) throw new Error(`${name}: "${from}" must occur once`);
        text = text.replace(from, () => to);
      }
      writeFileSync(`${dir}/store.ts`, text);
      const failures = await runAll(`${dir}/store.ts`);
      const first = Math.min(...failures.map((f) => cases.find((c) => c.id === f.id)!.session));
      const ok = failures.length > 0 && first === session;
      if (!ok) missed++;
      console.log(`${ok ? "caught" : failures.length ? `caught in session ${first}, not ${session}` : "MISSED"}  ${name}  (${failures.length} cases)`);
    }
    console.log(`${MUTANTS.length} planted bugs, ${missed} not as expected`);
    process.exitCode = missed ? 1 : 0;
  } finally { rmSync(dir, { recursive: true }); }
} else {
  writeFileSync(`${here}/heldout/cases.json`, json);
  for (let s = 1; s <= 5; s++) {
    const mine = cases.filter((c) => c.session === s);
    console.log(`session ${s}: ${mine.length} cases, ${mine.filter((c) => c.cross).length} combining sessions`);
  }
}
