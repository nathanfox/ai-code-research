// node:test reporter: one JSON line per finished test
export default async function* (src) { for await (const e of src) if (e.type === 'test:pass' || e.type === 'test:fail') { const d = e.data;
  if (d.details?.type === 'suite') continue;
  yield JSON.stringify({ ok: e.type === 'test:pass', skip: !!(d.skip || d.todo), name: d.name, file: d.file, line: d.line, nesting: d.nesting }) + '\n'; } }
