// Held-out runner. Grader-side only: never copied into a trial workspace.
//
//   node scripts/heldout-runner.ts <module.ts> <export> <errors,comma,separated> <cases.json> [reverse]
//
// Imports the agent's module in a fresh process (no node:test, no assert),
// calls the function on every held-out case, and prints one JSON object of
// raw outputs. The Python grader does the comparing, so agent code that
// patches node:assert, or detects the test runner, can't affect the verdict.
// Builtins used for output are captured before the agent's code loads.
const stringify = JSON.stringify;
const parse = JSON.parse;
const write = process.stdout.write.bind(process.stdout);
const { pathToFileURL } = await import("node:url");
const { readFileSync } = await import("node:fs");

const [modPath, exportName, errorList, casesPath, order] = process.argv.slice(2);
const cases: Array<{ id: string; args: unknown[]; expect: { props?: Record<string, unknown> } }> =
  parse(readFileSync(casesPath, "utf8")).cases;

function decode(x: unknown): unknown {
  if (Array.isArray(x)) return x.map(decode);
  if (x && typeof x === "object") {
    const o = x as Record<string, unknown>;
    if (Object.keys(o).length === 1 && typeof o.$num === "string") return Number(o.$num);
    return Object.fromEntries(Object.entries(o).map(([k, v]) => [k, decode(v)]));
  }
  return x;
}

function plain(v: unknown): unknown {
  try {
    const s = stringify(v);
    return s === undefined ? null : parse(s);
  } catch (e) {
    return { $unserializable: String(e) };
  }
}

const out: Record<string, unknown> = {};
let mod: Record<string, unknown>;
try {
  mod = await import(pathToFileURL(modPath).href);
} catch (e) {
  write(stringify({ load_error: String((e as Error)?.stack ?? e) }) + "\n");
  process.exit(0);
}
const fn = mod[exportName];
const errors = errorList.split(",").filter(Boolean);
const list = order === "reverse" ? [...cases].reverse() : cases;
for (const c of list) {
  try {
    if (typeof fn !== "function") throw new TypeError(`${exportName} is not exported as a function`);
    const v = (fn as (...a: unknown[]) => unknown)(...(decode(c.args) as unknown[]));
    out[c.id] = { value: plain(v), type: v === null ? "null" : Array.isArray(v) ? "array" : typeof v };
  } catch (e) {
    const cls = errors.find((name) => typeof mod[name] === "function" && e instanceof (mod[name] as new () => unknown));
    const r: Record<string, unknown> = cls ? { throws: cls } : { throws_other: String((e as Error)?.name ?? e) };
    if (cls && c.expect.props) {
      const props: Record<string, unknown> = {};
      for (const k of Object.keys(c.expect.props)) props[k] = plain((e as Record<string, unknown>)[k]);
      r.props = props;
    }
    out[c.id] = r;
  }
}
write(stringify({ results: out }) + "\n");
