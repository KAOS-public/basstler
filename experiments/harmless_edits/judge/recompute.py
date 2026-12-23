"""Independent recomputation from git clones, reader mark files and measurement records."""
import ast, io, json, random, statistics as st, subprocess, sys, tokenize, re, math
from collections import Counter, defaultdict
from pathlib import Path

J = Path('SCRATCH')
REPOS = J / 'repos'
EXP = Path('CHECKOUT/experiments/harmless_edits')
READERS = Path('READERS')
SEED = 20261223

def git(repo, *a):
    return subprocess.run(['git', '-C', str(repo), '-c', 'core.quotepath=off', *a], capture_output=True,
                          check=True).stdout.decode('utf-8', 'replace')

def kinds_of(text):
    lines = text.split('\n')
    doc, instr = set(), set()
    try:
        tree = ast.parse(text)
        for n in ast.walk(tree):
            if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
                doc.update(range(n.lineno, n.end_lineno + 1))
        fs = []
        for t in tokenize.generate_tokens(io.StringIO(text).readline):
            if t.type == tokenize.STRING:
                instr.update(range(t.start[0] + 1, t.end[0] + 1))
            elif t.type == tokenize.FSTRING_START:
                fs.append(t.start[0])
            elif t.type == tokenize.FSTRING_END:
                instr.update(range(fs.pop() + 1, t.end[0] + 1))
    except (SyntaxError, ValueError, tokenize.TokenError):
        pass
    def k(n):
        if n in doc: return 'docstring'
        if n in instr: return 'code'
        s = lines[n - 1].strip()
        if not s: return 'blank'
        return 'comment' if s.startswith('#') else 'code'
    return k, lines

def is_test(p):
    q = Path(p)
    return bool({'test','tests','testing','test_support','test-data'} & set(q.parts[:-1])) or q.name.startswith('test_') or q.stem.endswith('_test') or q.name == 'conftest.py'

def changed(repo, base, head):
    """Per changed python file: (old path, new path, removed numbers, added numbers, old text, new text)."""
    raw = git(repo, 'diff', '--find-renames', '--name-status', '-z', base, head).split('\0')
    i, files, other = 0, [], 0
    while i < len(raw) and raw[i]:
        s = raw[i]
        if s[0] in 'RC':
            old, new = raw[i+1], raw[i+2]; i += 3
        else:
            old = new = raw[i+1]; i += 2
        files.append((s[0], old, new))
    num = git(repo, 'diff', '--find-renames', '--numstat', '-z', base, head).split('\0')
    i = 0
    while i < len(num) and num[i]:
        a, d, p = num[i].split('\t')
        if p == '':
            p = num[i+2]; i += 3
        else:
            i += 1
        if Path(p).suffix not in ('.py', '.pyi') and a != '-':
            other += int(a) + int(d)
    out = []
    for s, old, new in files:
        if Path(new).suffix not in ('.py', '.pyi'): continue
        before = None if s == 'A' else git(repo, 'show', f'{base}:{old}')
        after = None if s == 'D' else git(repo, 'show', f'{head}:{new}')
        paths = [old] if old == new else [old, new]
        diff = git(repo, 'diff', '--find-renames', '-U0', '--no-ext-diff', '--no-textconv', base, head, '--', *paths)
        rem, add = [], []
        for m in re.finditer(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', diff, re.M):
            a, an, b, bn = m.groups()
            rem += range(int(a), int(a) + int(an if an is not None else 1))
            add += range(int(b), int(b) + int(bn if bn is not None else 1))
        out.append((s, old, new, rem, add, before, after))
    return out, other

def load():
    sample = json.loads((EXP / 'data/sample.json').read_text())['pull_requests']
    prs = []
    for d in sample:
        ident = f"{d['project'].replace('/', '__')}-{d['number']}"
        repo = REPOS / d['project'].replace('/', '__')
        files, other = changed(repo, d['base_commit'], d['landed_commit'])
        lines = {}  # (position, sign, number) -> (kind, text, path, is_test)
        for pos, (s, old, new, rem, add, before, after) in enumerate(files, 1):
            for sign, nums, text, p in (('-', rem, before, old), ('+', add, after, new)):
                if not nums: continue
                k, ls = kinds_of(text)
                for n in nums:
                    lines[(pos, sign, n)] = (k(n), ls[n-1], new, is_test(new if s != 'D' else old))
        readings = {}
        for mf in sorted((EXP / 'data/marks').glob(f'*/{ident}.tsv')):
            marks, kinds = {}, {}
            for row in mf.read_text().split('\n'):
                if not row.strip(): continue
                span, kind, reason = row.split('\t')
                a, _, b = span.partition('..')
                m = re.match(r'F(\d+)([+-])(\d+)', a.strip()); n = re.match(r'F(\d+)([+-])(\d+)', (b or a).strip())
                assert m.group(1, 2) == n.group(1, 2)
                for x in range(int(m.group(3)), int(n.group(3)) + 1):
                    marks[(int(m.group(1)), m.group(2), x)] = kind
            readings[mf.parent.name] = marks
        prs.append(dict(id=ident, project=d['project'], twice=d['is_read_twice'], files=files, other=other,
                        lines=lines, readings=readings, base=d['base_commit'], head=d['landed_commit']))
    return prs

def group(p):
    return p['project'] if p['project'] in ('KAOS-public/basstler', 'cram2/cognitive_robot_abstract_machine') else 'independent'

def dist(vals):
    """vals: list of (group, value). Median, bootstrap interval (stratified)."""
    g = defaultdict(list)
    for gr, v in vals:
        if v is not None: g[gr].append(v)
    all_ = sorted(x for v in g.values() for x in v)
    r = random.Random(1)
    meds = sorted(st.median([x for v in g.values() for x in r.choices(v, k=len(v))]) for _ in range(20000))
    q = st.quantiles(all_, n=4, method='inclusive')
    return (f"n={len(all_)} med={st.median(all_):.1f} CI=({meds[500]:.1f},{meds[19499]:.1f}) q=({q[0]:.1f},{q[2]:.1f}) "
            f"range=({all_[0]:.1f},{all_[-1]:.1f}) >=20:{sum(x>=20 for x in all_)} zero:{sum(x==0 for x in all_)} "
            + ' '.join(f"{k.split('/')[-1][:8]}={st.median(v):.1f}" for k, v in g.items()))
