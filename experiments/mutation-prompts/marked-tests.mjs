// marked's library tests for Stryker's command runner: first the unit tests in one process, then the spec examples. It stops at the first failure.
// Without the timing tests (test/specs/redos), which fail on a busy machine, and without the CLI. mutants.py runs the survivors again with all tests.
// (With --test-isolation=none for everything, node silently skips the spec examples. Hence the count check.)
import { spawn } from 'node:child_process'; import { readdirSync, readFileSync, writeFileSync, existsSync } from 'node:fs';
const f = 'test/run-spec-quick.js';
if (!existsSync(f)) writeFileSync(f, readFileSync('test/run-spec-tests.js', 'utf8').replace(/runTests\(\{\s*tests: redosTests[\s\S]*?\}\);/, ''));
const unit = readdirSync('test/unit').filter(x => x.endsWith('.test.js') && !/^(demo|bin)/.test(x)).map(x => 'test/unit/' + x);
const go = args => new Promise(done => { const p = spawn(process.execPath, args); let ok = 0, tail = '';
  p.stdout.on('data', d => { tail += d; const ls = tail.split('\n'); tail = ls.pop(); for (const l of ls) { if (/^\s*not ok /.test(l)) { p.kill('SIGKILL'); process.exit(1); } if (/^\s*ok /.test(l)) ok++; } });
  p.stderr.resume(); p.on('exit', c => c ? process.exit(1) : done(ok)); });
const n = [await go(['--test', '--test-isolation=none', '--test-reporter=tap', ...unit]), await go(['--test', '--test-reporter=tap', f])];
if (process.env.COUNT) console.log(n.join(' '));
if (n[0] < 380 || n[1] < 2000) { console.error('too few tests ran', n); process.exit(1); }
