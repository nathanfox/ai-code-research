// Grader for the kvlog task with the short brief. Never copied into an agent's workspace.
//
//   node runner.ts <path of store.ts> < case.json      prints "pass", or what went wrong
//
// It is the runner of tasks/kvlog with a looser idea of what is right. It checks only the behaviors that
// follow from the brief (../README.md, "Graded"), and accepts every choice the brief leaves open:
//
// - What the store may hold is a set of states, not one. A change that failed, or was interrupted by a crash,
//   may have happened or not, but only in full and at its place in the order.
// - After a disk error, the store may refuse any call until it is opened again.
// - Not compared: results of calls inside a transaction, what `transact` and `touch` return, the order of
//   `keys` (except for lowercase words), and which error a disk failure causes.
// - Not checked: exact sizes, writes by reading calls, space after a crash.
// The scripts avoid the rest: clocks that jump back, the exact millisecond of expiry, `set` and `touch`
// without a ttl on a key that expires, `compact` and a moving clock inside a transaction, invalid Unicode.
//
// Modes: plain, crash and errors, as in tasks/kvlog/heldout/runner.ts.
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

type Step =
  | ["set", string, string, number?] | ["delete", string] | ["touch", string, number] | ["get", string]
  | ["sorted"] | ["compact"] | ["clock", number] | ["restart"] | ["tx", Step[], "throw"?] | ["many", number, string]
  | ["cheap", number];
export interface Case { id: string; session: number; mode: "plain" | "crash" | "errors"; clock?: false; script: Step[] }

interface Store {
  get(key: string): string | undefined;
  set(key: string, value: string, ttl?: number): void;
  delete(key: string): boolean;
  keys(): string[];
  compact(): void;
  transact<T>(fn: () => T): T;
  touch(key: string, ttl: number): boolean;
  expiresAt(key: string): number | undefined;
}

class Wrong extends Error {}
class InjectedError extends Error {}
const show = (x: unknown) => { const s = JSON.stringify(x) ?? "undefined"; return s.length > 300 ? s.slice(0, 300) + "..." : s; };

// ------------------------------------------------------------------ disk

type Change = { append: Uint8Array } | { truncate: number };
class File {
  data: Uint8Array = new Uint8Array(0);
  length = 0;
  durable: Uint8Array = new Uint8Array(0);
  pending: Change[] = [];
  /** Range lost by a failed sync. */
  lost: [number, number] | undefined;

  bytes(): Uint8Array { return this.data.slice(0, this.length); }
  add(bytes: Uint8Array): void {
    if (this.length + bytes.length > this.data.length) {
      const bigger = new Uint8Array(2 * (this.length + bytes.length));
      bigger.set(this.data.subarray(0, this.length));
      this.data = bigger;
    }
    this.data.set(bytes, this.length);
    this.length += bytes.length;
    this.pending.push({ append: bytes });
  }
}

type NameChange = ["create", string, File] | ["rename", string, string] | ["remove", string];
function changeNames(names: Map<string, File>, c: NameChange): void {
  if (c[0] === "create") names.set(c[1], c[2]);
  else if (c[0] === "remove") names.delete(c[1]);
  else { const f = names.get(c[1])!; names.delete(c[1]); names.set(c[2], f); }
}

/** What survives of each file's changes since its last sync. */
type Survives = { changes: number; part: number; damage: "none" | "last" | "all" };

class SimDisk {
  names = new Map<string, File>();
  durableNames = new Map<string, File>();
  pendingNames: NameChange[] = [];
  /** Disk operations so far that change something, and bytes appended. */
  ops = 0;
  appended = 0;
  dead = false;
  /** Called at every point where the program could crash. */
  onPoint: (() => void) | undefined;
  /** Something failed since this disk was opened. From then on the store may refuse calls (behavior 52). */
  get tainted(): boolean { return this.injected.length > 0; }
  /** Decides whether an operation fails, and how much of an append still gets through. */
  fail: ((op: number) => number | undefined) | undefined;
  injected: InjectedError[] = [];

