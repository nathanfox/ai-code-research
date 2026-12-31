import subprocess,sys,re,os,json,tempfile
libs=sys.argv[1]
def g(d,*a,inp=None,env=None):
    r=subprocess.run(['git','-C',d,*a],input=inp,capture_output=True,env=env)
    return r.returncode,r.stdout
T=re.compile(r'(^|/)(tests?|__tests__|specs?)/|\.(test|spec)\.|(^|/)test\.[tj]s$')
C=re.compile(r'\.(ts|js|mts)$'); SK=re.compile(r'(^|/)(docs?|bench|benchmarks?|examples?|dist|lib|scripts|website|node_modules)/|\.config\.|\.d\.ts$')
out={}
for n in sorted(os.listdir(libs)):
    d=f'{libs}/{n}'
    head=g(d,'log','-1','--format=%h %cs')[1].decode().strip()
    log=g(d,'log','--no-merges','--since=2019-01-01','--format=%H%x09%cs%x09%s')[1].decode(errors='replace').splitlines()
    env=dict(os.environ,GIT_INDEX_FILE=f'{tempfile.mkdtemp()}/i')
    g(d,'read-tree','HEAD',env=env)
    c=0;ok=[];fixes=0
    for l in log:
        h,dt,s=l.split('\t',2)
        if not re.search(r'\b(fix|fixes|fixed|bug|correct|handle|regression)\b',s,re.I) or re.search(r'typo|lint|docs?\b|readme|types?\b|deps|ci\b|build|bench',s,re.I): continue
        st=g(d,'show','--numstat','--format=',h)[1].decode(errors='replace').splitlines()
        src=[];tst=[];k=0
        for x in st:
            p=x.split('\t')
            if len(p)<3 or p[0]=='-':continue
            if not C.search(p[2]) : continue
            if T.search(p[2]): tst.append(p[2])
            elif not SK.search(p[2]): src.append(p[2]);k+=int(p[0])+int(p[1])
        if not src or not tst or k>60: continue
        fixes+=1
        patch=g(d,'diff','-U3',f'{h}^',h,'--',*src)[1]
        rc,_=g(d,'apply','--cached','--check','-R','-',inp=patch,env=env)
        if rc==0: ok.append((dt,h[:9],k,src,s))
    out[n]=dict(head=head,fixes=fixes,ok=ok)
    print(f'{n:20} head {head}  small fixes with a test {fixes:4}  still reversible {len(ok):3}  since 2026-11: {sum(o[0]>="2026-11" for o in ok)}',flush=True)
json.dump(out,open('mine/out.json','w'),indent=1)
