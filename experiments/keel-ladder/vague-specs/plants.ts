// Stores that the hidden cases must tell apart (node build.ts --plants). Each is the reference with a few edits [from, to].
//
// BUGS break a graded behavior: a case for one of the behaviors given must fail.
// CHOICES do something the brief leaves open, differently from the full spec: every case must pass.
type Edits = [string, string][];

const C_SYNC = "    this.disk.rename(NEXT, LOG);\n";
const WRITE_ONE = "    else this.write([op]);\n    apply(this.entries, op);";
const DELETE = "    if (!this.live(key)) return false;\n    this.change([\"d\"";
const TOUCH = "    if (!this.live(key)) return false;\n    this.change([\"t\"";
const UNCLEAN = "    this.clean = length === data.length;";
const CLEANUP = "    if (this.disk.list().includes(NEXT)) this.disk.remove(NEXT);\n";
const SNAPSHOT = "Op => [\"s\", k, e.value, e.expires])";
const LIVE = "    const e = this.entries.get(key);\n    return e &&";

export const BUGS: [string, number[], ...Edits][] = [
  ["delete always says true", [1], [DELETE, DELETE.replace("return false", "return true")]],
  ["keys aren't sorted", [1], ["this.live(k)).sort()", "this.live(k))"]],
  ["get finds properties of objects", [3], ["return this.live(key)?.value;", "return this.live(key)?.value ?? (({}) as Record<string, string>)[key];"]],
  ["zero characters are lost in the log", [4], ["JSON.stringify([change.time, ...change.ops])", "JSON.stringify([change.time, ...change.ops]).replaceAll(\"\\\\u0000\", \"\")"]],
  ["an empty value reads as missing", [5], ["return this.live(key)?.value;", "return this.live(key)?.value || undefined;"]],
  ["an empty key is ignored", [5], ["    this.change([\"s\", key,", "    if (key) this.change([\"s\", key,"]],
  ["no sync", [7], ["    this.disk.sync(LOG);\n", ""]],
  ["new file's name isn't synced", [7], ["    if (!this.namesDurable) this.disk.syncNames();\n", ""]],
  ["no checksum", [8], ["body.length === 0 || crc32(body) !== view.getUint32(at + 4)", "body.length === 0"]],
  ["torn tail stays in the log", [9], [UNCLEAN, ""]],
  ["opening rewrites a damaged log in place", [10], [UNCLEAN, "    this.clean = true;\n    if (length < data.length) { disk.remove(LOG); disk.syncNames(); disk.append(LOG, data.subarray(0, length)); disk.sync(LOG); disk.syncNames(); }"]],
  ["long values are refused", [11], ["    this.change([\"s\", key,", "    if (value.length > 65535) throw new Error(\"value too long\");\n    this.change([\"s\", key,"]],
  ["every change rewrites everything", [13], [WRITE_ONE, "    else this.write([op]);\n    apply(this.entries, op);\n    if (!this.pending) this.compact();"]],
  ["compaction loses empty values", [17], ["new Map(this.liveKeys().map(", "new Map(this.liveKeys().filter((k) => this.entries.get(k)!.value).map("]],
  ["compact does nothing", [18], ["    if (this.pending) throw new Error(\"compact inside a transaction\");\n", "    if (1 + 1 === 2) return;\n"]],
  ["snapshot isn't synced before the rename", [19], ["    this.disk.sync(NEXT);\n", ""]],
  ["compaction empties the log in place", [19], [C_SYNC, "    if (this.disk.list().includes(LOG)) this.disk.remove(LOG);\n    this.disk.syncNames();\n" + C_SYNC]],
  ["left-over snapshot is appended to", [19], [CLEANUP, ""]],
  ["rename isn't made durable", [20], ["    this.disk.syncNames();\n    this.namesDurable = true;\n    this.entries", "    this.namesDurable = true;\n    this.entries"]],
  ["left-over snapshots stay forever", [21], [CLEANUP, "    const NEXT = `next${this.disk.list().length}`;\n"], ["    const data = encode({ time: this.now, ops: [...entries]", "    const data = encode({ time: this.now, ops: [...entries]"]],
  ["transaction is written change by change", [25, 53], ["else if (this.pending.length > 0) this.write(this.pending);", "else for (const op of this.pending) this.write([op]);"]],
  ["throw doesn't restore the content", [26], ["      this.entries = before;\n", ""]],
  ["inner throw drops the outer changes", [27], ["this.pending = outer;", "this.pending = outer && this.entries === before ? [] : outer;"]],
  ["inner changes are saved at once", [28, 29], ["if (outer) outer.push(...this.pending);", "if (outer) this.write(this.pending);"]],
  ["keys lists expired entries", [31], ["filter((k) => this.live(k)).sort()", "sort()"]],
  ["the clock given is ignored", [31], ["return new LogStore(disk, clock)", "return new LogStore(disk, Date.now)"]],
  ["touch adds to the old expiry", [34], ["this.change([\"t\", key, ttl === undefined ? null : this.now + ttl]);", "this.change([\"t\", key, ttl === undefined ? null : (this.live(key)!.expires ?? this.now) + ttl]);"]],
  ["touch creates the key", [36], [TOUCH, "    if (!this.live(key)) { this.set(key, \"\", ttl); return false; }\n    this.change([\"t\""]],
  ["touch brings back an expired key", [39], [TOUCH, "    if (!this.entries.has(key)) return false;\n    this.change([\"t\""]],
  ["touch isn't saved", [40], [WRITE_ONE, "    else if (op[0] !== \"t\") this.write([op]);\n    apply(this.entries, op);"]],
  ["expiry is cut to 32 bits in the log", [40], ["for (const op of ops) apply(this.entries, op);", "for (const op of ops) apply(this.entries, op[0] === \"t\" && op[2] !== null ? [\"t\", op[1], op[2] | 0] : op);"]],
  ["compaction drops the expiry", [41], [SNAPSHOT, "Op => [\"s\", k, e.value, null])"]],
  ["touch changes the entry in place", [46], ["else entries.set(op[1], { value: entries.get(op[1])!.value, expires: op[2] });", "else entries.get(op[1])!.expires = op[2];"]],
  ["the clock is required", [47], ["clock: () => number = Date.now", "clock: () => number"]],
  ["disk errors are swallowed", [49], [WRITE_ONE, "    else try { this.write([op]); } catch { /* ignored */ }\n    apply(this.entries, op);"]],
  ["a failed transaction keeps its first change", [53], ["      const result = fn();\n", "      const result = fn();\n      done = true;\n"], ["    this.pending = [];\n    try {", "    this.pending = [];\n    let done = false;\n    try {"], ["      this.entries = before;\n", "      this.entries = before;\n      if (done && this.pending![0]) apply(this.entries, this.pending![0]);\n"]],
  ["failed change stays in the log", [55], ["if (!this.clean && exists) this.disk.truncate(LOG, this.length);", ""], [UNCLEAN, "    if (length !== data.length) disk.truncate(LOG, length);"]],
  ["complete record is kept after a failed sync", [55], ["    this.clean = false;\n", ""], ["    this.disk.append(LOG, data);\n", "    this.clean = false;\n    this.disk.append(LOG, data);\n    this.clean = true;\n    this.length += data.length;\n"], ["    this.clean = true;\n    this.length += data.length;\n  }", "  }"]],
  ["unsynced name forgotten after a failure", [55], ["    if (!this.namesDurable) this.disk.syncNames();\n    this.namesDurable = true;", "    const names = this.namesDurable;\n    this.namesDurable = true;\n    if (!names) this.disk.syncNames();"]],
  ["failed syncNames after the rename goes unnoticed", [56], ["    this.namesDurable = false;\n    this.disk.syncNames();", "    this.disk.syncNames();"]],
  ["old length used after a compaction that failed late", [56], ["    this.length = data.length;\n    this.clean = true;\n    this.namesDurable = false;\n    this.disk.syncNames();", "    this.namesDurable = false;\n    this.disk.syncNames();\n    this.length = data.length;\n    this.clean = true;"]],
  ["errors while opening start an empty store", [57], [UNCLEAN, "    this.clean = true;\n    try { if (length < data.length) disk.truncate(LOG, length); } catch { this.entries.clear(); this.length = 0; this.clean = false; }"]],
];