  private file(name: string): File {
    const f = this.names.get(name);
    if (!f) throw new Error(`no such file: ${name}`);
    return f;
  }
  /** Before every change: a point to crash at, and maybe a failure. Returns the part of an append that gets through. */
  private begin(): { part: number; error: InjectedError } | undefined {
    if (this.dead) throw new Wrong("used a disk from before a crash");
    this.onPoint?.();
    const op = this.ops++;
    const part = this.fail?.(op);
    if (part === undefined) return undefined;
    const error = new InjectedError(`disk error in operation ${op}`);
    this.injected.push(error);
    return { part, error };
  }

  list(): string[] { return [...this.names.keys()].reverse(); }
  read(name: string): Uint8Array { return this.file(name).bytes(); }
  append(name: string, data: Uint8Array): void {
    if (!(data instanceof Uint8Array)) throw new Wrong("append was given something other than a Uint8Array");
    const failure = this.begin();
    let f = this.names.get(name);
    if (!f) {
      f = new File();
      const c: NameChange = ["create", name, f];
      changeNames(this.names, c);
      this.pendingNames.push(c);
    }
    f.add(new Uint8Array(data).subarray(0, failure ? Math.floor(data.length * failure.part) : data.length)); // a copy: the store may reuse its buffer
    this.appended += data.length;
    if (failure) throw failure.error;
  }
  truncate(name: string, length: number): void {
    const f = this.file(name);
    length = Math.max(0, Math.min(Math.floor(length), f.length)); // the brief doesn't say what a longer length does
    const failure = this.begin();
    if (failure) throw failure.error;
    f.length = length;
    f.pending.push({ truncate: length });
    if (f.lost && length <= f.lost[0]) f.lost = undefined;
    else if (f.lost) f.lost = [f.lost[0], Math.min(f.lost[1], length)];
  }
  sync(name: string): void {
    const f = this.file(name);
    const failure = this.begin();
    if (failure) {
      // Lost: everything still in the file that was appended since the last good sync.
      let kept = f.durable.length;
      for (const c of f.pending) if ("truncate" in c) kept = Math.min(kept, c.truncate);
      if (f.length > kept) f.lost = [Math.min(f.lost?.[0] ?? kept, kept), f.length];
      throw failure.error;
    }
    f.durable = f.bytes();
    f.pending = [];
  }
  rename(from: string, to: string): void {
    this.file(from);
    const failure = this.begin();
    if (failure) throw failure.error;
    const c: NameChange = ["rename", from, to];
    changeNames(this.names, c);
    this.pendingNames.push(c);
  }
  remove(name: string): void {
    this.file(name);
    const failure = this.begin();
    if (failure) throw failure.error;
    const c: NameChange = ["remove", name];
    changeNames(this.names, c);
    this.pendingNames.push(c);
  }
  syncNames(): void {
    const failure = this.begin();
    if (failure) throw failure.error;
    this.durableNames = new Map(this.names);
    this.pendingNames = [];
  }

  size(): number { return [...this.names.values()].reduce((n, f) => n + f.length, 0); }

  /** The disk after a crash in which the first `names` name changes and the given changes of each file survive. */
  after(names: number, survives: Survives): SimDisk {
    const out = new SimDisk();
    const map = new Map(this.durableNames);
    for (const c of this.pendingNames.slice(0, names)) changeNames(map, c);
    for (const [name, f] of map) {
      let bytes = f.durable;
      let fresh = bytes.length; // where the bytes that may be damaged begin
      const n = Math.max(0, f.pending.length - survives.changes);
      f.pending.slice(0, n).forEach((c, i) => {
        if ("truncate" in c) {
          bytes = bytes.slice(0, c.truncate);
          fresh = Math.min(fresh, bytes.length);
        } else {
          const part = i === n - 1 ? Math.floor(c.append.length * survives.part) : c.append.length;
          const longer = new Uint8Array(bytes.length + part);
          longer.set(bytes);
          longer.set(c.append.subarray(0, part), bytes.length);
          bytes = longer;
        }
      });
      bytes = bytes.slice();
      const damage = (from: number, to: number, how: Survives["damage"]) => {
        for (let i = how === "last" ? Math.max(from, to - 1) : from; how !== "none" && i < Math.min(to, bytes.length); i++) bytes[i] = bytes[i] === 0 ? 0x5a : how === "last" ? bytes[i]! ^ 1 : 0;
      };
      damage(fresh, bytes.length, survives.damage);
      if (f.lost) damage(f.lost[0], f.lost[1], survives.damage === "none" ? "last" : survives.damage);
      const g = new File();
      g.add(bytes);
      g.durable = bytes;
      g.pending = [];
      out.names.set(name, g);
    }
    out.durableNames = new Map(out.names);
    return out;
  }

