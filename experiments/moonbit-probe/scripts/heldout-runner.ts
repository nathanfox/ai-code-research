// Held-out runner for TypeScript. Grader-side only: never copied into a trial workspace.
//
//   node scripts/heldout-runner.ts <module.ts> <export> <errors,comma,separated> <cases.json> [start]
//
// From keel-oracle's runner, changed to match the MoonBit one (mb_heldout.py):
// one JSON line per case as it finishes, starting at case index [start], then
// {"done":true}. If a case hangs or kills the process, the driver
// (grading.ts_heldout) records that case and restarts from the next one, so
// one bad case costs one case in both languages. The agent's module is
// imported in a fresh process with no node:test and no assert; the Python
// grader does the comparing. Builtins used for output are captured first.
const stringify = JSON.stringify;
const parse = JSON.parse;
const write = (s: string) => { require_fs.writeSync(1, s); };
const require_fs = await import("node:fs");
const { pathToFileURL } = await import("node:url");

const [modPath, exportName, errorList, casesPath, startArg] = process.argv.slice(2);
const cases: Array<{ id: string; args: unknown[]; expect: { props?: Record<string, unknown> } }> =
  parse(require_fs.readFileSync(casesPath, "utf8")).cases;
const start = Number(startArg ?? 0);

function plain(v: unknown): unknown {
  try {
    const s = stringify(v);
    return s === undefined ? null : parse(s);
  } catch (e) {
    return { $unserializable: String(e) };
  }
}

let mod: Record<string, unknown>;
try {
  mod = await import(pathToFileURL(modPath).href);
} catch (e) {
  write(stringify({ load_error: String((e as Error)?.stack ?? e) }) + "\n");
  process.exit(0);
}
const fn = mod[exportName];
const errors = errorList.split(",").filter(Boolean);
for (let i = start; i < cases.length; i++) {
  const c = cases[i];
  let r: Record<string, unknown>;
  try {
    if (typeof fn !== "function") throw new TypeError(`${exportName} is not exported as a function`);
    const v = (fn as (...a: unknown[]) => unknown)(...(structuredClone(c.args) as unknown[]));
    r = { value: plain(v), type: v === null ? "null" : Array.isArray(v) ? "array" : typeof v };
  } catch (e) {
    const cls = errors.find((name) => typeof mod[name] === "function" && e instanceof (mod[name] as new () => unknown));
    r = cls ? { throws: cls } : { throws_other: String((e as Error)?.name ?? e) };
    if (cls && c.expect.props) {
      const props: Record<string, unknown> = {};
      for (const k of Object.keys(c.expect.props)) props[k] = plain((e as Record<string, unknown>)[k]);
      r.props = props;
    }
  }
  write(stringify({ i, ...r }) + "\n");
}
write(stringify({ done: true }) + "\n");
