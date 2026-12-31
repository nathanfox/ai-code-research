"""Shared by the step 0 scripts. Runs inside the container (see box). A test is identified by its place in the source, file:line,
because immer runs one test under many configurations. marked's spec examples are identified by their name instead."""
import json, os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); WORK = '/mp/work'
LIBS = {
  'cron-parser': dict(runner='jest', ts='node_modules/typescript', tests=r'^tests/.*\.test\.ts$'),
  'immer': dict(runner='vitest', ts='node_modules/typescript', tests=r'^__tests__/.*\.(js|ts)$'),
  'marked': dict(runner='node', ts='node_modules/typescript', tests=r'^test/(unit/.*\.test\.js|specs/.*)$'),
}
def sh(cmd, cwd=None, inp=None, env=None, timeout=None):
    return subprocess.run(cmd, cwd=cwd, input=inp, capture_output=True, text=True, env={**os.environ, **(env or {})}, timeout=timeout)
def git(lib, *a, inp=None): return sh(['git', '-C', f'{WORK}/{lib}/repo', *a], inp=inp)
def copy(src, dst):
    shutil.rmtree(dst, ignore_errors=True); os.makedirs(os.path.dirname(dst), exist_ok=True)
    subprocess.run(['cp', '-al', src, dst], check=True)          # hard links: replace files, never write into them
    for r, ds, fs in os.walk(dst):
        ds[:] = [d for d in ds if d != 'node_modules']
        for f in fs:
            p = f'{r}/{f}'
            if not os.path.islink(p): t = open(p, 'rb').read(); m = os.stat(p).st_mode; os.unlink(p); open(p, 'wb').write(t); os.chmod(p, m)
    return dst
def patch(d, text, reverse=False):
    r = sh(['git', 'apply', *(['-R'] if reverse else []), '--whitespace=nowarn', '-'], cwd=d, inp=text, env={'GIT_CEILING_DIRECTORIES': os.path.dirname(d)})
    return r.returncode == 0, r.stderr.strip()[:300]
def run(lib, d, files=None, timeout=600, env=None):
    """-> {test: {'ok': bool, 'path': [titles], 'n': runs}}, or None with an error text"""
    one = lambda *x: list(x) if (env or {}).get('ONE') else []                  # one worker, if several runs share the machine
    kind = LIBS[lib]['runner']; out = tempfile.mktemp(suffix='.json'); res = {}
    def add(key, ok, path):
        x = res.setdefault(key, dict(ok=True, path=path, n=0, failed=[])); x['n'] += 1
        if not ok: x['ok'] = False; x['path'] = path; x['failed'].append(path)
    try:
        if kind == 'jest':
            cfg = json.dumps(dict(rootDir=d, testMatch=['**/tests/**/*.test.ts'], testEnvironment='node', cacheDirectory='/tmp/jest', transform={'^.+\\.ts$': ['ts-jest', {'diagnostics': False}]}))
            r = sh(['npx', 'jest', '--config', cfg, '--json', '--testLocationInResults', f'--outputFile={out}', *one('-i'), *(files or [])], d, env=env, timeout=timeout)
        elif kind == 'vitest':
            r = sh(['npx', 'vitest', 'run', '--reporter=json', f'--outputFile={out}', '--includeTaskLocation', '--typecheck.enabled=false', *one('--no-file-parallelism'), *(files or [])], d, env=env, timeout=timeout)
        else:
            if not (env or {}).get('NO_BUILD'):
                b = sh(['node', 'esbuild.config.js'], d, env=env, timeout=120)
                if b.returncode: return None, 'build: ' + b.stderr[-600:]
            fs = files or ['test/run-spec-tests.js'] + sorted('test/unit/' + f for f in os.listdir(f'{d}/test/unit') if f.endswith('.test.js') and f != 'demo.test.js')
            r = sh(['node', '--test', *one('--test-concurrency=1'), f'--test-reporter={HERE}/reporter.mjs', f'--test-reporter-destination={out}', *fs], d, env=env, timeout=timeout)
            crashed = set()
            for l in open(out):
                e = json.loads(l)
                if e['nesting'] == 0 and e['name'].endswith('.js') and not e['ok']: crashed.add(os.path.relpath(os.path.join(d, e['name']), d))
                if e['skip'] or not e.get('file'): continue
                f = os.path.relpath(e['file'], d)
                if e['nesting'] == 0 and e['name'].endswith('.js'): continue      # the file itself
                if 'run-spec' in f or 'node_modules' in f:
                    if not re.search(r' should (pass|fail)', e['name']): continue     # the group around one spec example
                add(f'spec:{e["name"]}' if 'run-spec' in f or 'node_modules' in f else f'{f}:{e["line"]}', e['ok'], [e['name']])
            for f in crashed:                                                     # a file that fails without a failing test didn't run at all
                if not any(not v['ok'] and (t.startswith('spec:') if 'run-spec' in f else t.startswith(f + ':')) for t, v in res.items()): add(f'{f}:0', False, ['the file itself'])
            return res, ''
        j = json.load(open(out))
        for t in j['testResults']:
            f = os.path.relpath(t['name'], d)
            if t.get('status') == 'failed' and not any(a['status'] == 'failed' for a in t['assertionResults']): add(f'{f}:0', False, [t.get('message', '')[:300]])
            for a in t['assertionResults']:
                if a['status'] in ('passed', 'failed'): add(f'{f}:{(a.get("location") or {}).get("line", 0)}', a['status'] == 'passed', a['ancestorTitles'] + [a['title']])
        return res, ''
    except subprocess.TimeoutExpired: return None, 'timeout'
    except (OSError, ValueError, KeyError) as e: return None, f'{type(e).__name__} {e}: ' + (r.stderr or r.stdout)[-800:]
    finally:
        if os.path.exists(out): os.unlink(out)
def noise(lib, d):
    """tests that fail for reasons of ours: marked's timing tests, and its man page tests, which all rewrite one file in the project folder, so
    copies of the suite running side by side in one folder break each other"""
    if lib != 'marked': return lambda t: False
    slow = {os.path.splitext(x)[0] for x in os.listdir(f'{d}/test/specs/redos')}; src = open(f'{d}/test/unit/bin.test.js').read().split('\n')
    man = next(i for i, l in enumerate(src, 1) if 'build-man.js' in l); start = max(i for i, l in enumerate(src[:man], 1) if l.startswith('describe('))
    def f(t):
        if t.startswith('spec:'): return re.match(r'spec:([^\[ ]*)', t)[1] in slow
        return t.startswith('test/unit/bin.test.js:') and int(t.rsplit(':', 1)[1]) >= start
    return f
def failing(res): return {k for k, v in res.items() if not v['ok']}

def weight(catchers):
    """how many test cases in the source catch a bug. The checks inside immer's patch helper count once per call of the helper."""
    seen = set()
    for c in catchers:
        if c['test'] in ('__tests__/patch.js:85', '__tests__/patch.js:92', '__tests__/patch.js:96'): seen |= {p[-2] for p in c['paths']}
        else: seen.add(c['test'])
    return len(seen)
