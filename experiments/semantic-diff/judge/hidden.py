import re,json,io,tokenize,difflib
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from lib import *
def toks(t):
    return Counter(re.findall(r"[A-Za-z_]\w*|\d+|\"[^\"\n]*\"|'[^'\n]*'",t))
def one(pid):
    ch,ex,st=load(pid); out=[]; lay=0; layfree=0
    for k,s in enumerate(ex.steps):
        raw=s.action.apply(st[k]); b=texts(st[k]); r=texts(raw)
        for one_ in s.layout.lines:
            p=str(one_.file)
            old="".join(raw.files[one_.file].text.splitlines(True)[one_.first-1:one_.last])
            lay+=1
            if old and old in b.get(p,""): layfree+=1
        kind=type(s.action).__name__
        added=Counter(); 
        for p in r.keys()|b.keys():
            added+=toks(r.get(p,""))-toks(b.get(p,""))
        total=Counter()
        for p in r.keys()|b.keys(): total+=toks(r.get(p,""))
        for p in r.keys()|b.keys(): total-=toks(b.get(p,""))
        removed=Counter()
        for p in r.keys()|b.keys(): removed+=toks(b.get(p,""))
        removedall=Counter()
        for p in r.keys()|b.keys(): removedall+=toks(r.get(p,""))
        new=removedall-removed
        sent=s.action.sentence
        miss=[t for t in new if t.strip("\"'") not in sent]
        if miss: out.append((pid,k,kind,sent,miss[:8]))
    return out,lay,layfree
if __name__=="__main__":
    with ProcessPoolExecutor(2) as pool: R=list(pool.map(one,PRS))
    o=[x for r in R for x in r[0]]
    print("layout blocks",sum(r[1] for r in R),"of which on statements the action did not touch",sum(r[2] for r in R))
    print(len(o),Counter(x[2] for x in o))
    for x in o: print(x)
