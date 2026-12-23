import json,ast,re
from lib import *
exec(open("matches.py").read().split("res=[]")[0].replace("def one(pid)","def onepairs(pid)"))
def full(n): 
    import copy
    n=copy.deepcopy(n); n.name="_"; return ast.unparse(n)
found=[]
for pid in PRS:
    ch,ex,st=load(pid); B=texts(ch.base);H=texts(ch.head);b=defs(B);h=defs(H)
    rem=[k for k in b if k not in h]; add=[k for k in h if k not in b]
    claimed=" || ".join(s.action.sentence for s in ex.steps if type(s.action).__name__.startswith(("Move","Rename")))
    for r in rem:
        for a in add:
            if full(b[r])==full(h[a]) and r[1].split(".")[-1] not in claimed and a[1].split(".")[-1] not in claimed:
                found.append((pid,r,a,h[a].end_lineno-h[a].lineno+1,len(tk(full(b[r])))))
print(len(found))
for f in found: print(f)
