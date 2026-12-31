"""How likely is an agent to be shown a mutant that leads to a returning bug? No agents. Usage: odds.py <results folder>"""
import json, re, random, collections, sys, os
os.chdir(sys.argv[1]); R=random.Random(1); T=4000
def fix(b):
    out=collections.defaultdict(set); f=None; n=0
    for l in b['diff'].splitlines():
        if l.startswith('--- '): f=re.sub(r'^.*?(?=src/)','',l.split()[1])
        elif l.startswith('@@'): n=int(re.match(r'@@ -(\d+)',l)[1])
        elif l.startswith('-'): out[f].add(n); n+=1
        elif l.startswith('+'): out[f].add(n)
        elif l.startswith(' '): n+=1
    return out
tot={}
def add(name,k,l,v): tot.setdefault((name,k),{})[l]=v
for lib in ('cron-parser','immer','marked'):
    d=json.load(open(f'{lib}/mutants.json')); S=[m for m in d['survivors']]
    if lib=='immer':
        have={m['id'] for m in S}; ids={l.split()[0] for l in open('immer/disagree.log') if l.rstrip().endswith(' alive')}
        rep=json.load(open('immer/mut/reports/mutation/mutation.json'))
        S+=[dict(m,file=f[f.index('src/'):]) for f,x in rep['files'].items() for m in x['mutants'] if m['id'] in ids-have]
    links={c:{x['id'] for x in v} for c,v in d['links'].items()}
    bugs=[b for b in json.load(open(f'{lib}/chosen.json'))['bugs'] if b['kind']=='returning']
    fx={b['commit']:fix(b) for b in bugs}
    def near(m,b,w): return any(abs(m['location']['start']['line']-n)<=w for n in fx[b][m['file']])
    pools={'all survivors':S}
    for w in (10,25): pools[f'within {w} lines of a fix']=[m for m in S if any(near(m,b,w) for b in fx)]
    print(lib,{k:len(v) for k,v in pools.items()},'linked',sum(bool(v) for v in links.values()),'linked kept within 10:',sum(any(m['id'] in v for m in pools['within 10 lines of a fix']) for v in links.values()))
    for name,pool in pools.items():
        for one in (False,True):
            for k in (10,30,50,100):
                hit=0
                for _ in range(400):
                    p=pool[:]; R.shuffle(p)
                    if one:
                        seen=set(); a=[]; rest=[]
                        for m in p: key=(m['file'],m['location']['start']['line']); (rest if key in seen else a).append(m); seen.add(key)
                        p=a+rest
                    s={m['id'] for m in p[:k]}; hit+=sum(bool(v&s) for v in links.values())
                add(name+(', one per line first' if one else ''),k,lib,hit/400)
    # changed code plus the same amount of decoys
    P=pools['within 10 lines of a fix']; O=[m for m in S if m not in P]
    for k in (10,30,50,100):
        hit=0
        for _ in range(400):
            p=P+R.sample(O,min(len(O),len(P))); R.shuffle(p); s={m['id'] for m in p[:k]}; hit+=sum(bool(v&s) for v in links.values())
        add('within 10 lines, plus as many decoys',k,lib,hit/400)
print('expected number of returning bugs, of 24, for which at least one linked mutant is shown')
for (n,k),v in tot.items(): print(f'{n:48} {k:4} shown per attempt: {sum(v.values()):5.1f}  ',{a:round(b,1) for a,b in v.items()})
