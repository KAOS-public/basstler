"""Small changes where a plausible action or 'keeps behaviour' could be false."""
import json, shutil, subprocess, sys, textwrap, os
from pathlib import Path
from lib import O
from sample import DrawnPullRequest
from explain import explained
from adv_cases import CASES
ROOT=O/"adv"
def sh(cwd,*a): return subprocess.run(a,cwd=cwd,capture_output=True,encoding="utf-8").stdout.strip()
def write(d,files):
    for n,t in files.items():
        q=d/n; q.parent.mkdir(parents=True,exist_ok=True); q.write_text(textwrap.dedent(t).lstrip("\n"),encoding="utf-8")
def run(d):
    r=subprocess.run([sys.executable,"-B","main.py"],cwd=d,capture_output=True,encoding="utf-8",env={"PATH":os.environ["PATH"],"PYTHONPATH":str(d),"BROWSER":"true"},timeout=60)
    out=r.stdout.strip().replace("\n"," / ")
    if r.returncode: out+=" !! "+r.stderr.strip().split("\n")[-1]
    return out
def case(name,before,after):
    d=ROOT/name/"x__y"; shutil.rmtree(ROOT/name,ignore_errors=True); d.mkdir(parents=True)
    g=lambda *a: sh(d,"git","-c","user.name=judge","-c","user.email=judge@invalid","-c","commit.gpgsign=false","-c","core.hooksPath=/dev/null",*a)
    g("init","-q"); write(d,before); g("add","-A"); g("commit","-qm","a"); base=g("rev-parse","HEAD"); old=run(d)
    for n in before:
        if n not in after: (d/n).unlink()
    write(d,after); g("add","-A"); g("commit","-qm","b"); head=g("rev-parse","HEAD"); new=run(d)
    e=explained(DrawnPullRequest("x/y",1,base,head,False),ROOT/name)
    print(f"\n## {name}\n  run before: {old}\n  run after:  {new}")
    for s in e.explanation["steps"]:
        print(f"  [{s['judgement']['effect']}] {s['sentence']}\n        because: {s['judgement']['reason']}")
    for m in e.explanation["possible_matches"]: print("  maybe:",m["before"],"->",m["after"])
    from semantic_diff.records import ExplainedPullRequest
    from semantic_diff.change import PythonChange
    ch=PythonChange(DrawnPullRequest("x/y",1,base,head,False).commits(ROOT/name)); code=e.found.replay(ch.base)
    import difflib
    rest=[]
    for p in sorted(code.files.keys()|ch.head.files.keys()):
        a=code.files[p].text if p in code.files else ""; b=ch.head.files[p].text if p in ch.head.files else ""
        rest+=[f"{p}: {l}" for l in difflib.unified_diff(a.split("\n"),b.split("\n"),n=0,lineterm="") if l[:1] in "+-" and l[:3] not in("+++","---") and l[1:].strip()]
    print("  lines left:",len(rest)); [print("     ",l) for l in rest[:12]]
for n,(b,a) in CASES.items():
    if len(sys.argv)>1 and n not in sys.argv[1:]: continue
    case(n,b,a)
