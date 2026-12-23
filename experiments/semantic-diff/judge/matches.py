import ast,json,difflib,re,copy
from collections import Counter
from lib import *
def defs(files):
    out={}
    for p,f in files.items():
        try: t=ast.parse(f)
        except SyntaxError: continue
        def walk(n,pre):
            for c in ast.iter_child_nodes(n):
                if isinstance(c,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                    q=pre+c.name; out[(p,q)]=c; walk(c,q+".")
                else: walk(c,pre)
        walk(t,"")
    return out
def body(n):
    n=copy.deepcopy(n); n.name="_"
    b=n.body
    if b and isinstance(b[0],ast.Expr) and isinstance(b[0].value,ast.Constant) and isinstance(b[0].value.value,str): n.body=b[1:] or [ast.Pass()]
    return ast.unparse(n)
def tk(s): return re.findall(r"\w+|[^\w\s]",s)
def one(pid):
    p=PRS[pid]; ch,ex,st=load(pid)
    B=texts(ch.base); H=texts(ch.head)
    ren={}
    for l in git(pid,"diff","--find-renames","--name-status",p.base_commit,p.landed_commit).splitlines():
        x=l.split("\t")
        if x[0].startswith("R"): ren[x[1]]=x[2]
    b=defs(B); h=defs(H)
    removed=[k for k in b if (ren.get(k[0],k[0]),k[1]) not in h]
    added=[k for k in h if not any((ren.get(o[0],o[0]),o[1])==k for o in b)]
    cand=[]
    bb={k:tk(body(b[k])) for k in removed}; hh={k:tk(body(h[k])) for k in added}
    for r in removed:
        for a in added:
            if isinstance(b[r],ast.ClassDef)!=isinstance(h[a],ast.ClassDef): continue
            x,y=bb[r],hh[a]
            if len(x)<15 or len(y)<15 or min(len(x),len(y))/max(len(x),len(y))<0.4: continue
            s=difflib.SequenceMatcher(None,x,y,autojunk=False)
            if s.quick_ratio()<0.6: continue
            v=s.ratio()
            if v>=0.6: cand.append((v,r,a,b[r].end_lineno-b[r].lineno+1,h[a].end_lineno-h[a].lineno+1))
    cand.sort(key=lambda c:-c[0]); ur=set(); ua=set(); pairs=[]
    for c in cand:
        if c[1] in ur or c[2] in ua: continue
        ur.add(c[1]); ua.add(c[2]); pairs.append(c)
    # children of a matched class are not counted again
    def inside(k,m): return any(k[0]==o[0] and k[1].startswith(o[1]+".") for o in m)
    pairs=[c for c in pairs if not (inside(c[1],{d[1] for d in pairs}) and inside(c[2],{d[2] for d in pairs}))]
    return pairs,ren,ex
res=[]
for pid in PRS:
    pairs,ren,ex=one(pid)
    sents=[s.action.sentence for s in ex.steps]; kinds=[type(s.action).__name__ for s in ex.steps]
    maybe={(m.before,m.after) for m in ex.possible_matches}
    for v,r,a,n,m in pairs:
        old,new=r[1].split(".")[-1],a[1].split(".")[-1]
        hit=[s for s,k in zip(sents,kinds) if k.startswith(("Rename","Move","Copy")) and (re.search(r"\b"+re.escape(old)+r"\b",s) or re.search(r"\b"+re.escape(new)+r"\b",s) or any(x in s for x in r[1].split(".")[:-1]))]
        mb=any(x==f"{r[0]}:{r[1]}" or y==f"{a[0]}:{a[1]}" for x,y in maybe)
        how="named" if hit else "maybe" if mb else "missed"
        res.append((pid,round(v,2),f"{r[0]}:{r[1]}",f"{a[0]}:{a[1]}",n,m,how,hit[:1]))
json.dump(res,open("matches.json","w"),indent=1)
print(len(res),Counter((x[6],"eq" if x[1]==1 else ">=.8" if x[1]>=.8 else ".6-.8") for x in res))
for x in sorted(res,key=lambda x:(x[6],-x[1])):
    if x[6]!="named": print(x[6],x[1],x[0],x[2],"->",x[3],x[4],x[5])