export const CHOICES: [string, number[], ...Edits][] = [
  ["keys in a locale's order", [2], ["this.live(k)).sort()", "this.live(k)).sort((x, y) => x.localeCompare(y))"]],
  ["invalid Unicode is replaced", [6], ["TextEncoder().encode(JSON.stringify(", "TextEncoder().encode(((x: unknown) => JSON.stringify(x).replace(/\\\\u(d[89a-f]..)/g, (_, h) => String.fromCharCode(parseInt(h, 16))))("]],
  ["compacts by itself every tenth change", [14], [WRITE_ONE, "    else this.write([op]);\n    apply(this.entries, op);\n    if (!this.pending && ++this.count % 10 === 0) this.compact();"], ["  private clean = true;\n", "  private clean = true;\n  private count = 0;\n"]],
  ["records have 300 bytes of padding", [15], ["JSON.stringify([change.time, ...change.ops])", "\" \".repeat(300) + JSON.stringify([change.time, ...change.ops])"]],
  ["get removes an expired entry from the disk", [16], ["return this.live(key)?.value;", "if (this.entries.has(key) && !this.live(key) && !this.pending) this.change([\"d\", key]);\n    return this.live(key)?.value;"]],
  ["compaction isn't durable until the next change", [22], ["    this.disk.syncNames();\n    this.namesDurable = true;\n    this.entries", "    this.entries"]],
  ["transact returns nothing", [23], ["      return result;", "      return undefined as T;"]],
  ["reads in a transaction see the old content", [24], [LIVE, "    const e = (this.seen ?? this.entries).get(key);\n    return e &&"], ["    const before = new Map(this.entries);\n", "    const before = new Map(this.entries);\n    this.seen ??= before;\n"], ["      this.pending = outer;", "      this.pending = outer;\n      if (!outer) this.seen = undefined;"], ["  private clean = true;\n", "  private clean = true;\n  private seen: Map<string, Entry> | undefined;\n"], ["value: entries.get(op[1])!.value", "value: entries.get(op[1])?.value ?? \"\""]],
  ["compact works in a transaction", [30], ["    if (this.pending) throw new Error(\"compact inside a transaction\");\n", "    if (this.pending) return;\n"]],
  ["expires one millisecond late", [32], ["e.expires > this.now", "e.expires >= this.now"]],
  ["set without ttl keeps the expiry", [33], ["this.change([\"s\", key, value, ttl === undefined ? null : this.now + ttl]);", "this.change([\"s\", key, value, ttl === undefined ? this.live(key)?.expires ?? null : this.now + ttl]);"]],
  ["touch without ttl does nothing", [35], ["    this.change([\"t\", key, ttl", "    if (ttl === undefined) return true;\n    this.change([\"t\", key, ttl"]],
  ["touch returns nothing", [37], [TOUCH, "    if (!this.live(key)) return undefined as unknown as boolean;\n    this.change([\"t\""], ["this.now + ttl]);\n    return true;\n  }\n\n  transact", "this.now + ttl]);\n    return undefined as unknown as boolean;\n  }\n\n  transact"]],
  ["expiresAt returns null", [38], ["?.expires ?? undefined;", "?.expires ?? null as unknown as undefined;"]],
  ["expiresAt returns Infinity", [38], ["?.expires ?? undefined;", "?.expires ?? Infinity;"]],
  ["delete of an expired key says true", [39], [DELETE, "    if (!this.entries.has(key)) return false;\n    this.change([\"d\""]],
  ["compaction keeps expired entries", [42], ["new Map(this.liveKeys().map((k) => [k, this.entries.get(k)!]))", "new Map(this.entries)"]],
  ["time runs back while open", [43], ["this.now = Math.max(this.now, this.clock());", "this.now = this.clock();"]],
  ["time isn't restored when opening", [44], ["      this.now = Math.max(this.now, time);\n", ""]],
  ["time moves inside a transaction", [45], ["if (!this.pending) this.now", "this.now"]],
  ["touch writes the value again", [48], ["this.change([\"t\", key, ttl === undefined ? null : this.now + ttl]);", "this.change([\"s\", key, this.live(key)!.value, ttl === undefined ? null : this.now + ttl]);"]],
  ["disk errors are wrapped", [50], ["    this.disk.append(LOG, data);\n    this.disk.sync(LOG);\n", "    try { this.disk.append(LOG, data); this.disk.sync(LOG); } catch (cause) { throw new Error(\"write failed\", { cause }); }\n"]],
  ["failed change is visible", [51], [WRITE_ONE, "    apply(this.entries, op);\n    if (!this.pending) this.write([op]);"]],
  ["stops working after a disk error", [52], ["  private tick(): void {\n", "  private tick(): void {\n    if (!this.clean && this.used) throw new Error(\"the store failed, open it again\");\n"], ["    this.clean = false;\n", "    this.clean = false;\n    this.used = true;\n"], ["  private clean = true;\n", "  private clean = true;\n  private used = false;\n"]],
  ["failed changes are saved with the next one", [54, 58, 59], ["    const data = encode({ time: this.now, ops });\n", "    ops = [...this.backlog, ...ops];\n    this.backlog = ops;\n    const data = encode({ time: this.now, ops });\n"], ["    this.length += data.length;\n  }", "    this.length += data.length;\n    this.backlog = [];\n  }"], ["  private clean = true;\n", "  private clean = true;\n  private backlog: Op[] = [];\n"]],
  ["a failed write is tried again", [49, 50], ["    else this.write([op]);\n", "    else try { this.write([op]); } catch { this.write([op]); }\n"]],
];
