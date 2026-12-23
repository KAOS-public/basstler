import sys; sys.path.insert(0, 'SCRATCH/judge')
from recompute import *
prs = load()
code = lambda p: {k for k,v in p['lines'].items() if v[0]=='code'}
kind = lambda p, *ks: {k for k,v in p['lines'].items() if v[0] in ks}
def marked(p): return [code(p) & m.keys() for m in p['readings'].values()]
def pct(a, b): return 100*len(a&b)/len(b) if b else None
def mean_c(p, among, also):
    return st.fmean(pct(m|also, among) for m in marked(p)) if among else None
tot = Counter(v[0] for p in prs for v in p['lines'].values())
print('lines', sum(tot.values()), dict(tot), 'other', sum(p['other'] for p in prs), 'prs with other', sum(p['other']>0 for p in prs))
print('test lines', sum(v[3] for p in prs for v in p['lines'].values()))
def show(name, f): print(f'{name:28}', dist([(group(p), f(p)) for p in prs]))
ev = lambda p: set(p['lines'])
show('c', lambda p: mean_c(p, ev(p), kind(p,'blank')))
show('c no blank', lambda p: mean_c(p, ev(p)-kind(p,'blank'), set()))
show('c with text', lambda p: mean_c(p, ev(p), kind(p,'blank','comment','docstring')))
show('c code only', lambda p: mean_c(p, code(p), set()))
show('blank alone', lambda p: pct(kind(p,'blank'), ev(p)))
def minus(k):
    return lambda p: st.fmean(pct(kind(p,'blank') | {l for l in m if r[l]!=k}, ev(p)) for r, m in zip(p['readings'].values(), marked(p)))
show('c w/o imports', minus('imports'))
show('c source', lambda p: mean_c(p, {k for k,v in p['lines'].items() if not v[3]}, kind(p,'blank')))
show('c tests', lambda p: mean_c(p, {k for k,v in p['lines'].items() if v[3]}, kind(p,'blank')))
big = [p for p in prs if len(p['lines'])>=50]
print('>=50', dist([(group(p), mean_c(p, ev(p), kind(p,'blank'))) for p in big]))
print('>=50 nb', dist([(group(p), mean_c(p, ev(p)-kind(p,'blank'), set())) for p in big]))
# a and b from the recorded measurements
meas = {p['id']: json.loads((EXP/f"data/measurements/{p['id']}.json").read_text()) for p in prs}
diffcount = 0
for p in prs:
    m = meas[p['id']]
    sets = {'-':'removed','+':'added'}
    mine = {(i, s, int(n)): k for i,f in enumerate(m['files'],1) for s in '-+' for n,k in f[sets[s]]['kinds'].items()}
    theirs = {k: v[0] for k,v in p['lines'].items()}
    if mine != theirs:
        extra = set(mine)-set(theirs); miss = set(theirs)-set(mine); other = [k for k in set(mine)&set(theirs) if mine[k]!=theirs[k]]
        diffcount += 1
        print('  differ', p['id'], 'only theirs', len(extra), 'only mine', len(miss), 'kind differs', len(other))
    if m['other_changed_lines'] != p['other']: print('  other differs', p['id'], m['other_changed_lines'], p['other'])
    p['meas'] = m
print('PRs whose changed lines differ', diffcount)
def mset(p, f):
    return {(i,s,n) for i,fl in enumerate(p['meas']['files'],1) for s,key in (('-','removed'),('+','added')) for n in f(fl, fl[key])}
allm = lambda p: mset(p, lambda fl, sd: [int(n) for n in sd['kinds']])
def free(p): return mset(p, lambda fl, sd: [int(n) for n in sd['kinds'] if fl['has_same_tree'] or int(n) not in sd['visible_without_whitespace']])
def files_(p): return mset(p, lambda fl, sd: [int(n) for n in sd['kinds']] if fl['mechanical_kinds'] is not None else [])
def proven(p): return mset(p, lambda fl, sd: [int(n) for n in sd['kinds'] if int(n) not in sd['unproven']])
txt = lambda p: kind(p,'comment','docstring')
for name, f in (('a', free), ('b files', files_), ('b lines', proven)):
    show(name, lambda p: pct(f(p)-txt(p), allm(p)))
n = sum(len(p['lines']) for p in prs)
print('pooled a', 100*sum(len(free(p)-txt(p)) for p in prs)/n, 'b', 100*sum(len(proven(p)-txt(p)) for p in prs)/n,
      'c', sum(len(p['lines'])*mean_c(p, ev(p), kind(p,'blank')) for p in prs)/n,
      'c nb', 100*sum(st.fmean(map(len, marked(p))) for p in prs)/(n - tot['blank']))
# gap
mk, pv, prk = Counter(), Counter(), defaultdict(set); pu = 0
for p in prs:
    w = 1/len(p['readings']); P = proven(p)
    for r, m in zip(p['readings'].values(), marked(p)):
        for l in m:
            mk[r[l]] += w; pv[r[l]] += w*(l in P); prk[r[l]].add(p['id'])
        pu += w*len((P & code(p)) - m)
print('code', tot['code'], 'marked', sum(mk.values()), 'proven', sum(pv.values()), 'unmarked proven', pu)
for k,v in mk.most_common(): print('  ', k, v, pv[k], v-pv[k], len(prk[k]))
big2 = sorted(((st.fmean(map(len, marked(p))), p['id']) for p in prs), reverse=True)
print('largest marked', big2[:4], sum(x for x,_ in big2[:2])/sum(mk.values()))
# imports
only_imp = sum(set(r for m, rr in zip(marked(p), p['readings'].values()) for r in (rr[l] for l in m)) == {'imports'} for p in prs)
anyimp = [p for p in prs if any('imports' in (rr[l] for l in m) for m, rr in zip(marked(p), p['readings'].values()))]
oneline = [st.fmean(sum(rr[l]=='imports' for l in m) for m, rr in zip(marked(p), p['readings'].values())) for p in anyimp]
print('PRs whose only kind is imports', only_imp, 'PRs with any mark', sum(any(marked(p)) for p in prs), 'PRs with imports', len(anyimp), 'import lines per such PR', sorted(oneline))
# agreement
b=of=os_=ne=0; diffs=[]
for p in prs:
    ms = marked(p)
    if len(ms)<2: continue
    x,y = ms; b+=len(x&y); of+=len(x-y); os_+=len(y-x); ne+=len(code(p)-x-y)
    s = [pct(m|kind(p,'blank'), ev(p)) for m in ms]; diffs.append(abs(s[0]-s[1]))
N=b+of+os_+ne; po=(b+ne)/N; p1=(b+of)/N; p2=(b+os_)/N; pe=p1*p2+(1-p1)*(1-p2)
print('agreement', len(diffs), N, b, of, os_, ne, po, (po-pe)/(1-pe), sum(d<0.05 for d in diffs), max(diffs))
# marks that name unchanged or non-code lines
for p in prs:
    for name, m in p['readings'].items():
        u = [l for l in m if l not in p['lines']]
        nc = [l for l in m if l in p['lines'] and p['lines'][l][0]!='code']
        if u: print('  unchanged marked', name, p['id'], len(u), 'noncode', len(nc))
print('twice', sum(p['twice'] for p in prs), 'one reader', sum(len(p['readings'])==1 for p in prs))
# stop rule without the 2 sided
vals = [mean_c(p, ev(p), kind(p,'blank')) for p in prs]
print('sorted c', [round(v,1) for v in sorted(vals)])
