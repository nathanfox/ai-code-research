// A small spreadsheet engine, written from spec/1-base.md to spec/5-names.md.
// Section numbers in comments refer to those files.

// ---------------------------------------------------------------------------
// Positions. A position is [row, col], both counted from 0. Many rules are the
// same for rows and columns, so they take an axis: 0 for rows, 1 for columns.

type Axis = 0 | 1;
type Pair<T> = [T, T];

const ROWS = 99;
const COLS = 26;
const LIMIT: Pair<number> = [ROWS, COLS];

// ---------------------------------------------------------------------------
// References as they appear in formulas and as targets of names.
// `abs` tells which parts have a `$` (always false in the target of a name).

type CellRef = { kind: 'cell'; pos: Pair<number>; abs: Pair<boolean> };
// from[axis] <= to[axis] on both axes (2.2, 5.1).
type RangeRef = {
  kind: 'range';
  from: Pair<number>;
  to: Pair<number>;
  fromAbs: Pair<boolean>;
  toAbs: Pair<boolean>;
};
type DeadRef = { kind: 'dead' }; // #REF!
type NameRef = { kind: 'name'; name: string };

type Target = CellRef | RangeRef | DeadRef;
type Reference = Target | NameRef;

const DEAD: DeadRef = { kind: 'dead' };

function columnLetter(col: number): string {
  return String.fromCharCode(65 + col);
}

function cellName(row: number, col: number): string {
  return columnLetter(col) + String(row + 1);
}

function printCorner(pos: Pair<number>, abs: Pair<boolean>): string {
  return (abs[1] ? '$' : '') + columnLetter(pos[1]) + (abs[0] ? '$' : '') + String(pos[0] + 1);
}

function printReference(ref: Reference): string {
  switch (ref.kind) {
    case 'cell':
      return printCorner(ref.pos, ref.abs);
    case 'range':
      return printCorner(ref.from, ref.fromAbs) + ':' + printCorner(ref.to, ref.toAbs);
    case 'dead':
      return '#REF!';
    case 'name':
      return ref.name;
  }
}

/** Reads a cell name, with optional `$` signs. Null if it isn't one, or is outside the sheet. */
function parseCellRef(word: string): CellRef | null {
  const m = /^(\$?)([A-Z])(\$?)([1-9][0-9]?)$/.exec(word.toUpperCase());
  if (m === null) return null;
  return {
    kind: 'cell',
    pos: [Number(m[4]) - 1, m[2].charCodeAt(0) - 65],
    abs: [m[3] === '$', m[1] === '$'],
  };
}

/** Puts two corners in order. Each row and column keeps its own `$`; equal ones aren't swapped (5.1). */
function makeRange(a: CellRef, b: CellRef): RangeRef {
  const range: RangeRef = {
    kind: 'range',
    from: [a.pos[0], a.pos[1]],
    to: [b.pos[0], b.pos[1]],
    fromAbs: [a.abs[0], a.abs[1]],
    toAbs: [b.abs[0], b.abs[1]],
  };
  for (const axis of [0, 1] as Axis[]) {
    if (range.from[axis] > range.to[axis]) {
      range.from[axis] = b.pos[axis];
      range.fromAbs[axis] = b.abs[axis];
      range.to[axis] = a.pos[axis];
      range.toAbs[axis] = a.abs[axis];
    }
  }
  return range;
}

function withAxis<T>(pair: Pair<T>, axis: Axis, value: T): Pair<T> {
  return axis === 0 ? [value, pair[1]] : [pair[0], value];
}

// ---------------------------------------------------------------------------
// Formulas. `parts` is the printed form in pieces: punctuation, integers and
// function names as strings, and references as objects. `code` is the same
// formula in postfix order, and points at references by their index in `parts`.
// Commands that rewrite references replace parts and leave `code` alone.

type FunctionName = 'SUM' | 'MIN' | 'MAX' | 'COUNT' | 'IF';
const FUNCTIONS: string[] = ['SUM', 'MIN', 'MAX', 'COUNT', 'IF'];

type BinaryOp = '+' | '-' | '*' | '/' | '=' | '<>' | '<' | '>' | '<=' | '>=';

type Step =
  | { do: 'integer'; value: bigint }
  | { do: 'reference'; part: number } // the value of the reference
  | { do: 'whole'; part: number } // a cell name, range or name as a whole argument of SUM, ...
  | { do: 'negate' }
  | { do: 'binary'; op: BinaryOp }
  | { do: 'call'; fn: FunctionName; count: number };

type Part = string | Reference;
type Formula = { parts: Part[]; code: Step[] };

function isValidName(word: string): boolean {
  const w = word.toUpperCase();
  return /^[A-Z][A-Z0-9_]*$/.test(w) && !/^[A-Z]+[0-9]+$/.test(w) && !FUNCTIONS.includes(w);
}

class FormulaError extends Error {}

type Token = { type: 'digits' | 'word' | 'ref' | 'symbol' | 'end'; text: string };

