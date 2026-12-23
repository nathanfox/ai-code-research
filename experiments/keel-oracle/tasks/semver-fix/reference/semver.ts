export class SemverError extends Error {
  override name = "SemverError";
}

type Version = { major: number; minor: number; patch: number; pre: string[] };
type Op = "=" | ">" | ">=" | "<" | "<=";
type Comparator = { op: Op; v: Version; written: boolean };

const NUM = "(0|[1-9]\\d*)";
const IDENT = "[0-9A-Za-z-]+";
const VERSION = new RegExp(`^${NUM}\\.${NUM}\\.${NUM}(?:-(${IDENT}(?:\\.${IDENT})*))?$`);

function parseVersion(text: string): Version {
  const m = typeof text === "string" ? VERSION.exec(text) : null;
  if (!m) throw new SemverError(`invalid version: ${JSON.stringify(text)}`);
  const pre = m[4] === undefined ? [] : m[4].split(".");
  for (const id of pre) {
    if (/^\d+$/.test(id) && id.length > 1 && id[0] === "0") {
      throw new SemverError(`numeric prerelease identifier with a leading zero: ${JSON.stringify(text)}`);
    }
  }
  const n = (s: string) => {
    const x = Number(s);
    if (!Number.isSafeInteger(x)) throw new SemverError(`number too large: ${JSON.stringify(text)}`);
    return x;
  };
  return { major: n(m[1]), minor: n(m[2]), patch: n(m[3]), pre };
}

function compareIdent(a: string, b: string): number {
  const an = /^\d+$/.test(a);
  const bn = /^\d+$/.test(b);
  if (an && bn) return Number(a) - Number(b);
  if (an) return -1;
  if (bn) return 1;
  return a < b ? -1 : a > b ? 1 : 0;
}

function compare(a: Version, b: Version): number {
  if (a.major !== b.major) return a.major - b.major;
  if (a.minor !== b.minor) return a.minor - b.minor;
  if (a.patch !== b.patch) return a.patch - b.patch;
  if (a.pre.length === 0 || b.pre.length === 0) return b.pre.length - a.pre.length;
  for (let i = 0; i < Math.min(a.pre.length, b.pre.length); i++) {
    const c = compareIdent(a.pre[i], b.pre[i]);
    if (c !== 0) return c;
  }
  return a.pre.length - b.pre.length;
}

function parseComparator(text: string): Comparator[] {
  const m = /^(\^|~|>=|<=|>|<|=)?(.*)$/.exec(text)!;
  const op = m[1] ?? "=";
  const v = parseVersion(m[2]);
  const rel = (major: number, minor: number, patch: number): Version => ({ major, minor, patch, pre: [] });
  if (op === "^" || op === "~") {
    const upper =
      op === "~" ? rel(v.major, v.minor + 1, 0)
      : v.major > 0 ? rel(v.major + 1, 0, 0)
      : v.minor > 0 ? rel(0, v.minor + 1, 0)
      : rel(0, 0, v.patch + 1);
    return [{ op: ">=", v, written: true }, { op: "<", v: upper, written: false }];
  }
  return [{ op: op as Op, v, written: true }];
}

function test(c: Comparator, v: Version): boolean {
  const r = compare(v, c.v);
  switch (c.op) {
    case "=": return r === 0;
    case ">": return r > 0;
    case ">=": return r >= 0;
    case "<": return r < 0;
    case "<=": return r <= 0;
  }
}

function parseRange(range: string): Comparator[][] {
  if (typeof range !== "string") throw new SemverError("range must be a string");
  return range.split("||").map((set) => {
    const parts = set.trim().split(/ +/).filter((p) => p !== "");
    if (parts.length === 0) throw new SemverError(`empty comparator set in ${JSON.stringify(range)}`);
    return parts.flatMap(parseComparator);
  });
}

/** Reports whether `version` satisfies `range`. See SPEC.md. */
export function satisfies(version: string, range: string): boolean {
  const v = parseVersion(version);
  const sets = parseRange(range);
  return sets.some((set) => {
    if (!set.every((c) => test(c, v))) return false;
    if (v.pre.length === 0) return true;
    return set.some(
      (c) => c.written && c.v.pre.length > 0 &&
        c.v.major === v.major && c.v.minor === v.minor && c.v.patch === v.patch,
    );
  });
}
