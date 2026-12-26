// Compile heldout/cases.ts into heldout/cases.json, and check the grader.
//
//   node build.ts             write cases.json
//   node build.ts --check     cases.json is fresh, every graded behavior has a case, and both solutions pass every case
//   node build.ts --plants    every bug in plants.ts is caught, and every choice the brief leaves open is accepted
//   node build.ts --store F   run every case on the store in file F
import { spawn } from "node:child_process";
import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { ROWS } from "./heldout/cases.ts";
import { BUGS, CHOICES } from "./plants.ts";

const here = import.meta.dirname;
const kvlog = `${here}/../tasks/kvlog`;
/** The reviewed list (README.md). */
const GRADED = [1, 3, 4, 5, 7, 8, 9, 10, 11, 13, 17, 18, 19, 20, 21, 25, 26, 27, 28, 29, 31, 34, 36, 39, 40, 41, 46, 47, 49, 53, 55, 56, 57];

const NEEDS: Record<string, number> = { compact: 2, tx: 3, clock: 4, touch: 4 };
const latest = (steps: unknown[]): number => Math.max(1, ...(steps as unknown[][]).map((s) =>
  Math.max(NEEDS[s[0] as string] ?? 1, s[0] === "set" && s.length > 3 ? 4 : 1, s[0] === "tx" ? latest(s[1] as unknown[]) : 1)));

const cases = ROWS.map(([id, session, behaviors, why, mode, script, extra]) => {
  if (latest(script) > session) throw new Error(`${id}: uses a call from a later session`);
  if (mode === "errors" && session < 5) throw new Error(`${id}: disk errors come in session 5`);
  for (const b of behaviors) if (!GRADED.includes(b)) throw new Error(`${id}: behavior ${b} isn't graded`);
  return { id, session, sections: behaviors.map(String), why, mode, ...extra, script };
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
async function runAll(store: string): Promise<{ id: string; out: string }[]> {
  const bad: { id: string; out: string }[] = [];
  const queue = [...cases];
  await Promise.all(Array.from({ length: 8 }, async () => {
    for (let c = queue.shift(); c; c = queue.shift()) {
      const start = Date.now();
      const out = await runCase(store, c);
      if (Date.now() - start > 5000) console.log(`   slow: ${c.id} ${Date.now() - start} ms`);
      if (out !== "pass") bad.push({ id: c.id, out });
    }
  }));
  return bad;
}

const mode = process.argv[2];
if (mode === "--check" || mode === "--store") {
  let bad = 0;
  if (readFileSync(`${here}/heldout/cases.json`, "utf8") !== json) { console.log("cases.json is stale"); bad++; }
  const untested = GRADED.filter((b) => !cases.some((c) => c.sections.includes(String(b))));
  if (untested.length) { console.log(`no case for behaviors ${untested}`); bad++; }
  for (const store of mode === "--store" ? [process.argv[3]!] : [`${kvlog}/reference/store.ts`, `${kvlog}/second/store.ts`]) {
    const failures = await runAll(store);
    for (const f of failures) console.log(`${f.id}: ${f.out.slice(0, 1200)}\n`);
    console.log(`${store.split("/").slice(-2).join("/")}: ${cases.length - failures.length} of ${cases.length} pass`);
    bad += failures.length;
  }
  process.exitCode = bad ? 1 : 0;
} else if (mode === "--plants") {
  const source = readFileSync(`${kvlog}/reference/store.ts`, "utf8");
  // Inside the repo, which trial agents can't read, and not in the temporary folder, which they can.
  const dir = `${here}/../results/runs/_plants`;
  rmSync(dir, { recursive: true, force: true });
  mkdirSync(dir, { recursive: true });
  let wrong = 0;
  try {
    for (const [list, isBug] of [[BUGS, true], [CHOICES, false]] as const) {
      for (const [name, behaviors, ...edits] of list) {
        let text = source;
        for (const [from, to] of edits) {
          if (text.split(from).length !== 2) throw new Error(`${name}: "${from}" must occur once`);
          text = text.replace(from, () => to);
        }
        writeFileSync(`${dir}/store.ts`, text);
        cpSync(`${kvlog}/reference/disk.ts`, `${dir}/disk.ts`);
        const failures = await runAll(`${dir}/store.ts`);
        const aimed = failures.filter((f) => cases.find((c) => c.id === f.id)!.sections.some((s) => behaviors.includes(Number(s))));
        const ok = isBug ? behaviors.every((b) => aimed.some((f) => cases.find((c) => c.id === f.id)!.sections.includes(String(b)))) : failures.length === 0;
        if (!ok) wrong++;
        console.log(`${isBug ? (ok ? "caught  " : "MISSED  ") : ok ? "accepted" : "REFUSED "}  ${behaviors.join(",").padEnd(8)}  ${name}  (${failures.length} cases fail)`
          + (!ok ? "\n" + failures.slice(0, 2).map((f) => `   ${f.id}: ${f.out.slice(0, 900)}`).join("\n") : ""));
      }
    }
    const planted = new Set(BUGS.flatMap((b) => b[1]));
    const without = GRADED.filter((b) => !planted.has(b));
    console.log(`${BUGS.length} bugs, ${CHOICES.length} choices, ${wrong} not as expected; graded behaviors without a planted bug: ${without.length ? without : "none"}`);
    process.exitCode = wrong || without.length ? 1 : 0;
  } finally { rmSync(dir, { recursive: true }); }
} else {
  writeFileSync(`${here}/heldout/cases.json`, json);
  for (let s = 1; s <= 5; s++) console.log(`session ${s}: ${cases.filter((c) => c.session === s).length} cases`);
}
