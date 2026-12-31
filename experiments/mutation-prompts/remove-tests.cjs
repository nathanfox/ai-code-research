// node remove-tests.cjs <typescript dir> <file> <json [{line, path:[titles], partial}]>: deletes test cases from a test file.
// If a test inside a helper function fails only for some callers (immer's patch tests), the call with that title is removed instead.
// A file without any test left is deleted.
const fs = require('fs'), ts = require(process.argv[2]), file = process.argv[3], want = JSON.parse(process.argv[4]);
const text = fs.readFileSync(file, 'utf8'), sf = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true);
const root = n => { while (ts.isCallExpression(n) || ts.isPropertyAccessExpression(n) || ts.isTaggedTemplateExpression(n)) n = n.expression ?? n.tag; return n.text; };
const calls = []; (function v(n) { if (ts.isCallExpression(n) && ['it', 'test', 'describe'].includes(root(n)) && !ts.isCallExpression(n.parent)) calls.push(n); ts.forEachChild(n, v); })(sf);
const line = n => sf.getLineAndCharacterOfPosition(n.getStart()).line + 1, end = n => sf.getLineAndCharacterOfPosition(n.getEnd()).line + 1;
const same = (n, t) => { const a = n.arguments[0]; if (!a) return false; if (ts.isStringLiteralLike(a)) return a.text === t;
  if (!ts.isTemplateExpression(a)) return false; const esc = x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return new RegExp('^' + esc(a.head.text) + a.templateSpans.map(p => '.*' + esc(p.literal.text)).join('') + '$').test(t); };
const title = n => n.arguments[0] && ts.isStringLiteralLike(n.arguments[0]) ? n.arguments[0].text : null;
const all = []; (function v(n) { if (ts.isCallExpression(n) && (ts.isExpressionStatement(n.parent) || ts.isVariableDeclaration(n.parent))) all.push(n); ts.forEachChild(n, v); })(sf);
const cut = new Set(), notes = [];
for (const w of want) {
  let c = calls.filter(n => root(n) !== 'describe' && line(n) <= w.line && end(n) >= w.line).pop();
  let p = c?.parent, helper = false;
  while (p) { if (ts.isCallExpression(p) && root(p) === 'describe') break; if (ts.isFunctionDeclaration(p)) { helper = true; break; } p = p.parent; }
  if (!c || (helper && w.partial)) { c = undefined;
    for (const t of [...w.path].reverse()) { const d = all.filter(n => same(n, t)); if (d.length === 1) { c = d[0]; break; } if (d.length) break; }
    notes.push(`${w.line} through its caller -> ${c ? line(c) : 'NOT FOUND ' + JSON.stringify(w.path)}`); }
  if (c) { let s = c; while (s.parent && !ts.isExpressionStatement(s) && !ts.isVariableStatement(s)) s = s.parent; cut.add(s); }
}
const inCut = n => [...cut].some(s => n.pos >= s.pos && n.end <= s.end), inside = (n, o) => n !== o && n.pos >= o.pos && n.end <= o.end;
for (const g of calls.filter(n => root(n) === 'describe')) {                // a group that lost all its tests goes too: its title is a clue
  const t = calls.filter(n => root(n) !== 'describe' && inside(n, g)); const had = [...cut].some(s => inside(s, g));
  if (had && !t.some(n => !inCut(n)) && !all.some(n => inside(n, g) && !inCut(n) && /Tests?$/.test(root(n) || ''))) {
    let s = g; while (s.parent && !ts.isExpressionStatement(s)) s = s.parent; cut.add(s); notes.push('emptied group at ' + line(g)); } }
for (const s of [...cut]) if ([...cut].some(o => inside(s, o))) cut.delete(s);
let out = text; for (const s of [...cut].sort((a, b) => b.pos - a.pos)) { const [a, b] = [s.getFullStart(), s.getEnd()]; if (b <= out.length) out = out.slice(0, a) + out.slice(b); }
const kept = calls.filter(n => root(n) !== 'describe' && ![...cut].some(s => n.pos >= s.pos && n.end <= s.end)).length;
if (kept) fs.writeFileSync(file, out); else fs.unlinkSync(file); console.log(JSON.stringify({ cut: cut.size, kept, notes }));