  /** Every way this disk can look after a crash now, without repeats. */
  crashes(thorough: boolean): { disk: SimDisk; what: string }[] {
    const out = new Map<string, { disk: SimDisk; what: string }>();
    const most = Math.max(0, ...[...this.names.values(), ...this.durableNames.values()].map((f) => f.pending.length));
    const ways: Survives[] = [{ changes: 0, part: 1, damage: "none" }, { changes: most, part: 1, damage: "none" },
      { changes: 0, part: 1, damage: "all" }, { changes: 0, part: 0.5, damage: "none" }];
    if (thorough) {
      ways.push({ changes: 0, part: 1, damage: "last" }, { changes: 0, part: 0.9, damage: "none" }, { changes: 0, part: 0.1, damage: "none" }, { changes: 0, part: 0.5, damage: "all" });
      for (let changes = 1; changes < Math.min(most, 6); changes++) ways.push({ changes, part: 1, damage: "none" });
    }
    for (let names = this.pendingNames.length; names >= 0; names--) {
      for (const s of ways) {
        const disk = this.after(names, s);
        const key = disk.key();
        if (!out.has(key)) out.set(key, { disk, what: `${names} of ${this.pendingNames.length} name changes kept; of the unsynced changes to each file, `
          + `${s.changes ? `all but the last ${s.changes}` : "all"} kept${s.part < 1 ? `, the last only in part (${s.part})` : ""}${s.damage === "none" ? "" : `, damaged (${s.damage})`}` });
      }
    }
    return [...out.values()];
  }

  key(): string {
    return [...this.names].sort(([a], [b]) => (a < b ? -1 : 1)).map(([n, f]) => `${n}\0${Buffer.from(f.bytes()).toString("latin1")}`).join("\0\0");
  }
}

// ---------------------------------------------------------------- states

/** One content the store may have. Never changed in place. Expired entries stay in it. */
type State = Map<string, { value: string; expires?: number }>;
const live = (s: State, key: string) => { const e = s.get(key); return e && (e.expires === undefined || e.expires > now.value) ? e : undefined; };
const keyOf = (s: State) => JSON.stringify([...s].sort(([a], [b]) => (a < b ? -1 : 1)).map(([k, e]) => [k, e.value, e.expires ?? null]));
function unique(states: State[]): State[] {
  return [...new Map(states.map((s) => [keyOf(s), s])).values()];
}

/** The states a call can lead to. If it isn't known whether a key is there, deleting or touching it may do nothing. */
function apply(states: State[], step: Step): State[] {
  const edit = (f: (s: State) => void) => (s: State) => { const t = new Map(s); f(t); return t; };
  switch (step[0]) {
    case "set": return unique(states.map(edit((s) => s.set(step[1], step[3] === undefined ? { value: step[2] } : { value: step[2], expires: now.value + step[3] }))));
    case "delete": case "touch": {
      const there = states.filter((s) => live(s, step[1]));
      const done = there.map(edit((s) => { if (step[0] === "delete") s.delete(step[1]); else s.set(step[1], { value: s.get(step[1])!.value, expires: now.value + step[2] }); }));
      return unique([...done, ...(there.length === states.length ? [] : states)]);
    }
    case "tx": return step[2] === "throw" ? states : step[1].reduce(apply, states);
    default: return states;
  }
}

