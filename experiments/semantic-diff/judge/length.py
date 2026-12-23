import json,re,statistics
from concurrent.futures import ProcessPoolExecutor
from lib import *
exec(open("recompute.py").read().split("def one(pid)")[0].replace("from lib import *",""))
def words(t): return len(re.findall(r"\w+",t))
def body(d,ctx):
    inh=False;w=0;n=0
    for l in d.split("\n"):
        if l.startswith("diff --git"): inh=False
        elif l.startswith("@@"): inh=True
        elif inh and (l[:1] in "+-" or (ctx and l[:1]==" ")): w+=words(l[1:]);n+=1
    return w,n
def one(pid):
    ch,ex,st=load(pid)
    a=nidiff(ch.base_files,ch.head_files); r=nidiff(ch.content(st[-1]),ch.head_files)
    s=sum(words(x.action.sentence) for x in ex.steps)
    places=[]
    for x in ex.steps:
        j=x.action.to_json(); places.append(len(j.get("places") or j.get("files") or [1]))
    return pid,len(ex.steps),s,body(a,False)[0],body(r,False)[0],body(a,True)[0],body(r,True)[0],a.count("\n@@"),r.count("\n@@"),places,[type(x.action).__name__ for x in ex.steps]
if __name__=="__main__":
    with ProcessPoolExecutor(2) as pool: L=list(pool.map(one,PRS))
    json.dump(L,open("length.json","w"))
    for name,i,j in (("changed lines only",3,4),("with context",5,6)):
        rat=[(x[2]+x[j])/x[i] for x in L if x[i]]
        print(name,"median ratio",statistics.median(rat),"shorter",sum(r<1 for r in rat),"shorter by 20%",sum(r<0.8 for r in rat),"longer",sum(r>1 for r in rat),"pooled",sum(x[2]+x[j] for x in L)/sum(x[i] for x in L))
    good=[x for x in L if x[1]+x[8]<x[7]]
    print("fewer items",[(x[0],x[7],x[1]+x[8],max(x[9],default=0)) for x in good])
    for k in (2,3,5,8):
        flag=[x for x in L if max(x[9],default=0)>=k]; rest=[x for x in L if x not in flag]
        f=lambda S:(len(S),sum(x[1]+x[8]<x[7] for x in S),sum((x[2]+x[6])/x[5]<0.8 for x in S if x[5]),sum((x[2]+x[4])/x[3]<0.8 for x in S if x[3]))
        print("max places>=",k,"(n, fewer items, 20% fewer words ctx, 20% fewer words bare)",f(flag),"others",f(rest))
