#!/usr/bin/env python3
"""Runs random mutants through the whole remaining test suite with a generous time limit and says why each one died. mutants.py gave up
after 90 s, which on a busy machine looks like a dead mutant. No agents. Usage: reasons.py <library> <Survived|Killed> <n> <seed> <jobs>"""
import sys, glob, collections, random, time
from concurrent.futures import ThreadPoolExecutor
from common import *
lib, status, n, seed, jobs = sys.argv[1], sys.argv[2], *map(int, sys.argv[3:6]); W = f'{WORK}/{lib}'; box, = glob.glob(f'{W}/mut/.stryker-tmp/sandbox*')
rep = json.load(open(f'{W}/mut/reports/mutation/mutation.json'))
ms = random.Random(seed).sample([dict(m, file=f[f.index('src/'):]) for f, x in rep['files'].items() for m in x['mutants'] if m['status'] == status], n)
skip = noise(lib, f'{W}/base')
def one(m):
    t = time.time(); r, e = run(lib, box, None, timeout=400, env={'__STRYKER_ACTIVE_MUTANT__': m['id'] if m else '', 'NO_BUILD': '1'}); t = time.time() - t
    if r is None: return m, 'timeout' if e == 'timeout' else 'no result', e[:200], t
    f = sorted(k for k, v in r.items() if not v['ok']); real = [k for k in f if not skip(k)]
    return m, 'test failed' if real else 'alive', (real or f)[:3], t
print('no mutant, alone:', one(None)[1:], flush=True); kinds = collections.Counter(); secs = []
with ThreadPoolExecutor(jobs) as ex:
    for m, k, why, t in ex.map(one, ms): kinds[k] += 1; secs.append(t); print(m['id'], m['file'], m['location']['start']['line'], m['mutatorName'], k, why, f'{t:.0f} s', flush=True)
print(f'{lib}, {n} random mutants that Stryker calls {status}:', dict(kinds), f'longest {max(secs):.0f} s')
