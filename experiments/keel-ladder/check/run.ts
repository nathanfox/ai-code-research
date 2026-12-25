// npm run check: runs every gate listed in gates.json and says what failed.
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname } from "node:path";

interface Result { pass: boolean; summary: string; details: string }

const root = dirname(import.meta.dirname);

function sh(command: string, args: string[]): { code: number | null; output: string } {
  const r = spawnSync(command, args, { cwd: root, encoding: "utf8", maxBuffer: 1 << 28 });
  if (r.error) throw r.error;
  return { code: r.status, output: (r.stdout + r.stderr).trim() };
}

const GATES: Record<string, () => Result> = {
  types() {
    const { code, output } = sh("node_modules/.bin/tsc", ["-p", "check/tsconfig.json", "--pretty", "false"]);
    const errors = output.split("\n").filter((l) => /error TS\d+/.test(l)).length;
    return { pass: code === 0, summary: code === 0 ? "no type errors" : `${errors} type errors`, details: output };
  },
  tests() {
    const { code, output } = sh(process.execPath, ["--test", "--test-reporter=spec", "test/**/*.test.ts"]);
    const count = (what: string) => Number(new RegExp(`^ℹ ${what} (\\d+)`, "m").exec(output)?.[1] ?? 0);
    const summary = `${count("pass")} of ${count("tests")} tests passed`;
    return { pass: code === 0 && count("tests") > 0, summary, details: output };
  },
};

let failed = false;
for (const name of JSON.parse(readFileSync(`${import.meta.dirname}/gates.json`, "utf8")) as string[]) {
  const { pass, summary, details } = GATES[name]!();
  if (!pass) {
    failed = true;
    console.log(details + "\n");
  }
  console.log(`${pass ? "PASS" : "FAIL"}  ${name}: ${summary}`);
}
console.log(failed ? "\nCheck failed." : "\nCheck passed.");
process.exitCode = failed ? 1 : 0;