function tokenize(text: string): Token[] {
  const tokens: Token[] = [];
  const pattern = /([0-9]+)|([A-Z$_][A-Z0-9$_]*)|(#REF!)|(<>|<=|>=|[-+*\/=<>(),:])/iy;
  let at = 0;
  while (at < text.length) {
    if (text[at] === ' ') {
      at++;
      continue;
    }
    pattern.lastIndex = at;
    const m = pattern.exec(text);
    if (m === null) throw new FormulaError();
    at = pattern.lastIndex;
    if (m[1] !== undefined) tokens.push({ type: 'digits', text: m[1] });
    else if (m[2] !== undefined) tokens.push({ type: 'word', text: m[2].toUpperCase() });
    else if (m[3] !== undefined) tokens.push({ type: 'ref', text: '#REF!' });
    else tokens.push({ type: 'symbol', text: m[4] });
  }
  tokens.push({ type: 'end', text: '' });
  return tokens;
}

/** Parses what follows the `=` of a formula (2.1). Throws FormulaError if it isn't valid. */
function parseFormula(text: string): Formula {
  const tokens = tokenize(text);
  const parts: Part[] = [];
  const code: Step[] = [];
  let at = 0;

  function isSymbol(...texts: string[]): boolean {
    return tokens[at].type === 'symbol' && texts.includes(tokens[at].text);
  }

  function takeSymbol(): string {
    const symbol = tokens[at++].text;
    parts.push(symbol);
    return symbol;
  }

  function expect(symbol: string): void {
    if (!isSymbol(symbol)) throw new FormulaError();
    takeSymbol();
  }

  function expression(): void {
    sum();
    if (isSymbol('=', '<>', '<', '>', '<=', '>=')) {
      const op = takeSymbol() as BinaryOp;
      sum();
      code.push({ do: 'binary', op });
    }
  }

  function sum(): void {
    product();
    while (isSymbol('+', '-')) {
      const op = takeSymbol() as BinaryOp;
      product();
      code.push({ do: 'binary', op });
    }
  }

  function product(): void {
    unary();
    while (isSymbol('*', '/')) {
      const op = takeSymbol() as BinaryOp;
      unary();
      code.push({ do: 'binary', op });
    }
  }

  function unary(): void {
    let negations = 0;
    while (isSymbol('-')) {
      takeSymbol();
      negations++;
    }
    primary();
    for (; negations > 0; negations--) code.push({ do: 'negate' });
  }

  function primary(): void {
    const token = tokens[at];
    if (token.type === 'digits') {
      at++;
      const value = BigInt(token.text);
      parts.push(value.toString());
      code.push({ do: 'integer', value });
    } else if (token.type === 'ref') {
      at++;
      reference(DEAD);
    } else if (token.type === 'word') {
      if (FUNCTIONS.includes(token.text)) {
        call();
        return;
      }
      at++;
      const cell = parseCellRef(token.text);
      if (cell !== null) reference(cell);
      else if (isValidName(token.text)) reference({ kind: 'name', name: token.text });
      else throw new FormulaError();
    } else if (isSymbol('(')) {
      takeSymbol();
      expression();
      expect(')');
    } else {
      throw new FormulaError();
    }
  }

  function reference(ref: Reference): void {
    code.push({ do: 'reference', part: parts.length });
    parts.push(ref);
  }

  function call(): void {
    const fn = tokens[at++].text as FunctionName;
    parts.push(fn);
    expect('(');
    let count = 0;
    do {
      if (count > 0) takeSymbol(); // the comma
      argument(fn);
      count++;
    } while (isSymbol(','));
    expect(')');
    if (fn === 'IF' && count !== 3) throw new FormulaError();
    code.push({ do: 'call', fn, count });
  }

  function argument(fn: FunctionName): void {
    if (fn === 'IF') {
      expression();
      return;
    }
    if (tokens[at].type === 'word' && tokens[at + 1].type === 'symbol' && tokens[at + 1].text === ':') {
      const a = parseCellRef(tokens[at].text);
      const b = tokens[at + 2].type === 'word' ? parseCellRef(tokens[at + 2].text) : null;
      if (a === null || b === null) throw new FormulaError();
      at += 3;
      code.push({ do: 'whole', part: parts.length });
      parts.push(makeRange(a, b));
      return;
    }
    const firstToken = at;
    expression();
    if (at === firstToken + 1) {
      // One token: an integer or a reference. A reference is a whole argument.
      const last = code[code.length - 1];
      if (last.do === 'reference') code[code.length - 1] = { do: 'whole', part: last.part };
    }
  }

  expression();
  if (tokens[at].type !== 'end') throw new FormulaError();
  return { parts, code };
}

function printFormula(formula: Formula): string {
  let out = '=';
  for (const part of formula.parts) out += typeof part === 'string' ? part : printReference(part);
  return out;
}

/** Applies `update` to every reference. Returns the same object if nothing changed. */
function rewriteFormula(formula: Formula, update: (ref: Target) => Target): Formula {
  let parts: Part[] | null = null;
  for (let i = 0; i < formula.parts.length; i++) {
    const part = formula.parts[i];
    if (typeof part === 'string' || part.kind === 'name') continue;
    const updated = update(part);
    if (updated !== part) {
      if (parts === null) parts = formula.parts.slice();
      parts[i] = updated;
    }
  }
  return parts === null ? formula : { parts, code: formula.code };
}

// ---------------------------------------------------------------------------
// The state of the sheet. States are never modified, so undoing is going back
// to an earlier one. Rows that a command doesn't change are shared.

type Content = null | bigint | string | Formula; // empty, integer, text, formula
type Row = Content[];
type State = { rows: Row[]; names: Map<string, Target> };

function isFormula(content: Content): content is Formula {
  return typeof content === 'object' && content !== null;
}

function emptyState(): State {
  const rows: Row[] = [];
  for (let r = 0; r < ROWS; r++) rows.push(new Array<Content>(COLS).fill(null));
  return { rows, names: new Map() };
}

/** Replaces the contents of some cells. */
function writeCells(state: State, writes: { row: number; col: number; content: Content }[]): State {
  const rows = state.rows.slice();
  for (const { row, col, content } of writes) {
    if (rows[row] === state.rows[row]) rows[row] = state.rows[row].slice();
    rows[row][col] = content;
  }
  return { rows, names: state.names };
}

/** Updates every reference in every formula, and the targets of names. */
function rewriteState(state: State, update: (ref: Target) => Target): State {
  const rows = state.rows.map((row) => {
    let changed = false;
    const updated = row.map((content) => {
      if (!isFormula(content)) return content;
      const formula = rewriteFormula(content, update);
      if (formula !== content) changed = true;
      return formula;
    });
    return changed ? updated : row;
  });
  let names = state.names;
  for (const [name, target] of state.names) {
    const updated = update(target);
    if (updated === target) continue;
    if (names === state.names) names = new Map(state.names);
    names.set(name, updated);
  }
  return { rows, names };
}

// ---------------------------------------------------------------------------
// Values (3)

type ErrorValue = { error: string };
type Value = bigint | string | ErrorValue;
type ValueOrEmpty = Value | null;

const REF_ERROR: ErrorValue = { error: '#REF!' };
const VALUE_ERROR: ErrorValue = { error: '#VALUE!' };
const DIV_ERROR: ErrorValue = { error: '#DIV/0!' };
const CYCLE_ERROR: ErrorValue = { error: '#CYCLE!' };
const NAME_ERROR: ErrorValue = { error: '#NAME?' };

function isError(value: ValueOrEmpty | Whole): value is ErrorValue {
  return typeof value === 'object' && value !== null && 'error' in value;
}

function printValue(value: Value): string {
  return typeof value === 'object' ? value.error : value.toString();
}

function binary(op: BinaryOp, a: ValueOrEmpty, b: ValueOrEmpty): Value {
  if (isError(a)) return a;
  if (isError(b)) return b;
  if (typeof a === 'string' || typeof b === 'string') return VALUE_ERROR;
  const x = a ?? 0n;
  const y = b ?? 0n;
  switch (op) {
    case '+':
      return x + y;
    case '-':
      return x - y;
    case '*':
      return x * y;
    case '/':
      return y === 0n ? DIV_ERROR : x / y; // bigint division rounds toward zero
    case '=':
      return x === y ? 1n : 0n;
    case '<>':
      return x !== y ? 1n : 0n;
    case '<':
      return x < y ? 1n : 0n;
    case '>':
      return x > y ? 1n : 0n;
    case '<=':
      return x <= y ? 1n : 0n;
    case '>=':
      return x >= y ? 1n : 0n;
  }
}

/** A whole argument of SUM, MIN, MAX or COUNT: the cells of a range, or of a single cell. */
type Whole = { cells: Rect };

type Rect = { r1: number; c1: number; r2: number; c2: number };

function rectOf(ref: CellRef | RangeRef): Rect {
  return ref.kind === 'cell'
    ? { r1: ref.pos[0], c1: ref.pos[1], r2: ref.pos[0], c2: ref.pos[1] }
    : { r1: ref.from[0], c1: ref.from[1], r2: ref.to[0], c2: ref.to[1] };
}

/**
 * Computes values on demand and keeps them until a cell they depend on changes.
 *
 * Kept values obey one rule: if the value of a cell is kept, so are the values
 * of all formula cells it refers to.
 */
class Calculator {
  state: State;
  // By cell index (row * COLS + col). Only for formula cells.
  values: (Value | undefined)[] = new Array(ROWS * COLS).fill(undefined);
  // The cells that have a kept value, each after the ones it refers to, with
  // what it refers to. Cells on the same cycle are next to each other and
  // share one `rects`: everything that any of them refers to.
  kept: { cell: number; rects: Rect[] }[] = [];

  // Working space of compute.
  index = new Int32Array(ROWS * COLS);
  onStack = new Uint8Array(ROWS * COLS);

  constructor(state: State) {
    this.state = state;
  }

  setState(next: State): void {
    const old = this.state;
    this.state = next;
    if (this.kept.length === 0) return;
    if (next.names !== old.names) {
      this.values.fill(undefined);
      this.kept = [];
      return;
    }
    const dirty = new Uint8Array(ROWS * COLS);
    const dirtyCells: Pair<number>[] = [];
    for (let r = 0; r < ROWS; r++) {
      if (next.rows[r] === old.rows[r]) continue;
      for (let c = 0; c < COLS; c++) {
        if (next.rows[r][c] === old.rows[r][c]) continue;
        dirty[r * COLS + c] = 1;
        dirtyCells.push([r, c]);
      }
    }
    if (dirtyCells.length === 0) return;

    const touchesDirty = (rect: Rect): boolean => {
      const area = (rect.r2 - rect.r1 + 1) * (rect.c2 - rect.c1 + 1);
      if (dirtyCells.length < area) {
        return dirtyCells.some(([r, c]) => rect.r1 <= r && r <= rect.r2 && rect.c1 <= c && c <= rect.c2);
      }
      for (let r = rect.r1; r <= rect.r2; r++) {
        for (let c = rect.c1; c <= rect.c2; c++) if (dirty[r * COLS + c] === 1) return true;
      }
      return false;
    };

    const stillKept: { cell: number; rects: Rect[] }[] = [];
    let lastRects: Rect[] | null = null;
    let lastTouches = false;
    for (const entry of this.kept) {
      if (entry.rects !== lastRects) {
        lastRects = entry.rects;
        lastTouches = entry.rects.some(touchesDirty);
      }
      if (lastTouches || dirty[entry.cell] === 1) {
        this.values[entry.cell] = undefined;
        if (dirty[entry.cell] === 0) {
          dirty[entry.cell] = 1;
          dirtyCells.push([Math.floor(entry.cell / COLS), entry.cell % COLS]);
        }
      } else {
        stillKept.push(entry);
      }
    }
    this.kept = stillKept;
  }

  /** The value of a cell, or null if it is empty. */
  get(row: number, col: number): ValueOrEmpty {
    const content = this.state.rows[row][col];
    if (!isFormula(content)) return content;
    const cell = row * COLS + col;
    if (this.values[cell] === undefined) this.compute(cell);
    return this.values[cell] as Value;
  }

  /** Everything a formula refers to (3.4, 7.2), without duplicates. */
  rectsOf(formula: Formula): Rect[] {
    const rects = new Map<number, Rect>();
    for (const part of formula.parts) {
      if (typeof part === 'string') continue;
      const target = part.kind === 'name' ? this.state.names.get(part.name) : part;
      if (target === undefined || target.kind === 'dead') continue;
      const rect = rectOf(target);
      rects.set(((rect.r1 * 100 + rect.c1) * 100 + rect.r2) * 100 + rect.c2, rect);
    }
    return [...rects.values()];
  }

  /**
   * Computes the value of a formula cell and of every formula cell it depends
   * on. Tarjan's algorithm finds groups of cells that can reach each other,
   * and finishes a group only after all the groups it refers to.
   */
  compute(start: number): void {
    type Visit = { cell: number; formula: Formula; rects: Rect[]; next: number[]; at: number; low: number };
    const { index, onStack } = this; // index is -1 for cells not visited yet
    let visited = 0;
    const stack: Visit[] = []; // Tarjan's stack
    const path: Visit[] = []; // the cells being visited, instead of recursion

    const enter = (cell: number): void => {
      const formula = this.contentAt(cell) as Formula;
      const rects = this.rectsOf(formula);
      const next: number[] = [];
      for (const rect of rects) {
        for (let r = rect.r1; r <= rect.r2; r++) {
          const row = this.state.rows[r];
          for (let c = rect.c1; c <= rect.c2; c++) {
            if (isFormula(row[c]) && this.values[r * COLS + c] === undefined) next.push(r * COLS + c);
          }
        }
      }
      const visit: Visit = { cell, formula, rects, next, at: 0, low: visited };
      index[cell] = visited++;
      stack.push(visit);
      onStack[cell] = 1;
      path.push(visit);
    };

    index.fill(-1);
    enter(start);
    while (path.length > 0) {
      const visit = path[path.length - 1];
      if (visit.at < visit.next.length) {
        const cell = visit.next[visit.at++];
        if (index[cell] === -1) enter(cell);
        else if (onStack[cell] === 1) visit.low = Math.min(visit.low, index[cell]);
        continue;
      }
      path.pop();
      if (path.length > 0) {
        const parent = path[path.length - 1];
        parent.low = Math.min(parent.low, visit.low);
      }
      if (visit.low !== index[visit.cell]) continue;

      const group: Visit[] = [];
      let member: Visit;
      do {
        member = stack.pop() as Visit;
        onStack[member.cell] = 0;
        group.push(member);
      } while (member !== visit);

      if (group.length > 1 || visit.next.includes(visit.cell)) {
        const rects = group.length === 1 ? visit.rects : group.flatMap((v) => v.rects);
        for (const v of group) {
          this.values[v.cell] = CYCLE_ERROR;
          this.kept.push({ cell: v.cell, rects });
        }
      } else {
        this.values[visit.cell] = this.evaluate(visit.formula);
        this.kept.push({ cell: visit.cell, rects: visit.rects });
      }
    }
  }

  contentAt(cell: number): Content {
    return this.state.rows[Math.floor(cell / COLS)][cell % COLS];
  }

  /**
   * Evaluates a formula that isn't on a cycle. Both branches of an IF are
   * computed, and the one not chosen is dropped: that can't be observed.
   */
  evaluate(formula: Formula): Value {
    const stack: (ValueOrEmpty | Whole)[] = [];
    for (const step of formula.code) {
      switch (step.do) {
        case 'integer':
          stack.push(step.value);
          break;
        case 'reference':
          stack.push(this.referenceValue(formula.parts[step.part] as Reference));
          break;
        case 'whole':
          stack.push(this.wholeArgument(formula.parts[step.part] as Reference));
          break;
        case 'negate': {
          const value = stack.pop() as ValueOrEmpty;
          if (isError(value)) stack.push(value);
          else if (typeof value === 'string') stack.push(VALUE_ERROR);
          else stack.push(-(value ?? 0n));
          break;
        }
        case 'binary': {
          const b = stack.pop() as ValueOrEmpty;
          const a = stack.pop() as ValueOrEmpty;
          stack.push(binary(step.op, a, b));
          break;
        }
        case 'call': {
          const args = stack.splice(stack.length - step.count, step.count);
          stack.push(step.fn === 'IF' ? this.callIf(args as ValueOrEmpty[]) : this.aggregate(step.fn, args));
          break;
        }
      }
    }
    return (stack[0] as ValueOrEmpty) ?? 0n;
  }

  /** The value of a reference used as an expression. */
  referenceValue(ref: Reference): ValueOrEmpty {
    const target = ref.kind === 'name' ? this.state.names.get(ref.name) : ref;
    if (target === undefined) return NAME_ERROR;
    if (target.kind === 'dead') return REF_ERROR;
    if (target.kind === 'range') return VALUE_ERROR; // only through a name (7.2)
    return this.get(target.pos[0], target.pos[1]);
  }

  wholeArgument(ref: Reference): ErrorValue | Whole {
    const target = ref.kind === 'name' ? this.state.names.get(ref.name) : ref;
    if (target === undefined) return NAME_ERROR;
    if (target.kind === 'dead') return REF_ERROR;
    return { cells: rectOf(target) };
  }

  callIf(args: ValueOrEmpty[]): ValueOrEmpty {
    const test = args[0];
    if (isError(test)) return test;
    if (typeof test === 'string') return VALUE_ERROR;
    return ((test ?? 0n) !== 0n ? args[1] : args[2]) ?? 0n;
  }

  aggregate(fn: FunctionName, args: (ValueOrEmpty | Whole)[]): Value {
    let count = 0n;
    let sum = 0n;
    let min: bigint | null = null;
    let max: bigint | null = null;
    const add = (n: bigint): void => {
      count++;
      if (fn === 'SUM') sum += n;
      if (fn === 'MIN' && (min === null || n < min)) min = n;
      if (fn === 'MAX' && (max === null || n > max)) max = n;
    };
    for (const arg of args) {
      if (typeof arg === 'object' && arg !== null && 'cells' in arg) {
        const { r1, c1, r2, c2 } = arg.cells;
        for (let r = r1; r <= r2; r++) {
          for (let c = c1; c <= c2; c++) {
            const value = this.get(r, c);
            if (isError(value)) return value;
            if (typeof value === 'bigint') add(value);
          }
        }
      } else {
        if (isError(arg)) return arg;
        if (typeof arg === 'string') return VALUE_ERROR;
        add(arg ?? 0n);
      }
    }
    switch (fn) {
      case 'SUM':
        return sum;
      case 'MIN':
        return min ?? 0n;
      case 'MAX':
        return max ?? 0n;
      default:
        return count;
    }
  }
}

// ---------------------------------------------------------------------------
// Inserting and deleting (4). `n` is the first row or column, counted from 0.

function updateForInsert(ref: Target, axis: Axis, n: number, count: number): Target {
  if (ref.kind === 'dead') return ref;
  if (ref.kind === 'cell') {
    if (ref.pos[axis] < n) return ref;
    const moved = ref.pos[axis] + count;
    if (moved >= LIMIT[axis]) return DEAD;
    return { ...ref, pos: withAxis(ref.pos, axis, moved) };
  }
  if (ref.to[axis] < n) return ref;
  const from = ref.from[axis] >= n ? ref.from[axis] + count : ref.from[axis];
  const to = ref.to[axis] + count;
  if (from >= LIMIT[axis]) return DEAD;
  return {
    ...ref,
    from: withAxis(ref.from, axis, from),
    to: withAxis(ref.to, axis, Math.min(to, LIMIT[axis] - 1)),
  };
}

function updateForDelete(ref: Target, axis: Axis, n: number, count: number): Target {
  if (ref.kind === 'dead') return ref;
  if (ref.kind === 'cell') {
    if (ref.pos[axis] < n) return ref;
    if (ref.pos[axis] < n + count) return DEAD;
    return { ...ref, pos: withAxis(ref.pos, axis, ref.pos[axis] - count) };
  }
  if (ref.to[axis] < n) return ref;
  // The first and last rows that weren't deleted, in their new places.
  let from = ref.from[axis];
  if (from >= n + count) from -= count;
  else if (from >= n) from = n;
  let to = ref.to[axis];
  if (to >= n + count) to -= count;
  else to = n - 1;
  if (from > to) return DEAD;
  return { ...ref, from: withAxis(ref.from, axis, from), to: withAxis(ref.to, axis, to) };
}

/** Builds rows from a function that tells the content of each cell. */
function buildRows(contentAt: (row: number, col: number) => Content): Row[] {
  const rows: Row[] = [];
  for (let r = 0; r < ROWS; r++) {
    const row: Row = [];
    for (let c = 0; c < COLS; c++) row.push(contentAt(r, c));
    rows.push(row);
  }
  return rows;
}

/** Null if a cell that isn't empty would be pushed off the sheet. */
function insertLines(state: State, axis: Axis, n: number, count: number): State | null {
  for (let r = 0; r < ROWS; r++) {
    for (let c = 0; c < COLS; c++) {
      const at = axis === 0 ? r : c;
      if (state.rows[r][c] !== null && at >= n && at + count >= LIMIT[axis]) return null;
    }
  }
  const updated = rewriteState(state, (ref) => updateForInsert(ref, axis, n, count));
  const rows = buildRows((r, c) => {
    const at = axis === 0 ? r : c;
    if (at < n) return updated.rows[r][c];
    if (at < n + count) return null;
    return axis === 0 ? updated.rows[r - count][c] : updated.rows[r][c - count];
  });
  return { rows, names: updated.names };
}

function deleteLines(state: State, axis: Axis, n: number, count: number): State {
  const updated = rewriteState(state, (ref) => updateForDelete(ref, axis, n, count));
  const rows = buildRows((r, c) => {
    const at = axis === 0 ? r : c;
    if (at < n) return updated.rows[r][c];
    if (at + count >= LIMIT[axis]) return null;
    return axis === 0 ? updated.rows[r + count][c] : updated.rows[r][c + count];
  });
  return { rows, names: updated.names };
}

// ---------------------------------------------------------------------------
// Copying and moving (5)

function onSheet(pos: Pair<number>): boolean {
  return pos[0] >= 0 && pos[0] < ROWS && pos[1] >= 0 && pos[1] < COLS;
}

function updateForCopy(ref: Target, distance: Pair<number>): Target {
  if (ref.kind === 'dead') return ref;
  const shift = (pos: Pair<number>, abs: Pair<boolean>): CellRef => ({
    kind: 'cell',
    pos: [abs[0] ? pos[0] : pos[0] + distance[0], abs[1] ? pos[1] : pos[1] + distance[1]],
    abs,
  });
  if (ref.kind === 'cell') {
    const cell = shift(ref.pos, ref.abs);
    return onSheet(cell.pos) ? cell : DEAD;
  }
  const from = shift(ref.from, ref.fromAbs);
  const to = shift(ref.to, ref.toAbs);
  return onSheet(from.pos) && onSheet(to.pos) ? makeRange(from, to) : DEAD;
}

function inside(pos: Pair<number>, rect: Rect): boolean {
  return rect.r1 <= pos[0] && pos[0] <= rect.r2 && rect.c1 <= pos[1] && pos[1] <= rect.c2;
}

function targetArea(source: Rect, target: Pair<number>): Rect {
  return {
    r1: target[0],
    c1: target[1],
    r2: target[0] + source.r2 - source.r1,
    c2: target[1] + source.c2 - source.c1,
  };
}

/** Null if the target area isn't completely on the sheet. */
function copyCells(state: State, source: Rect, target: Pair<number>): State | null {
  const area = targetArea(source, target);
  if (!onSheet([area.r2, area.c2])) return null;
  const distance: Pair<number> = [area.r1 - source.r1, area.c1 - source.c1];
  const writes = [];
  for (let r = source.r1; r <= source.r2; r++) {
    for (let c = source.c1; c <= source.c2; c++) {
      const content = state.rows[r][c];
      writes.push({
        row: r + distance[0],
        col: c + distance[1],
        content: isFormula(content) ? rewriteFormula(content, (ref) => updateForCopy(ref, distance)) : content,
      });
    }
  }
  return writeCells(state, writes);
}

/** Null if the target area isn't completely on the sheet. */
function moveCells(state: State, source: Rect, target: Pair<number>): State | null {
  const area = targetArea(source, target);
  if (!onSheet([area.r2, area.c2])) return null;
  const distance: Pair<number> = [area.r1 - source.r1, area.c1 - source.c1];
  if (distance[0] === 0 && distance[1] === 0) return state;

  const shift = (pos: Pair<number>): Pair<number> => [pos[0] + distance[0], pos[1] + distance[1]];
  const updated = rewriteState(state, (ref) => {
    if (ref.kind === 'dead') return ref;
    if (ref.kind === 'cell') {
      if (inside(ref.pos, source)) return { ...ref, pos: shift(ref.pos) };
      if (inside(ref.pos, area)) return DEAD;
      return ref;
    }
    if (inside(ref.from, source) && inside(ref.to, source)) {
      return { ...ref, from: shift(ref.from), to: shift(ref.to) };
    }
    return ref;
  });

  const writes = [];
  for (let r = source.r1; r <= source.r2; r++) {
    for (let c = source.c1; c <= source.c2; c++) writes.push({ row: r, col: c, content: null as Content });
  }
  for (let r = source.r1; r <= source.r2; r++) {
    for (let c = source.c1; c <= source.c2; c++) {
      writes.push({ row: r + distance[0], col: c + distance[1], content: updated.rows[r][c] });
    }
  }
  return writeCells(updated, writes);
}

// ---------------------------------------------------------------------------
// Arguments of commands. Each function returns null if the word is malformed.

function parseCell(word: string): CellRef | null {
  return word.includes('$') ? null : parseCellRef(word);
}

function parseCellOrRange(word: string): CellRef | RangeRef | null {
  const corners = word.split(':');
  if (corners.length === 1) return parseCell(word);
  if (corners.length !== 2) return null;
  const a = parseCell(corners[0]);
  const b = parseCell(corners[1]);
  return a === null || b === null ? null : makeRange(a, b);
}

/** A number from 1 up, without leading zeros. */
function parseCount(word: string): number | null {
  return /^[1-9][0-9]*$/.test(word) ? Number(word) : null;
}

// ---------------------------------------------------------------------------
// Commands

const OK = 'OK';
const ERR_COMMAND = 'ERR command';
const ERR_FORMULA = 'ERR formula';
const ERR_FULL = 'ERR full';
const ERR_TRANSACTION = 'ERR transaction';
const ERR_NAME = 'ERR name';

class Sheet {
  // The states between changes. history[current] is the sheet, except in a
  // transaction, where it is the sheet at BEGIN. Later ones can be redone.
  history: State[] = [emptyState()];
  current = 0;
  inTransaction = false;
  transactionChanged = false;
  calculator = new Calculator(this.history[0]);

  get state(): State {
    return this.calculator.state;
  }

  /** Runs one line and returns the lines it prints, or null if it is ignored. */
  runLine(line: string): string[] | null {
    const words = line.split(' ').filter((word) => word !== '');
    if (words.length === 0 || words[0].startsWith('#')) return null;
    const command = words[0].toUpperCase();
    const args = words.slice(1);
    switch (command) {
      case 'SET':
        return [this.set(line, args)];
      case 'CLEAR':
        return [this.clear(args)];
      case 'GET':
        return [this.getValue(args)];
      case 'FORMULA':
        return [this.getFormula(args)];
      case 'SHOW':
        return args.length === 0 ? this.show() : [ERR_COMMAND];
      case 'INSERT':
      case 'DELETE':
        return [this.insertOrDelete(command, args)];
      case 'COPY':
      case 'MOVE':
        return [this.copyOrMove(command, args)];
      case 'UNDO':
      case 'REDO':
        return [this.undoOrRedo(command, args)];
      case 'BEGIN':
      case 'COMMIT':
      case 'ROLLBACK':
        return [args.length === 0 ? this.transaction(command) : ERR_COMMAND];
      case 'NAME':
        return [this.defineName(args)];
      case 'UNNAME':
        return [this.removeName(args)];
      case 'NAMES':
        return args.length === 0 ? this.listNames() : [ERR_COMMAND];
      default:
        return [ERR_COMMAND];
    }
  }

  /** Records a change (6.1). */
  change(next: State): string {
    this.calculator.setState(next);
    if (this.inTransaction) this.transactionChanged = true;
    else this.record(next);
    return OK;
  }

  record(state: State): void {
    this.history.length = this.current + 1;
    this.history.push(state);
    this.current++;
  }

  set(line: string, args: string[]): string {
    if (args.length < 2) return ERR_COMMAND;
    const cell = parseCell(args[0]);
    if (cell === null) return ERR_COMMAND;
    // The rest of the line, with its inner spaces. Spaces are the only white space there is.
    const text = (/^ *[^ ]+ +[^ ]+ +(.*)$/.exec(line) as RegExpExecArray)[1].trimEnd();
    let content: Content;
    if (text.startsWith('=')) {
      try {
        content = parseFormula(text.slice(1));
      } catch (error) {
        if (error instanceof FormulaError) return ERR_FORMULA;
        throw error;
      }
    } else if (/^-?[0-9]+$/.test(text)) {
      content = BigInt(text);
    } else {
      content = text;
    }
    return this.change(writeCells(this.state, [{ row: cell.pos[0], col: cell.pos[1], content }]));
  }

  clear(args: string[]): string {
    const what = args.length === 1 ? parseCellOrRange(args[0]) : null;
    if (what === null) return ERR_COMMAND;
    const { r1, c1, r2, c2 } = rectOf(what);
    const writes = [];
    for (let r = r1; r <= r2; r++) {
      for (let c = c1; c <= c2; c++) writes.push({ row: r, col: c, content: null });
    }
    return this.change(writeCells(this.state, writes));
  }

  getValue(args: string[]): string {
    const cell = args.length === 1 ? parseCell(args[0]) : null;
    if (cell === null) return ERR_COMMAND;
    const value = this.calculator.get(cell.pos[0], cell.pos[1]);
    return value === null ? '(empty)' : printValue(value);
  }

  getFormula(args: string[]): string {
    const cell = args.length === 1 ? parseCell(args[0]) : null;
    if (cell === null) return ERR_COMMAND;
    const content = this.state.rows[cell.pos[0]][cell.pos[1]];
    if (content === null) return '(empty)';
    return isFormula(content) ? printFormula(content) : content.toString();
  }

  show(): string[] {
    const lines: string[] = [];
    for (let r = 0; r < ROWS; r++) {
      for (let c = 0; c < COLS; c++) {
        const value = this.calculator.get(r, c);
        if (value !== null) lines.push(cellName(r, c) + ' = ' + printValue(value));
      }
    }
    return lines.length === 0 ? ['(no cells)'] : lines;
  }

  insertOrDelete(command: 'INSERT' | 'DELETE', args: string[]): string {
    if (args.length < 2 || args.length > 3) return ERR_COMMAND;
    const kind = args[0].toUpperCase();
    let axis: Axis;
    let n: number | null;
    if (kind === 'ROW') {
      axis = 0;
      n = parseCount(args[1]);
    } else if (kind === 'COL') {
      axis = 1;
      n = /^[A-Za-z]$/.test(args[1]) ? args[1].toUpperCase().charCodeAt(0) - 64 : null;
    } else {
      return ERR_COMMAND;
    }
    const count = args.length === 3 ? parseCount(args[2]) : 1;
    if (n === null || count === null || n + count - 1 > LIMIT[axis]) return ERR_COMMAND;
    if (command === 'DELETE') return this.change(deleteLines(this.state, axis, n - 1, count));
    const next = insertLines(this.state, axis, n - 1, count);
    return next === null ? ERR_FULL : this.change(next);
  }

  copyOrMove(command: 'COPY' | 'MOVE', args: string[]): string {
    if (args.length !== 2) return ERR_COMMAND;
    const source = parseCellOrRange(args[0]);
    const target = parseCell(args[1]);
    if (source === null || target === null) return ERR_COMMAND;
    const act = command === 'COPY' ? copyCells : moveCells;
    const next = act(this.state, rectOf(source), target.pos);
    return next === null ? ERR_FULL : this.change(next);
  }

  undoOrRedo(command: 'UNDO' | 'REDO', args: string[]): string {
    if (args.length > 1) return ERR_COMMAND;
    const count = args.length === 1 ? parseCount(args[0]) : 1;
    if (count === null) return ERR_COMMAND;
    if (this.inTransaction) return ERR_TRANSACTION;
    if (command === 'UNDO') {
      if (count > this.current) return 'ERR undo';
      this.current -= count;
    } else {
      if (count > this.history.length - 1 - this.current) return 'ERR redo';
      this.current += count;
    }
    this.calculator.setState(this.history[this.current]);
    return OK;
  }

  transaction(command: 'BEGIN' | 'COMMIT' | 'ROLLBACK'): string {
    if (this.inTransaction === (command === 'BEGIN')) return ERR_TRANSACTION;
    if (command === 'BEGIN') {
      this.inTransaction = true;
      this.transactionChanged = false;
      return OK;
    }
    this.inTransaction = false;
    if (command === 'ROLLBACK') this.calculator.setState(this.history[this.current]);
    else if (this.transactionChanged) this.record(this.state);
    return OK;
  }

  defineName(args: string[]): string {
    const target = args.length === 2 ? parseCellOrRange(args[1]) : null;
    if (target === null) return ERR_COMMAND;
    if (!isValidName(args[0])) return ERR_NAME;
    const names = new Map(this.state.names);
    names.set(args[0].toUpperCase(), target);
    return this.change({ rows: this.state.rows, names });
  }

  removeName(args: string[]): string {
    if (args.length !== 1) return ERR_COMMAND;
    const name = args[0].toUpperCase();
    if (!this.state.names.has(name)) return ERR_NAME;
    const names = new Map(this.state.names);
    names.delete(name);
    return this.change({ rows: this.state.rows, names });
  }

  listNames(): string[] {
    const names = this.state.names;
    if (names.size === 0) return ['(no names)'];
    return [...names.keys()].sort().map((name) => name + ' = ' + printReference(names.get(name) as Target));
  }
}

export function run(script: string): string {
  const sheet = new Sheet();
  const out: string[] = [];
  for (const line of script.split('\n')) {
    const printed = sheet.runLine(line);
    if (printed !== null) for (const text of printed) out.push(text + '\n');
  }
  return out.join('');
}
