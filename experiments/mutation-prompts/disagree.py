#!/usr/bin/env python3
"""Mutants that Stryker called alive and mutants.py called dead, run once more, two at a time, with the reason. Usage: disagree.py <library>"""
import sys, glob, collections
from concurrent.futures import ThreadPoolExecutor
from common import *
lib = sys.argv[1]; W = f'{WORK}/{lib}'; box, = glob.glob(f'{W}/mut/.stryker-tmp/sandbox*')
rep = json.load(open(f'{W}/mut/reports/mutation/mutation.json')); live = {m['id'] for m in json.load(open(f'{W}/mutants.json'))['survivors']}
ms = [dict(m, file=f[f.index('src/'):]) for f, x in rep['files'].items() for m in x['mutants'] if m['status'] in ('Survived', 'NoCoverage') and m['id'] not in live]
skip = noise(lib, f'{W}/base')
def one(m):
    r, e = run(lib, box, None, timeout=300, env={'__STRYKER_ACTIVE_MUTANT__': m['id'], 'NO_BUILD': '1'})
    if r is None: return m, e[:200]
    f = sorted(t for t, v in r.items() if not v['ok'] and not skip(t)); return m, f[:4] or 'alive'
kinds = collections.Counter()
with ThreadPoolExecutor(2) as ex:
    for m, why in ex.map(one, ms):
        k = 'alive' if why == 'alive' else why if isinstance(why, str) else ' '.join(sorted({t.rsplit(':', 1)[0] for t in why})); kinds[k] += 1
        print(m['id'], m['status'], 'static' if m.get('static') else '', m['file'], m['location']['start']['line'], m['mutatorName'], why, flush=True)
print(len(ms), 'disagreements:', dict(kinds))
