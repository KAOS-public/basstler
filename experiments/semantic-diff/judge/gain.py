import json,difflib,statistics,re
from collections import Counter
from lib import *
M=json.load(open("matches.json")); R={x[0]:x for x in json.load(open("recompute.json"))}
exec(open("matches.py").read().split("res=[]")[0])
def src(files,key):
    p,q=key.split(":",1); n=defs(files)[(p,q)]
    return [l.strip() for l in files[p].split("\n")[n.lineno-1:n.end_lineno] if l.strip()]
gain=Counter()
for pid,v,r,a,n,m,how,hit in M:
    if how=="named": continue
    ch,ex,st=load(pid)
    x=src(texts(ch.base),r); y=src(texts(ch.head),a)
    sm=difflib.SequenceMatcher(None,x,y,autojunk=False)
    gain[pid]+=2*sum(b.size for b in sm.get_matching_blocks())
shares=[];new=[]
for pid,x in R.items():
    d=x[3][0];r=x[4][0]
    shares.append(1-r/d if d else 0); new.append(1-max(r-gain[pid],0)/d if d else 0)
print("all maybe+missed pairs explained (upper bound): median",statistics.median(shares),"->",statistics.median(new),"third",sum(s>=1/3 for s in new), "lines",sum(gain.values()),dict(gain))
# any removed line that reappears added anywhere in the same PR (perfect-move upper bound)
ident=[];pool=[0,0];opt=[]
for pid,x in R.items():
    p=PRS[pid]; d=git(pid,"diff","--find-renames",p.base_commit,p.landed_commit,"--","*.py","*.pyi")
    mi=Counter();pl=Counter();inh=False
    for l in d.split("\n"):
        if l.startswith("diff --git"): inh=False
        elif l.startswith("@@"): inh=True
        elif inh and l[:1]=="-" and l[1:].strip(): mi[l[1:].strip()]+=1
        elif inh and l[:1]=="+" and l[1:].strip(): pl[l[1:].strip()]+=1
    both=sum(v for k,v in (mi&pl).items() if len(k)>=12)*2
    ident.append(both/x[3][0] if x[3][0] else 0); pool[0]+=both; pool[1]+=x[3][0]
print("lines that reappear verbatim elsewhere: median",statistics.median(ident),"pooled",pool[0]/pool[1])
n=0
for pid in PRS:
    p=PRS[pid]
    for l in git(pid,"diff","--find-renames","--name-status",p.base_commit,p.landed_commit).splitlines():
        if l[0]=="R": n+=1; print(pid,l)
print("renamed files",n)