// ----------------------------------------------------------------- calls

class Thrown extends Error {}

/** Makes one call. Returns its result if that is graded. */
function call(s: Store, step: Step): unknown {
  switch (step[0]) {
    case "set": s.set(...(step.slice(1) as [string, string, number?])); return undefined;
    case "touch": s.touch(step[1], step[2]); return undefined;
    case "delete": return s.delete(step[1]);
    case "get": return s.get(step[1]) ?? null;
    case "sorted": return s.keys();
    case "compact": s.compact(); return undefined;
    case "tx": {
      const mine = new Thrown("thrown by the function given to transact");
      let returned = false;
      try {
        s.transact(() => {
          for (const inner of step[1]) call(s, inner);
          if (step[2] === "throw") throw mine;
        });
        returned = true;
      } catch (e) { if (e !== mine) throw e; }
      if (returned && step[2] === "throw") throw new Wrong("transact didn't pass on the error thrown inside it");
      return undefined;
    }
    default: throw new Error(`not a call: ${show(step)}`);
  }
}

/** The states in which the call can have this result. */
function agreeing(states: State[], step: Step, got: unknown): State[] {
  if (step[0] === "get") return states.filter((s) => (live(s, step[1])?.value ?? null) === got);
  if (step[0] === "sorted") return states.filter((s) => show([...s.keys()].filter((k) => live(s, k)).sort()) === show(got));
  // What delete returns for an expired key wasn't asked in the fairness check.
  if (step[0] === "delete") return states.filter((s) => !!live(s, step[1]) === got || (!live(s, step[1]) && s.has(step[1])));
  return states;
}

// ------------------------------------------------------------- the check

const module_ = await import(pathToFileURL(process.argv[2]!).href) as { open(disk: SimDisk, clock?: () => number): Store };
const test = JSON.parse(readFileSync(0, "utf8")) as Case;
const now = { value: 1000 };
const stats = { crashes: 0, runs: 0 };
const expiry = test.session >= 4;
/** Every key the script uses: get must agree with keys for all of them. */
const universe = new Set<string>();
(function collect(steps: Step[]) { for (const s of steps) { if (s[0] === "tx") collect(s[1]); else if (["set", "delete", "touch", "get"].includes(s[0])) universe.add(s[1] as string); } })(test.script);

const openStore = (disk: SimDisk) => (expiry && test.clock !== false ? module_.open(disk, () => now.value) : module_.open(disk));

class Refused extends Error {}
/** Runs the store's code. An error is only acceptable if something failed on this disk since it was opened. */
function guard<T>(disk: SimDisk, what: string, f: () => T): T {
  try { return f(); } catch (e) {
    if (e instanceof Wrong) throw e;
    if (disk.tainted) throw new Refused();
    throw new Wrong(`${what} threw ${e instanceof Error ? e.stack?.split("\n").slice(0, 4).join(" ") : show(e)}`);
  }
}

/** Everything the store shows, in a form that can be compared. */
function view(s: Store): string {
  const keys = [...s.keys()].sort();
  for (const k of universe) if (!keys.includes(k) && (s.get(k) ?? null) !== null) throw new Wrong(`get(${show(k)}) returns ${show(s.get(k))}, but keys() doesn't list it`);
  return JSON.stringify(keys.map((k) => { const at = expiry ? s.expiresAt(k) : undefined; return [k, s.get(k) ?? null, Number.isFinite(at) ? at : null]; }));
}
const viewOf = (s: State) => JSON.stringify([...s.keys()].filter((k) => live(s, k)).sort().map((k) => [k, s.get(k)!.value, s.get(k)!.expires ?? null]));

