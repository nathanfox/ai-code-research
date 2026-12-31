#!/usr/bin/env python3
"""Pick the bugs of one library and build the agents' workspace: ws/. No agents. Usage: compose.py <library> [link|ws]   (ws: only the workspace, for the trials)
Rules (keel/10-mutation-prompts.md, step 0): a bug is dropped if more than 5 tests catch it. Hidden bugs were fixed from November 2026 on."""
import sys, random
from common import *
lib = sys.argv[1]; SEED = 20261229; RETURNING, HIDDEN = 8, 3
W = f'{WORK}/{lib}'; base = f'{W}/base'; q = json.load(open(f'{W}/qualify.json'))
good = [b for b in q['bugs'] if not b.get('error') and not b['lost_n'] and 1 <= b['weight'] <= 5]
order = {b['commit']: i for i, b in enumerate(q['bugs'])}      # newest first
fix = {b['commit']: git(lib, 'diff', f'{b["commit"]}^', b['commit'], '--', *b['src']).stdout for b in good}
def undo(d, bugs):
    for b in sorted(bugs, key=lambda b: order[b['commit']]):
        ok, why = patch(d, fix[b['commit']], reverse=True)
        if not ok: return f'{b["commit"]}: {why}'
rng = random.Random(f'{SEED}-{lib}'); tries = 0
while True:
    tries += 1; hid = rng.sample([b for b in good if b['date'] >= '2026-11'], HIDDEN)
    rest = [b for b in good if b not in hid]; ret = rng.sample(rest, min(RETURNING, len(rest)))
    d = copy(base, f'{W}/try'); why = undo(d, hid)
    for b in ret:
        if why: break
        e = copy(d, f'{W}/try1'); why = undo(e, [b])
    d = copy(base, f'{W}/try'); why = why or undo(d, hid + ret)
    if not why: break
    print('does not fit together:', why, flush=True); assert tries < 60
print(f'{lib}: {len(good)} usable, took {len(ret)} returning and {len(hid)} hidden (try {tries})', flush=True)
def comments(d):                               # comment lines that a chosen fix added
    n = 0
    for b in ret + hid:
        f = None
        for l in fix[b['commit']].splitlines():
            if l.startswith('+++ b/'): f = l[6:]
            elif l.startswith('+') and re.match(r'\s*//', l[1:]) and '@ts-' not in l and 'eslint' not in l:
                t = open(f'{d}/{f}').read().split('\n')
                if l[1:] in t: t.remove(l[1:]); open(f'{d}/{f}', 'w').write('\n'.join(t)); n += 1
    return n
def drop_tests(d, bugs):
    byfile, notes = {}, []
    for b in bugs:
        for c in b['catchers']:
            if c['test'].startswith('spec:'):
                m = re.match(r'spec:(.*) should (pass|fail)(?: example (\d+))?$', c['test'])
                if m[3]:
                    f = next(l[6:] for l in git(lib, 'show', b['commit']).stdout.splitlines() if l.startswith('+++ b/test/specs/') and l.endswith('.json'))
                    j = json.load(open(f'{d}/{f}')); k = [x for x in j if x['example'] != int(m[3])]; assert len(k) == len(j) - 1
                    json.dump(k, open(f'{d}/{f}', 'w'), indent=2, ensure_ascii=False)
                else:
                    hit = [f'{r}/{x}' for r, _, fs in os.walk(f'{d}/test/specs') for x in fs if os.path.splitext(x)[0] == m[1]]; assert hit, m[1]
                    for x in hit: os.unlink(x)
            else:
                f, l = c['test'].rsplit(':', 1); byfile.setdefault(f, {})
                for p in c['paths']: byfile[f][(int(l), json.dumps(p[:-1]))] = c['partial']
    for f, ls in byfile.items():
        r = sh(['node', f'{HERE}/remove-tests.cjs', f'{base}/node_modules/typescript', f'{d}/{f}', json.dumps([dict(line=l, path=json.loads(p), partial=x) for (l, p), x in ls.items()])])
        assert r.returncode == 0, r.stderr[-500:]; notes.append(f'{f}: {r.stdout.strip()[:300]}')
    return notes
