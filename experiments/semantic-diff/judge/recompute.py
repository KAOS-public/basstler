import json,random,statistics,subprocess,tempfile,time,sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from lib import *
def changed(diff):
    n=nb=0; hunks=0; inh=False
    for l in diff.split("\n"):
        if l.startswith("diff --git"): inh=False
        elif l.startswith("@@"): inh=True; hunks+=1
        elif inh and l[:1] in "+-":
            nb+=1; n+=bool(l[1:].strip())
    return n,nb,hunks
def write(d,files):
    for p,b in files.items():
        q=d/p; q.parent.mkdir(parents=True,exist_ok=True); q.write_bytes(b)
def nidiff(a,b):
    with tempfile.TemporaryDirectory() as t:
        t=Path(t); (t/"a").mkdir(); (t/"b").mkdir(); write(t/"a",a); write(t/"b",b)
        return subprocess.run(["git","diff","--no-index","--find-renames","a","b"],cwd=t,capture_output=True,encoding="utf-8",errors="replace").stdout
def one(pid):
    p=PRS[pid]; ch,ex,st=load(pid)
    direct=changed(git(pid,"diff","--find-renames",p.base_commit,p.landed_commit,"--","*.py","*.pyi"))
    head=ch.head_files
    whole=changed(nidiff(ch.base_files,head))
    final=ch.content(st[-1]); final.update({k:v for k,v in head.items() if k in ch.unread and False})
    rest=changed(nidiff(final,head))
    # without layout
    code=ch.base
    for s in ex.steps:
        nx=s.action.apply(code)
        code=nx if nx is not None else None
        if code is None: break
    nolay=changed(nidiff(ch.content(code),head)) if code is not None else None
    return pid,p.project,direct,whole,rest,nolay,len(ex.steps)
if __name__=="__main__":
    with ProcessPoolExecutor(2) as pool: R=list(pool.map(one,PRS))
    json.dump(R,open("recompute.json","w"))
