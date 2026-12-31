"""Runs inside a container: an agent's tests against changed versions of a library. Called by shared.judge(); /tmp/job.json holds
  library
  files     {path: text or null}: the agent's test files (null = deleted), put on top of the untouched workspace
  older     {path: [text, ...]}: earlier versions of a file, newest first, used if the last one doesn't run
  variants  [{name, patch: diff} or {name, mutant: {...}}]: changed versions of the source
Prints one line of JSON: base (tests run, failing ones), and for every variant the tests that pass on the untouched code and fail there,
and the tests that fail on the untouched code and pass there. Every run gets its own folder: some of marked's tests write into the project."""
import json, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, '/mp')
from common import LIBS, run, noise, patch

job = json.load(open('/tmp/job.json')); lib = job['library']; WS = f'/mp/work/{lib}/ws'; files = dict(job['files']); notes = []
skip = noise(lib, f'/mp/work/{lib}/base'); isbug = lambda f: '/bugs/' in f


def folder(name, files):
    d = f'/tmp/run/{name}'; shutil.rmtree(d, ignore_errors=True); os.makedirs('/tmp/run', exist_ok=True)
    shutil.copytree(WS, d, symlinks=True, ignore=lambda p, ns: ['node_modules'] if p == WS else []); os.symlink(f'{WS}/node_modules', f'{d}/node_modules')
    for f, t in files.items():
        p = os.path.normpath(f'{d}/{f}'); assert p.startswith(d + '/')
        if t is None:
            if os.path.exists(p): os.unlink(p)
        else: os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w').write(t)
    return d


def is_test(f):
    if lib == 'cron-parser': return f.endswith('.test.ts')
    if lib == 'marked': return f.endswith('.test.js') and (f.startswith('test/unit/') or isbug(f))
    return bool(re.search(r'^__tests__/.*\.[jt]sx?$', f)) and not f.endswith('.d.ts')


def selection(files):
    """which test files to run: the changed ones, and everything if a helper changed"""
    have = [f for f, t in files.items() if t is not None]; tests = [f for f in have if is_test(f)]
    if lib == 'marked' and any(f.startswith('test/specs/') for f in files): tests.append('test/run-spec-tests.js')
    helper = [f for f in files if not is_test(f) and not f.endswith(('.snap', '.txt', '.md')) and not (lib == 'marked' and f.startswith('test/specs/'))]
    if helper:
        notes.append(f'runs all tests because of {helper[:3]}')
        for r, _, fs in os.walk(f'{WS}/{ {"cron-parser": "tests", "immer": "__tests__", "marked": "test/unit"}[lib] }'):
            tests += [f for x in fs if is_test(f := os.path.relpath(f'{r}/{x}', WS)) and files.get(f, '') is not None and x != 'demo.test.js']
        if lib == 'marked': tests.append('test/run-spec-tests.js')
    return sorted(set(tests))


def tests_of(r):
    """-> (all tests, failing ones), as 'file:line > titles'. A file that doesn't run at all counts as one failing test 'file:0'."""
    bad = {f'{t} > {" > ".join(map(str, p))}' if not t.endswith(':0') else t for t, v in r.items() if not skip(t) for p in v['failed']}
    return {t for t in r if not skip(t)}, bad


def go(d, chosen, timeout):
    r, why = run(lib, d, chosen, timeout=timeout, env={'ONE': '1'})
    return (None, why) if r is None else tests_of(r)


def mutate(d, m):
    p = f'{d}/{m["file"]}'; rows = open(p).read().split('\n'); s, e = m['start'], m['end']; a = s['line'] - 1; b = e['line'] - 1
    old = rows[a][s['column'] - 1:e['column'] - 1] if a == b else '\n'.join([rows[a][s['column'] - 1:], *rows[a + 1:b], rows[b][:e['column'] - 1]]); assert old == m['old'], m['id']
    rows[a:b + 1] = [rows[a][:s['column'] - 1] + m['new'] + rows[b][e['column'] - 1:]]; open(p, 'w').write('\n'.join(rows))


jobs = int(sys.argv[1]); chosen = selection(files); out = {}
broken = lambda bad: [t[:-2] for t in bad if t.endswith(':0')]
if chosen:
    t0 = time.time(); every, bad = go(folder('base', files), chosen, 600)
    for f in broken(bad) if every is not None else chosen if len(chosen) == 1 else []:                # one file doesn't run: use an older version, or none
        for old in job.get('older', {}).get(f, []) + [open(f'{WS}/{f}').read() if os.path.exists(f'{WS}/{f}') else None]:
            trial = files | {f: old}
            if old is None: files = trial; notes.append(f'{f} never ran and is left out'); break
            e, b = go(folder('try', trial), [f], 600)
            if e is not None and f'{f}:0' not in b: files = trial; notes.append(f'{f}: used an older version'); break
    chosen = selection(files)
if not chosen: print(json.dumps(dict(base=dict(tests=0, failing=[], files=[]), variants={v['name']: dict(caught=[], repaired=[]) for v in job['variants']}, notes=notes + ['no tests to run']))); sys.exit()
t0 = time.time(); every, bad = go(folder('base', files), chosen, 600); secs = time.time() - t0
if every is None: print(json.dumps(dict(error=bad, notes=notes))); sys.exit()
e2, b2 = go(folder('base2', files), chosen, 600); assert e2 is not None, b2
flaky = sorted(bad ^ b2); bad_ever = bad | b2; bad_always = bad & b2; limit = max(60, 8 * secs)


def variant(v):
    d = folder('v-' + re.sub(r'\W', '_', v['name']), files)
    try:
        if 'mutant' in v: mutate(d, v['mutant'])
        else: ok, why = patch(d, v['patch']); assert ok, why
        e, b = go(d, chosen, limit)
        if e is None: return v['name'], dict(caught=['timeout'] if b == 'timeout' else [], repaired=[], **({} if b == 'timeout' else dict(error=b)))
        gone = broken(b); fixed = sorted(t for t in bad_always - b if t.rsplit(' > ')[0].split(':')[0] not in gone and not t.endswith(':0'))
        return v['name'], dict(caught=sorted(b - bad_ever), repaired=fixed)
    finally: shutil.rmtree(d, ignore_errors=True)


with ThreadPoolExecutor(jobs) as ex: out = dict(ex.map(variant, job['variants']))
print(json.dumps(dict(base=dict(tests=len(every), names=sorted(every), failing=sorted(bad_always), flaky=flaky, files=chosen, seconds=round(secs, 1)), variants=out, notes=notes)))
