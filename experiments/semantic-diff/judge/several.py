import json,statistics
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from lib import *
exec(open("recompute.py").read().split("def one(pid)")[0].replace("from lib import *",""))
def one(pid):
    ch,ex,st=load(pid); head=ch.head_files
    D=[changed(nidiff(ch.content(c),head)) for c in st]
    acts=[]
    for i,s in enumerate(ex.steps):
        j=s.action.to_json(); n=len(j.get("places") or j.get("files") or [1])
        acts.append(dict(pid=pid,i=i,kind=type(s.action).__name__,sent=s.action.sentence,places=n,lines=D[i][0]-D[i+1][0],hunks=D[i][2]-D[i+1][2]))
    out={}
    for name,sel in (("hunks>=2",[a for a in acts if a["hunks"]>=2]),("places>=2",[a for a in acts if a["places"]>=2])):
        code=ch.base; applied=0; 
        for a in sel:
            nx=ex.steps[a["i"]].apply(code)
            if nx is not None: code=nx; applied+=1
        alone=changed(nidiff(ch.content(code),head))
        out[name]=(len(sel),applied,D[0][0]-alone[0],D[0][2]-alone[2],D[0][0],D[0][2])
    return pid,acts,out
if __name__=="__main__":
    with ProcessPoolExecutor(2) as pool: R=list(pool.map(one,PRS))
    json.dump(R,open("several.json","w"))
    A=[a for r in R for a in r[1]]
    d=json.loads((X/"data/checks/drawn_actions.json").read_text()); m=json.loads((X/"data/checks/action_verdicts.json").read_text())
    for name,f in (("hunks>=2",lambda a:a["hunks"]>=2),("places>=2",lambda a:a["places"]>=2),("both places>=3 and hunks>=2",lambda a:a["places"]>=3 and a["hunks"]>=2)):
        S=[a for a in A if f(a)]; prs=sorted({a["pid"] for a in S})
        keys={(a["pid"],a["i"]) for a in S}
        drawn=[(i,m[i]["verdict"],d[i]["sentence"][:80]) for i in range(100) if (d[i]["identifier"],d[i]["index"]) in keys]
        print(name,"actions",len(S),"PRs",len(prs),"lines",sum(a["lines"] for a in S),"hunks",sum(a["hunks"] for a in S),"kinds",Counter(a["kind"] for a in S).most_common(6))
        print("  drawn",len(drawn),"not right",[x for x in drawn if x[1]!="right"])
        if name in R[0][2]:
            v=[r[2][name] for r in R if r[2][name][0]]
            print("  applied alone: PRs",len(v),"applicable",sum(x[1] for x in v),"of",sum(x[0] for x in v),"lines saved",sum(x[2] for x in v),"median/PR",statistics.median([x[2] for x in v]),"median share",statistics.median([x[2]/x[4] for x in v]),"hunks saved",sum(x[3] for x in v),"median",statistics.median([x[3] for x in v]),"PRs saving>=3 hunks",sum(x[3]>=3 for x in v),">=5",sum(x[3]>=5 for x in v))
            print("  top",sorted([(x[3],x[2],r[0]) for r in R if (x:=r[2][name])[0]],reverse=True)[:8])
