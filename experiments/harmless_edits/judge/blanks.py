import sys, random; sys.path.insert(0,'SCRATCH/judge')
from recompute import *
prs = load()
def hunks(p):
    out=[]
    for pos,(s,old,new,rem,add,before,after) in enumerate(p['files'],1):
        d = git(REPOS/p['project'].replace('/','__'),'diff','--find-renames','-U0',p['base'],p['head'],'--',*([old] if old==new else [old,new]))
        for m in re.finditer(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', d, re.M):
            a,an,b,bn=m.groups(); an=int(an if an is not None else 1); bn=int(bn if bn is not None else 1)
            out.append([(pos,'-',n) for n in range(int(a),int(a)+an)]+[(pos,'+',n) for n in range(int(b),int(b)+bn)])
    return out
def runs(p):
    """maximal runs of consecutive changed lines on one side"""
    ks=sorted(p['lines']); out=[]
    for k in ks:
        if out and out[-1][-1][:2]==k[:2] and out[-1][-1][2]==k[2]-1: out[-1].append(k)
        else: out.append([k])
    return out
tot=Counter(); rows=[]
alt={k:[] for k in ('blank_in_hunk_of_only_harmless','blank_in_run','blank_in_no_read','blank_counted_unskippable','only_blankfree','whole_hunks_only')}
for p in prs:
    H=hunks(p); L=p['lines']
    ms=[set(k for k in m if k in L and L[k][0]=='code') for m in p['readings'].values()]
    blank={k for k,v in L.items() if v[0]=='blank'}
    res=defaultdict(list)
    for M in ms:
        must = lambda k: L[k][0]!='blank' and k not in M   # comments, docstrings and unmarked code must be read
        free_blank=set(); whole=set()
        for h in H:
            if not any(must(k) for k in h):
                free_blank |= set(h)&blank; whole |= set(h)
        for k in blank: tot['beside_read' if k not in free_blank else 'alone_or_harmless'] += 1/len(ms)
        # blank inside a run of added lines with read lines both before and after it
        for r in runs(p):
            for i,k in enumerate(r):
                if L[k][0]=='blank':
                    b=any(must(x) for x in r[:i]); a=any(must(x) for x in r[i+1:])
                    tot['inside' if a and b else 'edge' if a or b else 'run_without_read'] += 1/len(ms)
        N=len(L)
        res['hunk'].append(100*len(M|free_blank)/N)
        res['whole'].append(100*len(whole)/N)
        res['noblankskip'].append(100*len(M)/N)
    alt['blank_in_hunk_of_only_harmless'].append((group(p), st.fmean(res['hunk'])))
    alt['whole_hunks_only'].append((group(p), st.fmean(res['whole'])))
    alt['blank_counted_unskippable'].append((group(p), st.fmean(res['noblankskip'])))
print(dict((k,round(v,1)) for k,v in tot.items()))
for k,v in alt.items():
    if v: print(k, dist(v))
# ten pull requests, seeded draw among those with blank lines
r=random.Random(20261223)
ten=r.sample([p for p in prs if any(v[0]=='blank' for v in p['lines'].values())],10)
for p in ten:
    L=p['lines']; M=set.intersection(*[set(m)&set(L) for m in p['readings'].values()]) if p['readings'] else set()
    blank=[k for k,v in L.items() if v[0]=='blank']
    beside=alone=0; kinds=Counter()
    H=hunks(p)
    for h in H:
        nb=sum(k in L and L[k][0]=='blank' for k in h)
        if not nb: continue
        read=[k for k in h if L[k][0]!='blank' and k not in M]
        if read: beside+=nb
        else:
            alone+=nb
            kinds['hunk only blank' if all(L[k][0]=='blank' for k in h) else 'with harmless code']+=nb
    print(f"{p['id']}: blank {len(blank)} of {len(L)}; in a hunk with lines to read {beside}; in a hunk with nothing to read {alone} {dict(kinds)}")