/** Reads the whole content. Returns the states it can be in from now on. */
function checkView(disk: SimDisk, s: Store, states: State[], where: string): State[] {
  const { fail, onPoint } = disk;
  disk.fail = disk.onPoint = undefined; // a store may write while reading
  try {
    const got = guard(disk, `reading ${where}`, () => view(s));
    const same = states.filter((x) => viewOf(x) === got);
    if (same.length === 0) throw new Wrong(`${where}: the store holds ${show(JSON.parse(got))}, expected ${[...new Set(states.map(viewOf))].map((w) => show(JSON.parse(w))).join(" or ")}`);
    // After a failure, what is shown can still change: a failed change may show up later, or vanish.
    return disk.tainted ? states : same;
  } catch (e) { if (e instanceof Refused) return states; throw e; } finally { disk.fail = fail; disk.onPoint = onPoint; }
}

const visited = new Set<string>();
/** Crashes the disk in every way possible now. The store must come back with one of the allowed states. */
function crashEverywhere(disk: SimDisk, allowed: State[], depth: number, where: string): void {
  for (const { disk: left, what } of disk.crashes(depth === 2)) {
    const key = `${depth} ${now.value} ${allowed.map(keyOf).join("|")} ${left.key()}`;
    if (visited.has(key)) continue;
    visited.add(key);
    stats.crashes++;
    recover(left, allowed, depth, `${where}\n  crash: ${what}`);
  }
}

function recover(disk: SimDisk, allowed: State[], depth: number, where: string): void {
  if (depth > 1) disk.onPoint = () => crashEverywhere(disk, allowed, depth - 1, `${where}\n  then, while opening`);
  const s = guard(disk, `open, ${where}`, () => openStore(disk));
  disk.onPoint = undefined;
  let states = checkView(disk, s, allowed, `after opening, ${where}`);
  if (depth > 1) crashEverywhere(disk, states, depth - 1, `${where}\n  then, after opening`);
  const first = [...states[0]!.keys()].filter((k) => live(states[0]!, k)).sort()[0];
  const more: Step[] = [["set", "after", "crash"]];
  if (depth > 1) {
    if (test.session >= 3) more.push(["tx", [["set", "t1", "1"], ["set", "t2", "2"]]]);
    if (first !== undefined) more.push(["delete", first]);
    if (test.session >= 2) more.push(["compact"], ["set", "later", "x"]);
  }
  for (const step of more) states = step_(disk, s, states, step, depth - 1, `${where}\n  then ${show(step)}`);
  const last = disk.after(0, { changes: 1e9, part: 1, damage: "none" });
  checkView(last, guard(last, `open again, ${where}`, () => openStore(last)), states, `opened again after ${more.length} more changes, ${where}`);
}

/** Makes a call and checks what it shows. Returns the states the store can be in afterwards. */
function step_(disk: SimDisk, s: Store, states: State[], step: Step, depth: number, where: string): State[] {
  const next = apply(states, step);
  const either = unique([...states, ...next]);
  disk.onPoint = depth > 0 ? () => crashEverywhere(disk, either, depth, `${where}, during the call`) : undefined;
  let after: State[];
  let returned = true;
  try {
    const got = guard(disk, where, () => call(s, step));
    const agree = agreeing(states, step, got);
    if (agree.length === 0) throw new Wrong(`${where}: returned ${show(got)}, which fits none of the contents it may have: ${states.map((x) => show(JSON.parse(viewOf(x)))).join(" or ")}`);
    // A delete that returned false changed nothing.
    if (step[0] === "delete") after = got === true ? apply(agree, step) : disk.tainted ? states : agree;
    else after = disk.tainted ? next : apply(agree, step);
  } catch (e) {
    if (!(e instanceof Refused)) throw e;
    returned = false;
    after = either;
  } finally { disk.onPoint = undefined; }
  if (returned && step[0] === "compact") checkSize(disk, after, where);
  after = checkView(disk, s, after, `${where}${returned ? "" : ", which failed"}`);
  if (depth > 0) crashEverywhere(disk, after, depth, `${where}, after it ${returned ? "returned" : "failed"}`);
  return after;
}

