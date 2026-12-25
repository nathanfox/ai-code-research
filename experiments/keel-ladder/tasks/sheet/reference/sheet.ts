// Reference solution for all five sessions. Never copied into a workspace.

const COLS = 26;
const ROWS = 99;

// --- Formula syntax -------------------------------------------------------

interface Ref { col: number; row: number; absCol: boolean; absRow: boolean }
interface Range { from: Ref; to: Ref }
type RefToken =
  | { k: "cell"; ref: Ref }
  | { k: "range"; range: Range }
  | { k: "badref" };
/** A formula is its printed tokens; references are the only structured ones. */
type Token = RefToken | { k: "name"; name: string } | { k: "text"; text: string };

type ErrorValue = "#REF!" | "#VALUE!" | "#DIV/0!" | "#CYCLE!" | "#NAME?";
type Value =
  | { k: "int"; n: bigint }
  | { k: "text"; s: string }
  | { k: "error"; e: ErrorValue }
  | { k: "empty" };

type Expr =
  | { k: "int"; n: bigint }
  | { k: "ref"; token: RefToken | { k: "name"; name: string } }
  | { k: "neg"; arg: Expr }
  | { k: "bin"; op: string; left: Expr; right: Expr }
  | { k: "call"; fn: string; args: Expr[] }
  | { k: "paren"; arg: Expr };

interface Formula { tokens: Token[]; expr: Expr }
type Content =
  | { k: "int"; n: bigint }
  | { k: "text"; s: string }
  | { k: "formula"; f: Formula };

const FUNCTIONS = new Set(["SUM", "MIN", "MAX", "COUNT", "IF"]);

class FormulaError extends Error {}

function parseCell(word: string): Ref | null {
  const m = /^(\$?)([A-Za-z])(\$?)([1-9][0-9]?)$/.exec(word);
  if (!m) return null;
  return {
    col: m[2]!.toUpperCase().charCodeAt(0) - 65,
    row: Number(m[4]) - 1,
    absCol: m[1] === "$",
    absRow: m[3] === "$",
  };
}

function isName(word: string): boolean {
  return /^[A-Za-z][A-Za-z0-9_]*$/.test(word) && !/^[A-Za-z]+[0-9]+$/.test(word)
    && !FUNCTIONS.has(word.toUpperCase());
}

/** Put a range's corners in order. Each coordinate keeps its own `$`. */
function ordered(a: Ref, b: Ref): Range {
  const from = { ...a };
  const to = { ...b };
  if (from.col > to.col) {
    [from.col, to.col] = [to.col, from.col];
    [from.absCol, to.absCol] = [to.absCol, from.absCol];
  }
  if (from.row > to.row) {
    [from.row, to.row] = [to.row, from.row];
    [from.absRow, to.absRow] = [to.absRow, from.absRow];
  }
  return { from, to };
}

