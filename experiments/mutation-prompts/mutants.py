#!/usr/bin/env python3
"""Second look at Stryker's result, with our own driver. No agents. Usage: mutants.py <library> [jobs]
1. Runs every survivor again with the whole remaining test suite: is it really alive?   2. Runs a sample of killed mutants: really dead?
3. Runs every real survivor against the upstream tests of the returning bugs: which bugs can a mutant point to?"""
import sys, random, glob, collections, time
from concurrent.futures import ThreadPoolExecutor
from common import *
lib = sys.argv[1]; jobs = int(sys.argv[2]) if len(sys.argv) > 2 else 6; W = f'{WORK}/{lib}'; t0 = time.time()
rep = json.load(open(f'{W}/mut/reports/mutation/mutation.json')); chosen = json.load(open(f'{W}/chosen.json'))['bugs']
box, = glob.glob(f'{W}/mut/.stryker-tmp/sandbox*')
ms = [dict(m, file=f[f.index('src/'):]) for f, x in rep['files'].items() for m in x['mutants']]
count = collections.Counter(m['status'] for m in ms); print(lib, len(ms), 'mutants', dict(count), flush=True)
skip = noise(lib, f'{W}/base')
def real(r): return {t: v for t, v in r.items() if not v['ok'] and not skip(t)}
def go(d, m, files=None):
    r, e = run(lib, d, files, timeout=400, env={'__STRYKER_ACTIVE_MUTANT__': m['id'] if m else '', 'NO_BUILD': '1'})
    return ('dead', e) if r is None else (('dead', [p for v in real(r).values() for p in v['failed']]) if real(r) else ('alive', sum(v['n'] for v in r.values())))
def every(d, xs, files=None):
    with ThreadPoolExecutor(jobs) as ex: return list(ex.map(lambda m: go(d, m, files), xs))
base = go(box, None); print('no mutant:', base if base[0] == 'alive' else str(base)[:600], flush=True); assert base[0] == 'alive'
alive = [m for m in ms if m['status'] in ('Survived', 'NoCoverage')]
dead = random.Random(1).sample([m for m in ms if m['status'] == 'Killed'], 80)
res = every(box, dead); print('sample of killed mutants really dead:', sum(r[0] == 'dead' for r in res), 'of', len(res), [m['id'] for m, r in zip(dead, res) if r[0] != 'dead'], flush=True)
res = every(box, alive); by = collections.Counter((m['status'], r[0]) for m, r in zip(alive, res)); print('survivors looked at again:', dict(by), f'{time.time()-t0:.0f} s', flush=True)
live = [m for m, r in zip(alive, res) if r[0] == 'alive']
# the instrumented code with the upstream tests of the returning bugs
L = f'{W}/linkbox'; shutil.rmtree(L, ignore_errors=True); subprocess.run(['cp', '-a', box, L], check=True)
if lib != 'marked' and os.path.islink(f'{L}/node_modules'): pass
for sub in ('tests', '__tests__', 'test'):
    if os.path.isdir(f'{W}/link/{sub}'): shutil.rmtree(f'{L}/{sub}'); shutil.copytree(f'{W}/link/{sub}', f'{L}/{sub}')
ret = [b for b in chosen if b['kind'] == 'returning']; files = sorted({f for b in ret for f in b['files']})
base = go(L, None, files); print('upstream tests, no mutant:', base if base[0] == 'alive' else str(base)[:600], files, flush=True); assert base[0] == 'alive'
names = {b['commit']: {tuple(p) for c in b['catchers'] for p in c['paths']} for b in ret}
def fixlines(b):                               # lines of the workspace's source that undoing the fix changes
    out = collections.defaultdict(set); f = None; n = 0
    for l in b['diff'].splitlines():
        if l.startswith('--- '): f = l.split()[1][3:]
        elif l.startswith('@@'): n = int(re.match(r'@@ -(\d+)', l)[1])
        elif l.startswith('-'): out[f].add(n); n += 1
        elif l.startswith(' '): n += 1
    return out
at = {b['commit']: fixlines(b) for b in ret}; links = collections.defaultdict(list); odd = 0
for m, (s, why) in zip(live, every(L, live, files)):
    if s != 'dead': continue
    hit = [c for c, ns in names.items() if isinstance(why, list) and any(tuple(p) in ns for p in why)]; odd += not hit
    for c in hit: links[c].append(dict(id=m['id'], own=any(l in at[c][m['file']] for l in range(m['location']['start']['line'], m['location']['end']['line'] + 1))))
print('killed by upstream tests but not matched to a bug:', odd)
for b in ret:
    x = links[b['commit']]; print(f'{b["commit"]} {b["title"][:62]:62} linked to {len(x):3} survivors, {sum(k["own"] for k in x):3} of them on lines of the fix', flush=True)
json.dump(dict(library=lib, mutants=len(ms), stryker=count, survivors=[{k: m.get(k) for k in ('id', 'file', 'mutatorName', 'replacement', 'location', 'status', 'static')} for m in live], links=links, seconds=round(time.time() - t0)), open(f'{W}/mutants.json', 'w'), indent=1)
print(f'{lib}: {len(live)} real survivors of {len(ms)}, {sum(bool(links[b["commit"]]) for b in ret)} of {len(ret)} returning bugs linked, {time.time()-t0:.0f} s')
