import json,random,statistics
R=json.load(open("recompute.json"))
def share(d,r): return max(0,1-r/d) if d else 0
def grp(p): return p if p.split("/")[0] in ("KAOS-public","cram2") else "other"
def med(v): return statistics.median(v)
def ci(vals,groups,seed=20261224):
    r=random.Random(seed); G={}
    for v,g in zip(vals,groups): G.setdefault(g,[]).append(v)
    ms=sorted(med([x for g in G.values() for x in r.choices(g,k=len(g))]) for _ in range(10000))
    return ms[249],ms[9749]
g=[grp(x[1]) for x in R]
for name,i in (("blank excluded",0),("blank included",1)):
    v=[share(x[3][i],x[4][i]) for x in R]
    print(name,"median",round(med(v),4),[round(c,3) for c in ci(v,g)],"third",sum(a>=1/3 for a in v),"zero",sum(a==0 for a in v),"pooled",round(1-sum(x[4][i] for x in R)/sum(x[3][i] for x in R),3),"total",sum(x[3][i] for x in R))
print("mismatch direct git vs files",sum(x[2][0]!=x[3][0] for x in R),[(x[0],x[2][0],x[3][0]) for x in R if x[2][0]!=x[3][0]])
v=[share(x[3][0],x[5][0]) if x[5] else None for x in R]
ok=[a for a in v if a is not None]; print("without layout: replayable",len(ok),"median",med(ok),"pooled",1-sum(x[5][0] for x in R if x[5])/sum(x[3][0] for x in R if x[5]))
items=[x[6]+x[4][2] for x in R]; h=[x[3][2] for x in R]
print("fewer",sum(a<b for a,b in zip(items,h)),"more",sum(a>b for a,b in zip(items,h)),"actions",sum(x[6] for x in R),"hunks left",sum(x[4][2] for x in R),"hunks",sum(h))
