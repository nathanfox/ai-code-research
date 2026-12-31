#!/usr/bin/env python3
"""Undo each candidate fix in today's code and list the tests that notice. No agents. Usage: qualify.py <library> [jobs]"""
import sys, json, re, os
from concurrent.futures import ThreadPoolExecutor
from common import *
lib = sys.argv[1]; jobs = int(sys.argv[2]) if len(sys.argv) > 2 else 4
base = f'{WORK}/{lib}/base'; spec = json.load(open(f'{HERE}/candidates.json'))[lib]
r1, e = run(lib, base); assert r1, e
r2, e = run(lib, base); assert r2, e
bad = failing(r1) | failing(r2) | (set(r1) ^ set(r2))
print(f'{lib}: {len(r1)} tests in the source, {sum(v["n"] for v in r1.values())} runs, not usable: {sorted(bad)}', flush=True)
def added_by(test, commit):
    """was this test written by the fix itself?"""
    if test.startswith('spec:'): return None
    f, l = test.rsplit(':', 1)
    b = git(lib, 'blame', '-s', '-l', '-L', f'{l},{l}', 'HEAD', '--', f).stdout
    return b.lstrip('^').startswith(commit[:9])
slow = {os.path.splitext(x)[0] for x in os.listdir(f'{base}/test/specs/redos')} if lib == 'marked' else set()
def timing(t): return re.match(r'spec:([^\[ ]*)', t)[1] in slow if t.startswith('spec:') else False     # fail when the machine is busy
def one(c):
    h = git(lib, 'rev-parse', c['commit']).stdout.strip(); d = f'{WORK}/{lib}/q/{h[:9]}'
    copy(base, d); p = git(lib, 'diff', f'{h}^', h, '--', *c['src']).stdout
    out = dict(c, commit=h[:9]); ok, why = patch(d, p, reverse=True)
    if not ok: return dict(out, error='cannot undo: ' + why)
    r, e = run(lib, d, timeout=400)
    shutil.rmtree(d, ignore_errors=True)
    if r is None: return dict(out, error=e)
    f = sorted(x for x in failing(r) - bad if not timing(x)); lost = sorted(set(r1) - set(r) - bad)
    return dict(out, catchers=[dict(test=t, path=r[t]['path'], paths=r[t]['failed'][:12], partial=len(r[t]['failed']) < r[t]['n'], by_fix=added_by(t, h)) for t in f], lost=lost[:20], lost_n=len(lost))
with ThreadPoolExecutor(jobs) as ex: res = []; [(res.append(x), print(x['commit'], x['title'][:70], '|', x.get('error') or f"caught by {weight(x['catchers'])}, of which written by the fix {sum(bool(k['by_fix']) for k in x['catchers'])}, lost {x['lost_n']}", flush=True)) for x in ex.map(one, spec)]
for x in res: x['weight'] = weight(x.get('catchers', []))
json.dump(dict(library=lib, head=git(lib, 'rev-parse', 'HEAD').stdout.strip(), tests=len(r1), unusable=sorted(bad), bugs=res), open(f'/mp/work/{lib}/qualify.json', 'w'), indent=1)