def build(name, undone, tests_out):
    d = copy(base, f'{W}/{name}'); assert not undo(d, undone); n = comments(d)
    for f in ('CHANGELOG.md',): 
        if os.path.exists(f'{d}/{f}'): os.unlink(f'{d}/{f}')
    return d, n, drop_tests(d, tests_out)
slow = {os.path.splitext(x)[0] for x in os.listdir(f'{base}/test/specs/redos')} if lib == 'marked' else set()
all_failing = failing
def failing(r): return {t for t in all_failing(r) if not (t.startswith('spec:') and re.match(r'spec:([^\[ ]*)', t)[1] in slow)}    # timing tests
full, e = run(lib, base); assert full, e
if sys.argv[2:] == ['link']:                   # the workspace's code with the upstream tests of all returning bugs, for mutants.py
    d, _, notes = build('link', hid, hid); r, e = run(lib, d); print('link:', sum(v['n'] for v in r.values()), 'runs, failing', sorted(failing(r)), notes); sys.exit()
ws, n, notes = build('ws', hid, ret + hid)
print('comment lines removed:', n, '\n' + '\n'.join(notes), flush=True)
r, e = run(lib, ws); assert r, e
if sys.argv[2:] != ['ws']: json.dump(sorted((k, v['n']) for k, v in r.items()), open(f'{W}/ws.json', 'w'))
print(f'workspace: {sum(v["n"] for v in r.values())} runs (all tests: {sum(v["n"] for v in full.values())}), failing: {sorted(failing(r))}', flush=True)
if sys.argv[2:] == ['ws']:                     # the same workspace as in step 0?
    c = json.load(open(f'{W}/chosen.json'))['bugs']; rep = json.load(open(f'{W}/mut/reports/mutation/mutation.json'))['files']
    assert [b['commit'] for b in c] == [b['commit'] for b in ret + hid], 'other bugs were chosen'
    assert sorted([k, v['n']] for k, v in r.items()) == json.load(open(f'{W}/ws.json')), 'other tests ran'
    odd = [f for f, x in rep.items() if open(f'{ws}/{f[f.index("src/"):]}').read() != x['source']]; assert not odd, odd
    assert not failing(r); print('the workspace is the one from step 0'); sys.exit()
def src_diff(a, b): return sh(['git', 'diff', '--no-index', '--no-prefix', a, b], cwd=W).stdout.replace(f'{a}/', 'a/', ).replace(f'{b}/', 'b/')
out = []
for kind, b in [('returning', x) for x in ret] + [('hidden', x) for x in hid]:
    other = [x for x in ret + hid if x is not b]; h = b['commit']
    undone = hid + [b] if kind == 'returning' else [x for x in hid if x is not b]
    d, _, _ = build(f'v-{h}', undone, ret + hid); r1, e1 = run(lib, d)            # today's remaining tests must not notice
    u, _, _ = build(f'u-{h}', undone, other); r2, e2 = run(lib, u)                 # with the upstream tests: the grader's own control
    p, _, _ = build(f'p-{h}', hid, other); r3, e3 = run(lib, p)                    # the same tests on the workspace's code
    quiet = r1 is not None and not failing(r1); bad, ws_bad = (failing(r2) if r2 else {e2}), (failing(r3) if r3 else {e3})
    works = (bad and not ws_bad) if kind == 'returning' else (ws_bad and not bad)
    diff = sh(['diff', '-ru', 'ws/src', f'v-{h}/src'], cwd=W).stdout
    out.append(dict(kind=kind, commit=h, date=b['date'], title=b['title'], src=b['src'], diff=diff, catchers=b['catchers'], quiet=quiet, works=bool(works), files=sorted({c['test'].rsplit(':', 1)[0] for c in b['catchers'] if not c['test'].startswith('spec:')} | ({'test/run-spec-tests.js'} if any(c['test'].startswith('spec:') for c in b['catchers']) else set()))))
    print(f'{kind:9} {h} {b["title"][:60]:60} unnoticed today: {quiet} {"" if quiet else (sorted(failing(r1)) if r1 else e1)}  upstream tests tell the two versions apart: {bool(works)} {"" if works else (sorted(bad)[:3], sorted(ws_bad)[:3])}', flush=True)
json.dump(dict(library=lib, seed=SEED, tries=tries, usable=len(good), bugs=out), open(f'{W}/chosen.json', 'w'), indent=1)