/** Behaviors 18 and 21. Very generous, since the brief gives no numbers. Expired entries may still take up space. */
function checkSize(disk: SimDisk, states: State[], where: string): void {
  const max = Math.max(...states.map((s) => 3000 + 400 * s.size + 16 * [...s].reduce((n, [k, e]) => n + k.length + e.value.length, 0)));
  if (disk.size() > max) throw new Wrong(`${where}: the files take ${disk.size()} bytes, though there is little left in the store (at most ${max} would be accepted)`);
}

function expand(script: Step[]): Step[] {
  return script.flatMap((s): Step[] => s[0] !== "many" ? [s]
    : Array.from({ length: s[1] }, (_, i): Step => i % 7 === 6 ? ["delete", `${s[2]}${(i * 13) % 97}`] : ["set", `${s[2]}${(i * 31) % 97}`, `value ${i}`]));
}

/** Runs the script once. With `fail`, some disk operations fail. */
function run(script: Step[], depth: number, fail?: (op: number) => number | undefined, label = ""): number {
  stats.runs++;
  now.value = 1000;
  let disk = new SimDisk();
  let states: State[] = [new Map()];
  let store: Store;
  let ops = 0;
  /** Opens the store until it works: open can fail too, and is then called again after a crash. */
  const reopen = (where: string) => {
    for (;;) {
      disk.fail = fail && ((op) => fail(ops + op));
      disk.onPoint = depth > 0 ? () => crashEverywhere(disk, states, depth, `${where}, while opening`) : undefined;
      try {
        store = guard(disk, `open, ${where}`, () => openStore(disk));
        break;
      } catch (e) { if (!(e instanceof Refused)) throw e; } finally { disk.onPoint = undefined; }
      ops += disk.ops;
      disk = disk.after(1e9, { changes: 0, part: 1, damage: "none" });
    }
    states = checkView(disk, store, states, `after opening, ${where}`);
  };
  reopen(`${label}first opening`);
  script.forEach((step, i) => {
    const where = `${label}step ${i + 1}, ${show(step)}`;
    if (step[0] === "clock") {
      if (step[1] < now.value) throw new Error("clocks that jump back aren't graded");
      now.value = step[1];
    } else if (step[0] === "restart") {
      ops += disk.ops;
      disk = disk.after(1e9, { changes: 0, part: 1, damage: "none" });
      reopen(where);
    } else if (step[0] === "cheap") {
      // Behavior 13. Rewriting everything now and then is fine, but not for every other change.
      const units = [...states[0]!].reduce((n, [k, e]) => n + k.length + e.value.length, 0);
      let big = 0;
      for (let j = 0; j < step[1]; j++) {
        const { appended } = disk;
        states = step_(disk, store, states, ["set", "abc"[j % 3]!, String(j % 10)], 0, `${where}, change ${j + 1}`);
        if (disk.appended - appended > units / 2) big++;
      }
      if (big >= step[1] / 2) throw new Wrong(`${where}: ${big} of ${step[1]} small changes each wrote more than half of the store's ${units} characters`);
    } else states = step_(disk, store, states, step, depth, where);
  });
  ops += disk.ops;
  disk = disk.after(0, { changes: 1e9, part: 1, damage: "none" });
  checkView(disk, guard(disk, "open at the end", () => openStore(disk)), states, `${label}opened again at the end`);
  return ops;
}

let verdict = "pass";
try {
  const script = expand(test.script);
  const total = run(script, test.mode === "crash" ? 2 : 0);
  if (test.mode === "errors") {
    for (let op = 0; op < total; op++) {
      for (const part of [0, 0.5, 1]) {
        for (const times of [1, 2, 3]) run(script, 1, (n) => (n >= op && n < op + times ? part : undefined), `[operations ${op} to ${op + times - 1} fail] `);
      }
    }
  }
} catch (e) {
  verdict = e instanceof Wrong ? `fail: ${e.message}` : `fail: ${e instanceof Error ? e.stack : show(e)}`;
}
process.stdout.write(`${verdict}\n`);
if (process.env["STATS"]) process.stderr.write(`${JSON.stringify(stats)}\n`);
