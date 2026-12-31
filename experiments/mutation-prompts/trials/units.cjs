// node units.cjs <typescript dir> <mutation report>: every named function, method and top-level statement of the source, as JSON.
const fs = require('fs'), ts = require(process.argv[2]), out = [];
const fn = n => n && (ts.isFunctionExpression(n) || ts.isArrowFunction(n));
for (const [f, x] of Object.entries(JSON.parse(fs.readFileSync(process.argv[3], 'utf8')).files)) {
  const file = f.slice(f.indexOf('src/')), sf = ts.createSourceFile(file, x.source, ts.ScriptTarget.Latest, true);
  const L = p => sf.getLineAndCharacterOfPosition(p).line + 1;
  const add = (n, name) => out.push({ file, name: name.replace(/\s+/g, ' ').slice(0, 60), start: L(n.getStart()), end: L(n.getEnd()) });
  const visit = (n, cls) => {
    if (ts.isClassDeclaration(n) || ts.isClassExpression(n)) return n.members.forEach(m => { if (m.body || m.initializer) add(m, `${n.name?.text ?? 'class'}.${m.name ? m.name.getText() : 'constructor'}`); ts.forEachChild(m, visit); });
    if (ts.isFunctionDeclaration(n) && n.body) add(n, n.name?.text ?? 'default export');
    else if (ts.isMethodDeclaration(n) && n.body) add(n, n.name.getText());
    else if ((ts.isVariableDeclaration(n) || ts.isPropertyAssignment(n)) && fn(n.initializer)) add(n, n.name.getText());
    else if (ts.isBinaryExpression(n) && fn(n.right)) add(n, n.left.getText());
    ts.forEachChild(n, visit);
  };
  sf.statements.forEach(s => {
    if (ts.isVariableStatement(s)) s.declarationList.declarations.forEach(d => d.initializer && !fn(d.initializer) && add(d, d.name.getText()));
    else if (ts.isExpressionStatement(s) && !(ts.isBinaryExpression(s.expression) && fn(s.expression.right))) add(s, s.getText().split('\n')[0]);
    visit(s);
  });
}
console.log(JSON.stringify(out));