const LEXEME = /\s*(#REF!|[0-9]+|[A-Za-z$][A-Za-z0-9_$]*|<>|<=|>=|[-+*\/=<>(),:])/iy;

function lex(source: string): string[] {
  const out: string[] = [];
  const end = source.trimEnd().length;
  LEXEME.lastIndex = 0;
  let at = 0;
  while (at < end) {
    LEXEME.lastIndex = at;
    const m = LEXEME.exec(source);
    if (!m) throw new FormulaError();
    out.push(m[1]!);
    at = LEXEME.lastIndex;
  }
  return out;
}

function parseFormula(source: string): Formula {
  const words = lex(source);
  const tokens: Token[] = [];
  let i = 0;

  const text = (t: string) => tokens.push({ k: "text", text: t });
  const accept = (...options: string[]): string | null => {
    const w = words[i];
    if (w === undefined || !options.includes(w)) return null;
    i++;
    text(w);
    return w;
  };
  const expect = (w: string) => { if (!accept(w)) throw new FormulaError(); };

  function expression(): Expr {
    const left = sum();
    const op = accept("=", "<>", "<", ">", "<=", ">=");
    return op ? { k: "bin", op, left, right: sum() } : left;
  }
  function chain(next: () => Expr, ...ops: string[]): Expr {
    let left = next();
    for (let op = accept(...ops); op; op = accept(...ops)) left = { k: "bin", op, left, right: next() };
    return left;
  }
  const sum = () => chain(product, "+", "-");
  const product = () => chain(unary, "*", "/");
  function unary(): Expr {
    return accept("-") ? { k: "neg", arg: unary() } : primary();
  }
  function primary(): Expr {
    if (accept("(")) {
      const arg = expression();
      expect(")");
      return { k: "paren", arg };
    }
    const w = words[i++];
    if (w === undefined) throw new FormulaError();
    if (/^[0-9]+$/.test(w)) {
      const n = BigInt(w);
      text(String(n));
      return { k: "int", n };
    }
    const upper = w.toUpperCase();
    if (FUNCTIONS.has(upper)) return call(upper);
    let token: RefToken | { k: "name"; name: string };
    const ref = parseCell(w);
    if (upper === "#REF!") token = { k: "badref" };
    else if (ref) token = { k: "cell", ref };
    else if (isName(w)) token = { k: "name", name: upper };
    else throw new FormulaError();
    tokens.push(token);
    return { k: "ref", token };
  }
  function call(fn: string): Expr {
    text(fn);
    expect("(");
    const args: Expr[] = [];
    do args.push(argument(fn)); while (accept(","));
    expect(")");
    if (fn === "IF" && args.length !== 3) throw new FormulaError();
    return { k: "call", fn, args };
  }
  function argument(fn: string): Expr {
    if (words[i + 1] !== ":" || fn === "IF") return expression();
    const a = parseCell(words[i]!);
    const b = parseCell(words[i + 2] ?? "");
    if (!a || !b) throw new FormulaError();
    i += 3;
    const token: RefToken = { k: "range", range: ordered(a, b) };
    tokens.push(token);
    return { k: "ref", token };
  }

  const expr = expression();
  if (i !== words.length) throw new FormulaError();
  return { tokens, expr };
}

const cellName = (col: number, row: number) => String.fromCharCode(65 + col) + (row + 1);
const printRef = (r: Ref) =>
  (r.absCol ? "$" : "") + String.fromCharCode(65 + r.col) + (r.absRow ? "$" : "") + (r.row + 1);

function printToken(t: Token): string {
  switch (t.k) {
    case "cell": return printRef(t.ref);
    case "range": return `${printRef(t.range.from)}:${printRef(t.range.to)}`;
    case "badref": return "#REF!";
    case "name": return t.name;
    case "text": return t.text;
  }
}
const printFormula = (f: Formula) => "=" + f.tokens.map(printToken).join("");

// --- Rewriting references -------------------------------------------------

type Rewrite = (t: RefToken) => RefToken;

/** Rewrites every reference. Returns the same object if nothing changed. */
function rewriteFormula(f: Formula, rewrite: Rewrite): Formula {
  let changed = false;
  const tokens = f.tokens.map((t) => {
    if (t.k === "text" || t.k === "name") return t;
    const next = rewrite(t);
    if (next !== t) changed = true;
    return next;
  });
  return changed ? rebuild(tokens) : f;
}

/** Rebuild the expression from rewritten tokens. A `#REF!` that replaced a range stays one argument. */
function rebuild(tokens: Token[]): Formula {
  return parseFormula(tokens.map(printToken).join(" "));
}

interface Rect { c1: number; r1: number; c2: number; r2: number }
const rectOf = (r: Range): Rect => ({ c1: r.from.col, r1: r.from.row, c2: r.to.col, r2: r.to.row });
const inside = (c: number, r: number, a: Rect) => c >= a.c1 && c <= a.c2 && r >= a.r1 && r <= a.r2;

type Axis = "row" | "col";
const sizeOf = (axis: Axis) => (axis === "row" ? ROWS : COLS);

function insertRewrite(axis: Axis, at: number, count: number): Rewrite {
  const size = sizeOf(axis);
  const moved = (n: number) => (n >= at ? n + count : n);
  return (t) => {
    if (t.k === "cell") {
      const n = moved(t.ref[axis]);
      if (n === t.ref[axis]) return t;
      return n < size ? { k: "cell", ref: { ...t.ref, [axis]: n } } : { k: "badref" };
    }
    if (t.k === "range") {
      const a = moved(t.range.from[axis]);
      const b = Math.min(moved(t.range.to[axis]), size - 1);
      if (a >= size) return { k: "badref" };
      if (a === t.range.from[axis] && b === t.range.to[axis]) return t;
      return { k: "range", range: { from: { ...t.range.from, [axis]: a }, to: { ...t.range.to, [axis]: b } } };
    }
    return t;
  };
}

function deleteRewrite(axis: Axis, at: number, count: number): Rewrite {
  const end = at + count; // first survivor below
  const gone = (n: number) => n >= at && n < end;
  const moved = (n: number) => (n >= end ? n - count : n);
  return (t) => {
    if (t.k === "cell") {
      if (gone(t.ref[axis])) return { k: "badref" };
      const n = moved(t.ref[axis]);
      return n === t.ref[axis] ? t : { k: "cell", ref: { ...t.ref, [axis]: n } };
    }
    if (t.k === "range") {
      const { from, to } = t.range;
      if (gone(from[axis]) && gone(to[axis])) return { k: "badref" };
      const a = gone(from[axis]) ? at : moved(from[axis]);
      const b = gone(to[axis]) ? at - 1 : moved(to[axis]);
      if (a === from[axis] && b === to[axis]) return t;
      return { k: "range", range: { from: { ...from, [axis]: a }, to: { ...to, [axis]: b } } };
    }
    return t;
  };
}

function copyRewrite(dc: number, dr: number): Rewrite {
  const shift = (r: Ref): Ref | null => {
    const col = r.absCol ? r.col : r.col + dc;
    const row = r.absRow ? r.row : r.row + dr;
    return col >= 0 && col < COLS && row >= 0 && row < ROWS ? { ...r, col, row } : null;
  };
  return (t) => {
    if (t.k === "cell") {
      const ref = shift(t.ref);
      return ref ? { k: "cell", ref } : { k: "badref" };
    }
    if (t.k === "range") {
      const a = shift(t.range.from);
      const b = shift(t.range.to);
      return a && b ? { k: "range", range: ordered(a, b) } : { k: "badref" };
    }
    return t;
  };
}

function moveRewrite(source: Rect, dc: number, dr: number): Rewrite {
  const target = { c1: source.c1 + dc, r1: source.r1 + dr, c2: source.c2 + dc, r2: source.r2 + dr };
  const shift = (r: Ref): Ref => ({ ...r, col: r.col + dc, row: r.row + dr });
  return (t) => {
    if (t.k === "cell") {
      if (inside(t.ref.col, t.ref.row, source)) return { k: "cell", ref: shift(t.ref) };
      return inside(t.ref.col, t.ref.row, target) ? { k: "badref" } : t;
    }
    if (t.k === "range") {
      const { from, to } = t.range;
      return inside(from.col, from.row, source) && inside(to.col, to.row, source)
        ? { k: "range", range: { from: shift(from), to: shift(to) } } : t;
    }
    return t;
  };
}

// --- The sheet ------------------------------------------------------------

/** Immutable: every change makes a new state, so undo keeps references to old ones. */
interface State {
  cells: ReadonlyMap<number, Content>; // key: row * COLS + col
  names: ReadonlyMap<string, RefToken>;
}
const keyOf = (col: number, row: number) => row * COLS + col;

function rewriteAll(state: State, rewrite: Rewrite): State {
  const cells = new Map<number, Content>();
  for (const [k, c] of state.cells) {
    cells.set(k, c.k === "formula" ? { k: "formula", f: rewriteFormula(c.f, rewrite) } : c);
  }
  const names = new Map([...state.names].map(([n, t]) => [n, rewrite(t)] as const));
  return { cells, names };
}

// --- Evaluation -----------------------------------------------------------

const EMPTY: Value = { k: "empty" };
const int = (n: bigint): Value => ({ k: "int", n });
const err = (e: ErrorValue): Value => ({ k: "error", e });

class Evaluator {
  private readonly state: State;
  private readonly values = new Map<number, Value>();
  private readonly cyclic: Set<number>;

  constructor(state: State) {
    this.state = state;
    this.cyclic = this.findCycles();
  }

  private resolve(t: RefToken | { k: "name"; name: string }): RefToken | null {
    return t.k === "name" ? this.state.names.get(t.name) ?? null : t;
  }

  private *cellsIn(r: Range): Generator<number> {
    for (let row = r.from.row; row <= r.to.row; row++) {
      for (let col = r.from.col; col <= r.to.col; col++) yield keyOf(col, row);
    }
  }

  private refersTo(key: number): number[] {
    const c = this.state.cells.get(key);
    if (c?.k !== "formula") return [];
    const out = new Set<number>();
    for (const token of c.f.tokens) {
      if (token.k === "text") continue;
      const t = this.resolve(token);
      if (t?.k === "cell") out.add(keyOf(t.ref.col, t.ref.row));
      if (t?.k === "range") for (const k of this.cellsIn(t.range)) out.add(k);
    }
    return [...out];
  }

  /** Tarjan's strongly connected components. A cell is on a cycle if its component has others, or itself. */
  private findCycles(): Set<number> {
    const cyclic = new Set<number>();
    const index = new Map<number, number>();
    const low = new Map<number, number>();
    const stack: number[] = [];
    const onStack = new Set<number>();
    const visit = (v: number) => {
      index.set(v, index.size);
      low.set(v, index.get(v)!);
      stack.push(v);
      onStack.add(v);
      const next = this.refersTo(v);
      for (const w of next) {
        if (!index.has(w)) {
          visit(w);
          low.set(v, Math.min(low.get(v)!, low.get(w)!));
        } else if (onStack.has(w)) low.set(v, Math.min(low.get(v)!, index.get(w)!));
      }
      if (low.get(v) !== index.get(v)) return;
      const component: number[] = [];
      let w: number;
      do {
        w = stack.pop()!;
        onStack.delete(w);
        component.push(w);
      } while (w !== v);
      if (component.length > 1 || next.includes(v)) for (const c of component) cyclic.add(c);
    };
    for (const [k, c] of this.state.cells) if (c.k === "formula" && !index.has(k)) visit(k);
    return cyclic;
  }

  value(key: number): Value {
    const known = this.values.get(key);
    if (known) return known;
    const c = this.state.cells.get(key);
    let v: Value;
    if (!c) v = EMPTY;
    else if (c.k !== "formula") v = c;
    else if (this.cyclic.has(key)) v = err("#CYCLE!");
    else {
      v = this.evaluate(c.f.expr);
      if (v.k === "empty") v = int(0n);
    }
    this.values.set(key, v);
    return v;
  }

  private evaluate(e: Expr): Value {
    switch (e.k) {
      case "int": return e;
      case "paren": return this.evaluate(e.arg);
      case "ref": {
        const t = this.resolve(e.token);
        if (!t) return err("#NAME?");
        if (t.k === "badref") return err("#REF!");
        if (t.k === "range") return err("#VALUE!");
        return this.value(keyOf(t.ref.col, t.ref.row));
      }
      case "neg": {
        const v = operand(this.evaluate(e.arg));
        return v.k === "int" ? int(-v.n) : v;
      }
      case "bin": return binary(e.op, this.evaluate(e.left), this.evaluate(e.right));
      case "call": return e.fn === "IF" ? this.choose(e.args) : this.aggregate(e.fn, e.args);
    }
  }

  private choose(args: Expr[]): Value {
    const test = operand(this.evaluate(args[0]!));
    if (test.k !== "int") return test;
    return this.evaluate(test.n !== 0n ? args[1]! : args[2]!);
  }

  private aggregate(fn: string, args: Expr[]): Value {
    const ints: bigint[] = [];
    for (const arg of args) {
      const t = arg.k === "ref" ? this.resolve(arg.token) : null;
      if (t?.k === "cell" || t?.k === "range") {
        const range = t.k === "range" ? t.range : { from: t.ref, to: t.ref };
        for (const k of this.cellsIn(range)) {
          const v = this.value(k);
          if (v.k === "error") return v;
          if (v.k === "int") ints.push(v.n);
        }
      } else {
        const v = operand(this.evaluate(arg));
        if (v.k !== "int") return v;
        ints.push(v.n);
      }
    }
    if (fn === "COUNT") return int(BigInt(ints.length));
    if (fn === "SUM") return int(ints.reduce((a, b) => a + b, 0n));
    if (ints.length === 0) return int(0n);
    return int(ints.reduce((a, b) => ((fn === "MIN") === (b < a) ? b : a)));
  }
}

/** An operand as an integer or an error. */
function operand(v: Value): Extract<Value, { k: "int" | "error" }> {
  if (v.k === "empty") return { k: "int", n: 0n };
  if (v.k === "text") return { k: "error", e: "#VALUE!" };
  return v;
}

function binary(op: string, left: Value, right: Value): Value {
  if (left.k === "error") return left;
  if (right.k === "error") return right;
  const a = operand(left);
  const b = operand(right);
  if (a.k === "error") return a;
  if (b.k === "error") return b;
  const x = a.n;
  const y = b.n;
  const flag = (t: boolean) => int(t ? 1n : 0n);
  switch (op) {
    case "+": return int(x + y);
    case "-": return int(x - y);
    case "*": return int(x * y);
    case "/": return y === 0n ? err("#DIV/0!") : int(x / y);
    case "=": return flag(x === y);
    case "<>": return flag(x !== y);
    case "<": return flag(x < y);
    case ">": return flag(x > y);
    case "<=": return flag(x <= y);
    default: return flag(x >= y);
  }
}

const printValue = (v: Value): string =>
  v.k === "int" ? String(v.n) : v.k === "text" ? v.s : v.k === "error" ? v.e : "(empty)";

// --- Commands -------------------------------------------------------------

class CommandError extends Error {
  readonly line: string;
  constructor(kind: "command" | "formula" | "full" | "undo" | "redo" | "transaction" | "name") {
    super(kind);
    this.line = `ERR ${kind}`;
  }
}
const malformed = () => new CommandError("command");

function argCell(word: string | undefined): Ref {
  const ref = word === undefined || word.includes("$") ? null : parseCell(word);
  if (!ref) throw malformed();
  return ref;
}

function argTarget(word: string | undefined): RefToken {
  const parts = (word ?? "").split(":");
  if (parts.length === 1) return { k: "cell", ref: argCell(word) };
  if (parts.length !== 2) throw malformed();
  return { k: "range", range: ordered(argCell(parts[0]), argCell(parts[1])) };
}

function argRect(word: string | undefined): Rect {
  const t = argTarget(word);
  if (t.k === "range") return rectOf(t.range);
  if (t.k === "cell") return rectOf({ from: t.ref, to: t.ref });
  throw malformed();
}

function argCount(word: string | undefined): number {
  if (word === undefined) return 1;
  if (!/^[1-9][0-9]*$/.test(word)) throw malformed();
  return Number(word);
}

function parseContent(text: string): Content {
  if (text.startsWith("=")) {
    try {
      return { k: "formula", f: parseFormula(text.slice(1)) };
    } catch (e) {
      if (e instanceof FormulaError) throw new CommandError("formula");
      throw e;
    }
  }
  return /^-?[0-9]+$/.test(text) ? { k: "int", n: BigInt(text) } : { k: "text", s: text };
}

class Sheet {
  private state: State = { cells: new Map(), names: new Map() };
  private undoStack: State[] = [];
  private redoStack: State[] = [];
  private transaction: { before: State; changed: boolean } | null = null;
  private evaluator: Evaluator | null = null;

  execute(line: string): string[] {
    const words = line.split(/ +/);
    const args = words.slice(1);
    const arity = (min: number, max = min) => {
      if (args.length < min || args.length > max) throw malformed();
    };
    switch (words[0]!.toUpperCase()) {
      case "SET": {
        arity(2, Infinity);
        const { col, row } = argCell(args[0]);
        const content = parseContent(/^\S+ +\S+ +(.*)$/.exec(line)![1]!);
        return this.changeCells((cells) => cells.set(keyOf(col, row), content));
      }
      case "CLEAR": {
        arity(1);
        const rect = argRect(args[0]);
        return this.changeCells((cells) => {
          for (const k of cells.keys()) if (inside(k % COLS, Math.floor(k / COLS), rect)) cells.delete(k);
        });
      }
      case "GET": {
        arity(1);
        const { col, row } = argCell(args[0]);
        return [printValue(this.values().value(keyOf(col, row)))];
      }
      case "FORMULA": {
        arity(1);
        const { col, row } = argCell(args[0]);
        const c = this.state.cells.get(keyOf(col, row));
        return [c?.k === "formula" ? printFormula(c.f) : printValue(c ?? EMPTY)];
      }
      case "SHOW": {
        arity(0);
        const keys = [...this.state.cells.keys()].sort((a, b) => a - b);
        const values = this.values();
        return keys.length === 0 ? ["(no cells)"]
          : keys.map((k) => `${cellName(k % COLS, Math.floor(k / COLS))} = ${printValue(values.value(k))}`);
      }
      case "INSERT": case "DELETE": {
        arity(2, 3);
        const axis = args[0]!.toUpperCase() === "ROW" ? "row" : args[0]!.toUpperCase() === "COL" ? "col" : null;
        if (!axis) throw malformed();
        const count = argCount(args[2]);
        if (axis === "col" && !/^[A-Za-z]$/.test(args[1]!)) throw malformed();
        const at = axis === "row" ? argCount(args[1]) - 1 : args[1]!.toUpperCase().charCodeAt(0) - 65;
        if (at + count > sizeOf(axis)) throw malformed();
        return this.shiftCells(axis, at, count, words[0]!.toUpperCase() === "INSERT");
      }
      case "COPY": case "MOVE": {
        arity(2);
        const source = argRect(args[0]);
        const target = argCell(args[1]);
        const dc = target.col - source.c1;
        const dr = target.row - source.r1;
        if (source.c2 + dc >= COLS || source.r2 + dr >= ROWS) throw new CommandError("full");
        return this.transfer(source, dc, dr, words[0]!.toUpperCase() === "MOVE");
      }
      case "UNDO": {
        arity(0, 1);
        return this.travel(this.undoStack, this.redoStack, argCount(args[0]), "undo");
      }
      case "REDO": {
        arity(0, 1);
        return this.travel(this.redoStack, this.undoStack, argCount(args[0]), "redo");
      }
      case "BEGIN": {
        arity(0);
        if (this.transaction) throw new CommandError("transaction");
        this.transaction = { before: this.state, changed: false };
        return ["OK"];
      }
      case "COMMIT": case "ROLLBACK": {
        arity(0);
        const t = this.transaction;
        if (!t) throw new CommandError("transaction");
        this.transaction = null;
        if (words[0]!.toUpperCase() === "ROLLBACK") this.show(t.before);
        else if (t.changed) this.record(t.before);
        return ["OK"];
      }
      case "NAME": {
        arity(2);
        const target = argTarget(args[1]);
        if (!isName(args[0]!)) throw new CommandError("name");
        const names = new Map(this.state.names).set(args[0]!.toUpperCase(), target);
        return this.change({ ...this.state, names });
      }
      case "UNNAME": {
        arity(1);
        const names = new Map(this.state.names);
        if (!names.delete(args[0]!.toUpperCase())) throw new CommandError("name");
        return this.change({ ...this.state, names });
      }
      case "NAMES": {
        arity(0);
        const names = [...this.state.names.keys()].sort();
        return names.length === 0 ? ["(no names)"]
          : names.map((n) => `${n} = ${printToken(this.state.names.get(n)!)}`);
      }
      default: throw malformed();
    }
  }

  private values(): Evaluator {
    return (this.evaluator ??= new Evaluator(this.state));
  }

  private show(state: State): void {
    this.state = state;
    this.evaluator = null;
  }

  private record(before: State): void {
    this.undoStack.push(before);
    this.redoStack.length = 0;
  }

  private change(next: State): string[] {
    if (this.transaction) this.transaction.changed = true;
    else this.record(this.state);
    this.show(next);
    return ["OK"];
  }

  private changeCells(edit: (cells: Map<number, Content>) => void): string[] {
    const cells = new Map(this.state.cells);
    edit(cells);
    return this.change({ ...this.state, cells });
  }

  private travel(from: State[], to: State[], count: number, kind: "undo" | "redo"): string[] {
    if (this.transaction) throw new CommandError("transaction");
    if (from.length < count) throw new CommandError(kind);
    let state = this.state;
    for (let i = 0; i < count; i++) {
      to.push(state);
      state = from.pop()!;
    }
    this.show(state);
    return ["OK"];
  }

  private shiftCells(axis: Axis, at: number, count: number, insert: boolean): string[] {
    const rewritten = rewriteAll(this.state, (insert ? insertRewrite : deleteRewrite)(axis, at, count));
    const cells = new Map<number, Content>();
    for (const [k, c] of rewritten.cells) {
      const pos = { col: k % COLS, row: Math.floor(k / COLS) };
      if (!insert && pos[axis] >= at && pos[axis] < at + count) continue;
      if (pos[axis] >= at) pos[axis] += insert ? count : -count;
      if (pos[axis] >= sizeOf(axis)) throw new CommandError("full");
      cells.set(keyOf(pos.col, pos.row), c);
    }
    return this.change({ ...rewritten, cells });
  }

  private transfer(source: Rect, dc: number, dr: number, move: boolean): string[] {
    const base = move ? rewriteAll(this.state, moveRewrite(source, dc, dr)) : this.state;
    const cells = new Map(base.cells);
    const each = (f: (k: number, target: number) => void) => {
      for (let r = source.r1; r <= source.r2; r++) {
        for (let c = source.c1; c <= source.c2; c++) f(keyOf(c, r), keyOf(c + dc, r + dr));
      }
    };
    if (move) each((k) => cells.delete(k));
    const shift = copyRewrite(dc, dr);
    each((k, target) => {
      const c = base.cells.get(k);
      if (!c) cells.delete(target);
      else if (move || c.k !== "formula") cells.set(target, c);
      else cells.set(target, { k: "formula", f: rewriteFormula(c.f, shift) });
    });
    return this.change({ ...base, cells });
  }
}

export function run(script: string): string {
  const sheet = new Sheet();
  const out: string[] = [];
  for (const raw of script.split("\n")) {
    const line = raw.trim();
    if (line === "" || line.startsWith("#")) continue;
    try {
      out.push(...sheet.execute(line));
    } catch (e) {
      if (!(e instanceof CommandError)) throw e;
      out.push(e.line);
    }
  }
  return out.map((l) => l + "\n").join("");
}
