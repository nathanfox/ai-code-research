// Compare reference/ and second/ on random scripts, and shrink any disagreement.
//
//   node fuzz.ts [scripts] [seed] [path of the other implementation]
import { run as reference } from "./reference/sheet.ts";

const count = Number(process.argv[2] ?? 20000);
const seed = Number(process.argv[3] ?? 1);
const { run: second } = await import(process.argv[4] ?? "./second/sheet.ts") as { run: (s: string) => string };

let state = 0;
const rnd = (n: number) => { // mulberry32
  state = (state + 0x6d2b79f5) | 0;
  let t = Math.imul(state ^ (state >>> 15), 1 | state);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) % n;
};
const pick = <T>(xs: readonly T[]): T => xs[rnd(xs.length)]!;
const chance = (percent: number) => rnd(100) < percent;

// A small busy corner, and sometimes the far edges, where clamping happens.
const col = () => (chance(85) ? pick(["A", "B", "C", "D"]) : pick(["Y", "Z"]));
const row = () => (chance(85) ? 1 + rnd(5) : 97 + rnd(3));
const cell = () => `${col()}${row()}`;
const range = () => `${cell()}:${cell()}`;
const area = () => (chance(50) ? cell() : range());
const dollar = () => (chance(20) ? "$" : "");
const ref = () => `${dollar()}${col()}${dollar()}${row()}`;
const NAMES = ["x", "Tot", "r_1", "A1B"];
const sp = () => (chance(8) ? " " : "");

function expr(depth: number): string {
  if (depth <= 0 || chance(25)) {
    const k = rnd(20);
    if (k < 10) return ref();
    if (k < 15) return pick(["0", "1", "2", "7", "012"]);
    if (k < 18) return pick(NAMES);
    return pick(["#REF!", "1/0", "A100", "#ref!"]);
  }
  const k = rnd(12);
  if (k < 5) return `${expr(depth - 1)}${sp()}${pick(["+", "-", "*", "/"])}${sp()}${expr(depth - 1)}`;
  if (k === 5) return `(${expr(depth - 1)})`;
  if (k === 6) return `-${expr(depth - 1)}`;
  if (k === 7) return `(${expr(depth - 1)}${pick(["=", "<>", "<", ">", "<=", ">="])}${expr(depth - 1)})`;
  if (k === 8) return `if(${expr(depth - 1)},${expr(depth - 1)},${expr(depth - 1)})`;
  const args = Array.from({ length: 1 + rnd(3) }, () =>
    chance(45) ? `${ref()}${sp()}:${sp()}${ref()}` : chance(30) ? pick(NAMES) : expr(depth - 1));
  return `${pick(["SUM", "MIN", "max", "COUNT"])}(${args.join(",")})`;
}
function content(): string {
  const k = rnd(10);
  if (k < 2) return pick(["5", "-3", "0", "007", "-0", "12345678901234567890"]);
  if (k < 3) return pick(["text", "+1", "two  words", "#REF!", "A1", "(empty)"]);
  let f = expr(3);
  if (chance(4)) { // damage it a little
    const at = rnd(f.length + 1);
    f = f.slice(0, at) + pick(["", ")", "(", ":", " ", "$", "<", "1", ","]) + f.slice(at + 1);
  }
  return `=${sp()}${f}`;
}
function command(): string {
  const n = () => (chance(70) ? "" : ` ${pick(["1", "2", "3", "50", "0"])}`);
  const k = rnd(100);
  if (k < 40) return `SET ${cell()} ${content()}`;
  if (k < 44) return `CLEAR ${area()}`;
  if (k < 54) return `${pick(["INSERT", "DELETE"])} ${chance(50) ? `ROW ${row()}` : `COL ${col()}`}${n()}`;
  if (k < 61) return `COPY ${area()} ${cell()}`;
  if (k < 69) return `MOVE ${area()} ${cell()}`;
  if (k < 75) return `UNDO${n()}`;
  if (k < 79) return `REDO${n()}`;
  if (k < 81) return "BEGIN";
  if (k < 83) return pick(["COMMIT", "ROLLBACK"]);
  if (k < 88) return `NAME ${chance(95) ? pick(NAMES) : pick(["A1", "sum", "a-b"])} ${area()}`;
  if (k < 90) return `UNNAME ${pick(NAMES)}`;
  if (k < 91) return "NAMES";
  if (k < 94) return "SHOW";
  if (k < 97) return `FORMULA ${cell()}`;
  return pick(["GET A1", "SET A1", "foo", "SHOW x", "# note", "", "get z99 1", "CLEAR $A$1"]);
}
/** End by printing everything, so that no difference stays hidden. */
const probe = ["SHOW", "NAMES", ...["A", "B", "C", "D", "E", "F", "X", "Y", "Z"].flatMap((c) =>
  [1, 2, 3, 4, 5, 6, 7, 8, 96, 97, 98, 99].map((r) => `FORMULA ${c}${r}`))];
const safe = (f: (s: string) => string, s: string) => { try { return f(s); } catch (e) { return `threw ${e}`; } };
const differs = (lines: string[]) => {
  const script = [...lines, ...probe].join("\n");
  return safe(reference, script) !== safe(second, script);
};

let found = 0;
const outputs = new Map<string, number>();
for (let i = 0; i < count && found < 5; i++) {
  state = (seed * 1_000_003 + i) | 0;
  let lines = Array.from({ length: 5 + rnd(30) }, command);
  for (const l of reference(lines.join("\n")).split("\n")) {
    const kind = /^ERR \w+$/.exec(l)?.[0] ?? /#[A-Z/0]+[!?]/.exec(l)?.[0] ?? (l === "OK" ? "OK" : "");
    if (kind) outputs.set(kind, (outputs.get(kind) ?? 0) + 1);
  }
  if (!differs(lines)) continue;
  found++;
  for (let again = true; again;) {
    again = false;
    for (let j = lines.length - 1; j >= 0; j--) {
      const fewer = lines.toSpliced(j, 1);
      if (differs(fewer)) { lines = fewer; again = true; }
    }
  }
  const script = [...lines, ...probe].join("\n");
  const [a, b] = [safe(reference, script).split("\n"), safe(second, script).split("\n")];
  const at = a.findIndex((l, j) => l !== b[j]);
  console.log(`\nDISAGREE (script ${i})\n  ${lines.join("\n  ")}\n  reference: ${a[at]}\n  second:    ${b[at]}`);
}
console.log(`\n${count} scripts, seed ${seed}: ${found} disagreements. Outputs seen:`, Object.fromEntries(outputs));
process.exitCode = found ? 1 : 0;
