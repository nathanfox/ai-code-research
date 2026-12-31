#!/usr/bin/env python3
"""The linking step of mutants.py without rechecking every survivor first, which would take hours for marked. No agents.
Usage: links.py <library> [jobs] [log of disagree.py: only the mutants it found alive]. 1. Runs every mutant that Stryker calls a survivor against the upstream unit tests of the returning bugs.
2. Runs the mutants that a bug's tests kill, plus a random 60 of the rest, against the whole remaining test suite: are they really alive?"""
import sys; lib0 = sys.argv[1]; jobs = int(sys.argv[2]); only = sys.argv[3] if len(sys.argv) > 3 else None
src = open(__file__.replace('links.py', 'mutants.py')).read().split('\nbase = go(box, None)')[0]
sys.argv = ['mutants.py', lib0, str(jobs)]; exec(src)
alive = [m for m in ms if m['status'] in ('Survived', 'NoCoverage')]
if only: ids = {l.split()[0] for l in open(only) if l.rstrip().endswith(' alive')}; alive = [m for m in alive if m['id'] in ids]
L = f'{W}/linkbox'; shutil.rmtree(L, ignore_errors=True); subprocess.run(['cp', '-a', box, L], check=True)
for sub in ('__tests__', 'test'):
    if os.path.isdir(f'{W}/link/{sub}'): shutil.rmtree(f'{L}/{sub}'); shutil.copytree(f'{W}/link/{sub}', f'{L}/{sub}')
ret = [b for b in chosen if b['kind'] == 'returning']; files = sorted({f for b in ret for f in b['files'] if lib != 'marked' or 'unit' in f})
t = time.time(); base = go(L, None, files); print('upstream unit tests, no mutant:', base, files, f'{time.time()-t:.1f} s', flush=True); assert base[0] == 'alive'
names = {b['commit']: {tuple(p) for c in b['catchers'] for p in c['paths']} for b in ret}
def fixlines(b):
    out = collections.defaultdict(set); f = None; n = 0
    for l in b['diff'].splitlines():
        if l.startswith('--- '): f = l.split()[1][3:]
        elif l.startswith('@@'): n = int(re.match(r'@@ -(\d+)', l)[1])
        elif l.startswith('-'): out[f].add(n); n += 1
        elif l.startswith(' '): n += 1
    return out
at = {b['commit']: fixlines(b) for b in ret}; links = collections.defaultdict(list); odd = 0; hits = {}; done = 0
with ThreadPoolExecutor(jobs) as ex:
    for m, (s, why) in zip(alive, ex.map(lambda m: go(L, m, files), alive)):
        done += 1
        if done % 200 == 0: print(done, 'of', len(alive), f'{time.time()-t0:.0f} s', flush=True)
        if s != 'dead': continue
        hit = [c for c, ns in names.items() if isinstance(why, list) and any(tuple(p) in ns for p in why)]; odd += not hit
        if hit: hits[m['id']] = (m, hit)
print(len(hits), 'mutants killed by a returning bug\'s tests;', odd, 'killed but not matched to a bug', f'{time.time()-t0:.0f} s', flush=True)
rest = random.Random(2).sample([m for m in alive if m['id'] not in hits], 0 if only else 60)
r1 = every(box, [m for m, _ in hits.values()]); print('whole suite, linked mutants:', dict(collections.Counter(r[0] for r in r1)), f'{time.time()-t0:.0f} s', flush=True)
for (m, hit), (s, _) in zip(hits.values(), r1):
    if s != 'alive': continue
    for c in hit: links[c].append(dict(id=m['id'], own=any(l in at[c][m['file']] for l in range(m['location']['start']['line'], m['location']['end']['line'] + 1))))
def save(sample):
    json.dump(dict(library=lib, mutants=len(ms), stryker=count, note='survivors as Stryker reports them; only the linked ones and a sample were run again', sample=sample,
      survivors=[{k: m.get(k) for k in ('id', 'file', 'mutatorName', 'replacement', 'location', 'status', 'static')} for m in alive], links=links, seconds=round(time.time() - t0)), open(f'{W}/links-more.json' if only else f'{W}/mutants.json', 'w'), indent=1)
for b in ret:
    x = links[b['commit']]; print(f'{b["commit"]} {b["title"][:62]:62} linked to {len(x):3} survivors, {sum(k["own"] for k in x):3} of them on lines of the fix', flush=True)
print(f'{lib}: {sum(bool(links[b["commit"]]) for b in ret)} of {len(ret)} returning bugs linked', flush=True); save(None)
r2 = every(box, rest); c2 = dict(collections.Counter(r[0] for r in r2)); save(c2); print('whole suite, sample of the other survivors:', c2, f'{time.time()-t0:.0f} s', flush=True)
