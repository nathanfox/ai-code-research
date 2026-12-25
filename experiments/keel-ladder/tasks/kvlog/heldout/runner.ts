// Grader for the kvlog task. Never copied into an agent's workspace.
//
//   node runner.ts <path of store.ts> < case.json      prints "pass", or what went wrong
//
// A case is a script of calls. The runner makes the calls on the store under test and on a simple
// model, and compares everything that can be seen. What it adds depends on the case's mode:
//
//   plain    the calls, and a crash at the end
//   crash    a crash at every point between two disk operations, with every combination of names and
//            contents that section 2.2 allows (contents: a few representative ones). After each, the
//            store must open with an allowed content, keep working, and survive another round of crashes
//   errors   the script again for every disk operation, with that operation (and up to 2 more) failing
//
// The store never sees which mode it runs in.
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

type Step =
  | ["set", string, string, number?] | ["delete", string] | ["touch", string, number?] | ["get", string] | ["expiresAt", string]
  | ["keys"] | ["compact"] | ["clock", number] | ["restart"] | ["tx", Step[], "throw"?] | ["many", number, string];
export interface Case { id: string; session: number; mode: "plain" | "crash" | "errors"; script: Step[] }

interface Store {
  get(key: string): string | undefined;
  set(key: string, value: string, ttl?: number): void;
  delete(key: string): boolean;
  keys(): string[];
  compact(): void;
  transact<T>(fn: () => T): T;
  touch(key: string, ttl?: number): boolean;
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
  /** Range lost by a failed sync (7.1). */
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
    f.add(data.slice(0, failure ? Math.floor(data.length * failure.part) : data.length));
    this.appended += data.length;
    if (failure) throw failure.error;
  }
  truncate(name: string, length: number): void {
    const f = this.file(name);
    if (!Number.isInteger(length) || length < 0 || length > f.length) throw new Wrong(`truncate(${show(name)}, ${length}) on a file of ${f.length} bytes`);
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

// ----------------------------------------------------------------- model

interface State { entries: Map<string, { value: string; expires?: number }>; changed: number }

class Model implements Store {
  state: State;
  seen: number;
  depth = 0;
  changes = 0;
  private clock: () => number;
  constructor(state: State, clock: () => number, seen = clock()) { this.state = state; this.clock = clock; this.seen = seen; }

  private get time(): number { return Math.max(this.seen, this.state.changed); }
  private tick(): void { if (this.depth === 0) this.seen = Math.max(this.seen, this.clock()); }
  private live(key: string) {
    const e = this.state.entries.get(key);
    return e && (e.expires === undefined || e.expires > this.time) ? e : undefined;
  }
  private edit(f: (entries: State["entries"]) => void): void {
    const entries = new Map(this.state.entries);
    f(entries);
    this.changes++;
    this.state = { entries, changed: this.time };
  }
  get(key: string) { this.tick(); return this.live(key)?.value; }
  expiresAt(key: string) { this.tick(); return this.live(key)?.expires; }
  keys() { this.tick(); return [...this.state.entries.keys()].filter((k) => this.live(k)).sort(); }
  set(key: string, value: string, ttl?: number) {
    this.tick();
    this.edit((e) => e.set(key, ttl === undefined ? { value } : { value, expires: this.time + ttl }));
  }
  delete(key: string) {
    this.tick();
    if (!this.live(key)) return false;
    this.edit((e) => e.delete(key));
    return true;
  }
  touch(key: string, ttl?: number) {
    this.tick();
    const value = this.live(key)?.value;
    if (value === undefined) return false;
    this.edit((e) => e.set(key, ttl === undefined ? { value } : { value, expires: this.time + ttl }));
    return true;
  }
  compact() {
    if (this.depth > 0) throw new Error("compact inside a transaction");
    this.tick();
    this.edit(() => {});
  }
  transact<T>(fn: () => T): T {
    this.tick();
    const { state, changes } = this;
    this.depth++;
    try { return fn(); } catch (e) { this.state = state; this.changes = changes; throw e; } finally { this.depth--; }
  }
  size(): { keys: number; units: number } {
    const live = [...this.state.entries].filter(([k]) => this.live(k));
    return { keys: live.length, units: live.reduce((n, [k, e]) => n + k.length + e.value.length, 0) };
  }
}

// ----------------------------------------------------------------- calls

class Thrown extends Error {}

/** Makes one call and returns everything it showed. Errors of the disk pass through. */
function call(s: Store, step: Step, seen: unknown[] = []): unknown[] {
  switch (step[0]) {
    case "set": s.set(...(step.slice(1) as [string, string, number?])); break;
    case "touch": seen.push(s.touch(...(step.slice(1) as [string, number?]))); break;
    case "delete": seen.push(s.delete(step[1])); break;
    case "get": seen.push(s.get(step[1]) ?? null); break;
    case "expiresAt": seen.push(s.expiresAt(step[1]) ?? null); break;
    case "keys": seen.push(s.keys()); break;
    case "compact": s.compact(); break;
    case "clock": now.value = step[1]; break;
    case "tx": {
      const mine = new Thrown("thrown by the transaction");
      try {
        seen.push(s.transact(() => {
          for (const inner of step[1]) {
            if (inner[0] !== "compact") { call(s, inner, seen); continue; }
            try { s.compact(); seen.push("compacted"); } catch (e) { seen.push(e instanceof Error ? "refused" : "threw something else"); }
          }
          if (step[2] === "throw") throw mine;
          return "returned";
        }));
      } catch (e) {
        if (e !== mine) throw e;
        seen.push("threw");
      }
      break;
    }
    default: throw new Error(`not a call: ${show(step)}`);
  }
  return seen;
}

/** Bytes the call may append (sections 3, 5 and 6.3), or undefined for no limit. */
function limit(step: Step): number | undefined {
  const units = (s: Step): number => s[0] === "set" ? 8 * (s[1].length + s[2].length) : s[0] === "delete" || s[0] === "touch" ? 8 * s[1].length
    : s[0] === "tx" ? s[1].reduce((n, x) => n + units(x) + (x[0] === "tx" || x[0] === "get" || x[0] === "keys" ? 0 : 100), 0) : 0;
  if (step[0] === "compact") return undefined;
  return ["get", "keys", "expiresAt"].includes(step[0]) ? 0 : 200 + units(step);
}

// ------------------------------------------------------------- the check

const module_ = await import(pathToFileURL(process.argv[2]!).href) as { open(disk: SimDisk, clock?: () => number): Store };
const test = JSON.parse(readFileSync(0, "utf8")) as Case;
const now = { value: 1000 };
const clock = () => now.value;
const EMPTY: State = { entries: new Map(), changed: 0 };
const stats = { crashes: 0, runs: 0 };

function openStore(disk: SimDisk): Store {
  return test.session >= 4 ? module_.open(disk, clock) : module_.open(disk);
}

function guard<T>(what: string, f: () => T): T {
  try { return f(); } catch (e) {
    if (e instanceof Wrong || e instanceof InjectedError) throw e;
    throw new Wrong(`${what} threw ${e instanceof Error ? e.stack?.split("\n").slice(0, 4).join(" ") : show(e)}`);
  }
}

/** Everything the store shows, in a form that can be compared. */
function view(s: Store): string {
  const keys = s.keys();
  return JSON.stringify(keys.map((k) => [k, s.get(k) ?? null, ...(test.session >= 4 ? [s.expiresAt(k) ?? null] : [])]));
}

function checkView(s: Store, models: Model[], where: string): Model[] {
  const got = guard(`reading ${where}`, () => view(s));
  const want = models.map((m) => view(m));
  const same = models.filter((_, i) => want[i] === got);
  if (same.length === 0) throw new Wrong(`${where}: the store holds ${show(JSON.parse(got))}, expected ${[...new Set(want)].map((w) => show(JSON.parse(w))).join(" or ")}`);
  return same;
}

const visited = new Set<string>();
/** Crashes the disk in every way possible now. The store must come back with one of the allowed states. */
function crashEverywhere(disk: SimDisk, allowed: State[], depth: number, where: string): void {
  const real = now.value;
  for (const { disk: left, what } of disk.crashes(depth === 2)) {
    const key = `${depth} ${now.value} ${allowed.map((s) => `${s.changed} ${JSON.stringify([...s.entries])}`).join("|")} ${left.key()}`;
    if (visited.has(key)) continue;
    visited.add(key);
    stats.crashes++;
    const copy = left.after(0, { changes: 0, part: 1, damage: "none" });
    recover(left, allowed, depth, `${where}\n  crash: ${what}`);
    if (test.session >= 4 && depth === 2) {
      now.value = 1; // the clock can jump back between crashes
      recover(copy, allowed, 1, `${where}\n  crash: ${what}; the clock is back at 1`);
      now.value = real;
    }
  }
}

function recover(disk: SimDisk, allowed: State[], depth: number, where: string): void {
  if (depth > 1) disk.onPoint = () => crashEverywhere(disk, allowed, depth - 1, `${where}\n  then, while opening`);
  const s = guard(`open, ${where}`, () => openStore(disk));
  let models = checkView(s, allowed.map((a) => new Model(a, clock)), `after opening, ${where}`);
  if (depth > 1) crashEverywhere(disk, models.map((m) => m.state), depth - 1, `${where}\n  then, after opening`);
  const first = models[0]!.keys()[0];
  const more: Step[] = [["set", "after", "crash"]];
  if (depth > 1) {
    if (test.session >= 3) more.push(["tx", [["set", "t1", "1"], ["set", "t2", "2"]]]);
    if (first !== undefined) more.push(["delete", first]);
    if (test.session >= 2) more.push(["compact"], ["set", "later", "x"]);
  }
  for (const step of more) models = checked(disk, s, models, step, depth - 1, `${where}\n  then ${show(step)}`);
  const last = disk.after(0, { changes: 1e9, part: 1, damage: "none" });
  checkView(guard(`open again, ${where}`, () => openStore(last)), models.map((m) => new Model(m.state, clock)), `opened again after ${more.length} more changes, ${where}`);
}

/** Makes the call on copies of the models. The clock is put back, and `after` is where the call left it. */
function onModels(models: Model[], step: Step): { next: { model: Model; seen: string }[]; after: number } {
  const start = now.value;
  let after = start;
  const next = models.map((m) => {
    const model = new Model(m.state, clock, m.seen);
    const seen = show2(call(model, step));
    after = now.value;
    now.value = start;
    return { model, seen };
  });
  return { next, after };
}

/** Makes a call that must succeed, on the store and on every state it may be in. */
function checked(disk: SimDisk, s: Store, models: Model[], step: Step, depth: number, where: string, extra: State[] = []): Model[] {
  const before = models.map((m) => m.state);
  const { next, after } = onModels(models, step);
  const allowed = [...before, ...extra, ...next.map((n) => n.model.state)];
  disk.onPoint = depth > 0 ? () => crashEverywhere(disk, allowed, depth, `${where}, during the call`) : undefined;
  const { appended, ops } = disk;
  const got = show2(guard(where, () => call(s, step)));
  disk.onPoint = undefined;
  now.value = after;
  let left = next.filter((n) => n.seen === got).map((n) => n.model);
  if (left.length === 0) throw new Wrong(`${where}: returned ${cut(got)}, expected ${cut(next[0]!.seen)}`);
  left = checkView(s, left, where);
  const max = limit(step);
  if (max !== undefined && disk.appended - appended > max) throw new Wrong(`${where}: appended ${disk.appended - appended} bytes, the limit is ${max}`);
  if (max === 0 && disk.ops !== ops) throw new Wrong(`${where}: changed the disk`);
  if (step[0] === "compact") checkSize(disk, left[0]!, where);
  if (depth > 0) crashEverywhere(disk, left.map((m) => m.state), depth, `${where}, after it returned`);
  return left;
}
const show2 = (x: unknown) => JSON.stringify(x);
const cut = (s: string) => (s.length > 300 ? s.slice(0, 300) + "..." : s);

function checkSize(disk: SimDisk, m: Model, where: string): void {
  const { keys, units } = m.size();
  const max = 200 + 100 * keys + 8 * units;
  for (const left of [disk, ...disk.crashes(false).map((c) => c.disk)]) {
    if (left.size() > max) throw new Wrong(`${where}: the files take ${left.size()} bytes${left === disk ? "" : " after a crash"}, the limit is ${max}`);
  }
}

function expand(script: Step[]): Step[] {
  return script.flatMap((s): Step[] => s[0] !== "many" ? [s]
    : Array.from({ length: s[1] }, (_, i): Step => i % 7 === 6 ? ["delete", `${s[2]}${(i * 13) % 97}`] : ["set", `${s[2]}${(i * 31) % 97}`, `value ${i}`]));
}

/** Runs the script once. With `fail`, some disk operations fail. */
function run(script: Step[], depth: number, fail?: (op: number) => number | undefined, label = ""): SimDisk {
  stats.runs++;
  now.value = 1000;
  let disk = new SimDisk();
  let models: Model[];
  let store: Store;
  let ops = 0;
  /** States left behind by calls that failed since the last change (7.2). */
  let failed: State[] = [];
  /** Opens the store until it works: open can fail too, and is then called again after a crash. */
  const reopen = (allowed: State[], where: string) => {
    for (;;) {
      disk.fail = fail && ((op) => fail(ops + op));
      disk.onPoint = depth > 0 ? () => crashEverywhere(disk, allowed, depth, `${where}, while opening`) : undefined;
      try {
        store = guard(`open, ${where}`, () => openStore(disk));
        disk.onPoint = undefined;
        break;
      } catch (e) {
        if (!(e instanceof InjectedError)) throw e;
        if (!disk.injected.includes(e)) throw new Wrong(`${where}: open threw an old error`);
      }
      ops += disk.ops;
      disk = disk.after(1e9, { changes: 0, part: 1, damage: "none" });
    }
    failed = [];
    models = checkView(store, allowed.map((a) => new Model(a, clock)), `after opening, ${where}`);
  };
  reopen([EMPTY], `${label}first opening`);
  script.forEach((step, i) => {
    const where = `${label}step ${i + 1}, ${show(step)}`;
    if (step[0] === "clock") { now.value = step[1]; return; }
    if (step[0] === "restart") {
      ops += disk.ops;
      const allowed = [...models.map((m) => m.state), ...failed];
      disk = disk.after(1e9, { changes: 0, part: 1, damage: "none" });
      reopen(allowed, where);
      return;
    }
    const injected = disk.injected.length;
    try {
      if (fail) {
        // Limits don't apply around failures, so only results and content are checked here.
        const { next, after } = onModels(models, step);
        const allowed = [...models.map((m) => m.state), ...failed, ...next.map((n) => n.model.state)];
        disk.onPoint = depth > 0 ? () => crashEverywhere(disk, allowed, depth, `${where}, during the call`) : undefined;
        let error: unknown;
        let got = "";
        const start = now.value;
        try { got = show2(guard(where, () => call(store, step))); } catch (e) { error = e; }
        disk.onPoint = undefined;
        now.value = after;
        if (error !== undefined) {
          if (!(error instanceof InjectedError)) throw error;
          if (!disk.injected.slice(injected).includes(error)) throw new Wrong(`${where}: threw a disk error from an earlier call`);
          // A disk error inside a transaction reaches the model as if the transaction had never run.
          for (const m of models) m.seen = Math.max(m.seen, start);
          failed.push(...next.map((n) => n.model.state));
          models = checkView(store, models, `${where}, which failed`);
        } else {
          const left = next.filter((n) => n.seen === got).map((n) => n.model);
          if (left.length === 0) throw new Wrong(`${where}: returned ${cut(got)}, expected ${cut(next[0]!.seen)}`);
          models = checkView(store, left, where);
          if (models.some((m) => m.changes > 0)) failed = [];
          if (step[0] === "compact") checkSize(disk, models[0]!, where);
        }
        if (depth > 0) crashEverywhere(disk, [...models.map((m) => m.state), ...failed], depth, `${where}, after it ${error ? "failed" : "returned"}`);
      } else models = checked(disk, store, models, step, depth, where);
    } finally { disk.onPoint = undefined; }
  });
  ops += disk.ops;
  const end = [...models!.map((m) => m.state), ...failed];
  disk = disk.after(0, { changes: 1e9, part: 1, damage: "none" });
  checkView(guard("open at the end", () => openStore(disk)), end.map((a) => new Model(a, clock)), `${label}opened again at the end`);
  disk.ops = ops;
  return disk;
}

let verdict = "pass";
try {
  const script = expand(test.script);
  const total = run(script, test.mode === "crash" ? 2 : 0).ops;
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
