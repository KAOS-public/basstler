import json,re,statistics,difflib,random,ast
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from lib import *
exec(open("matches.py").read().split("res=[]")[0].replace("def one(pid)","def onepairs(pid)"))
import subprocess,tempfile
exec(open("recompute.py").read().split("def one(pid)")[0].replace("from lib import *",""))
def added_lines(diff):
    f=None;n=0;inh=False;out=[]
    for l in diff.split("\n"):
        if l.startswith("diff --git"): inh=False
        elif not inh and l.startswith("+++ "): f=l[6:].split("/",1)[1] if l[6:].startswith("b/") else l[6:]
        elif l.startswith("@@"): inh=True; n=int(re.search(r"\+(\d+)",l)[1])
        elif inh:
            if l[:1]=="+": out.append((f,n,l[1:])); n+=1
            elif l[:1]!="-" and not l.startswith("\\"): n+=1
    return out
def one(pid):
    pairs,ren,ex=onepairs(pid); ch,_,st=load(pid)
    B=texts(ch.base);H=texts(ch.head);b=defs(B);h=defs(H)
    matched={c[2] for c in pairs}
    new=[k for k in h if not any((ren.get(o[0],o[0]),o[1])==k for o in b) and k not in matched]
    rng={}
    for k in new:
        n=h[k]; s=min([n.lineno]+[d.lineno for d in n.decorator_list]); rng.setdefault(k[0],[]).append((s,n.end_lineno,k))
    d=nidiff(ch.content(st[-1]),ch.head_files)
    lines=[x for x in added_lines(d) if x[2].strip()]
    cnt=0;used=set()
    for f,n,l in lines:
        cov=[r for r in rng.get(f,[]) if r[0]<=n<=r[1]]
        if cov: cnt+=1; used.add(min(cov,key=lambda r:r[0])[2])
    # comment / docstring lines outside new definitions
    doc=0; lit={}
    for f,n,l in lines:
        if any(r[0]<=n<=r[1] for r in rng.get(f,[])): continue
        if f not in lit:
            s=set()
            try:
                for nd in ast.walk(ast.parse(H[f])):
                    if isinstance(nd,ast.Expr) and isinstance(nd.value,ast.Constant) and isinstance(nd.value.value,str): s|=set(range(nd.lineno,nd.end_lineno+1))
            except (SyntaxError,KeyError): pass
            lit[f]=s
        if n in lit[f] or l.strip().startswith("#"): doc+=1
    return pid,cnt,len(used),doc
if __name__=="__main__":
    with ProcessPoolExecutor(2) as pool: N={r[0]:r for r in pool.map(one,PRS)}
    R=json.load(open("recompute.json"))
    A=[];Bm=[];C=[];tot=[0,0,0];nd=[]
    for x in R:
        pid=x[0];d=x[3][0];r=x[4][0];_,c,k,doc=N[pid]
        A.append((1-r/d if d else 0) if False else ((d-r)/(d-c) if d-c else 1.0))
        Bm.append((d-r+c)/d if d else 0)
        C.append((d-r+c+doc)/d if d else 0)
        tot[0]+=c;tot[1]+=d;tot[2]+=doc; nd.append(k)
    D=[((x[3][0]-x[4][0])/(x[3][0]-N[x[0]][1]-N[x[0]][3]) if x[3][0]-N[x[0]][1]-N[x[0]][3] else 1.0) for x in R]
    for n,v in (("new defs and comments out of both sides",D),("new defs out of both sides",A),("add-definition as one action",Bm),("plus comments/docstrings explained too",C)):
        g=[x[1] if x[1].split('/')[0] in ('KAOS-public','cram2') else 'o' for x in R]
        G={}
        for val,gg in zip(v,g): G.setdefault(gg,[]).append(val)
        rr=random.Random(20261224); ms=sorted(statistics.median([z for q in G.values() for z in rr.choices(q,k=len(q))]) for _ in range(10000))
        print(n,"median",round(statistics.median(v),3),"CI",round(ms[249],3),round(ms[9749],3),"third",sum(a>=1/3 for a in v))
    print("new-def lines",tot[0],"of",tot[1],tot[0]/tot[1],"definitions",sum(nd),"comment/doc lines elsewhere",tot[2])
    print("PRs where all changed lines are new defs",[x[0] for x in R if x[3][0]==N[x[0]][1]])
