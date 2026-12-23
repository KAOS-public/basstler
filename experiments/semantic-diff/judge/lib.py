import json, os, subprocess, difflib, tempfile, shutil
from pathlib import Path
from sample import Sample
from semantic_diff.records import ExplainedPullRequest
from semantic_diff.change import PythonChange
J=Path(os.environ["J"]); O=Path(os.environ["O"]); X=J/"experiments/semantic-diff"; C=O/"clones"
PRS={p.identifier:p for p in Sample.from_json(json.loads((X/"data/sample.json").read_text())).pull_requests}
_c={}
def load(pid):
    if pid not in _c:
        ch=PythonChange(PRS[pid].commits(C)); ex=ExplainedPullRequest.read_from(X/"data/explanations",pid).found
        st=[ch.base]
        for s in ex.steps: st.append(s.apply(st[-1]))
        _c[pid]=(ch,ex,st)
    return _c[pid]
def repo(pid): return C/PRS[pid].project.replace("/","__")
def git(pid,*a):
    return subprocess.run(["git","-C",str(repo(pid)),*a],capture_output=True,encoding="utf-8",errors="replace").stdout
def texts(code): return {str(p):f.text for p,f in code.files.items()}
def udiff(a,b,n=2):
    out=[]
    for p in sorted(a.keys()|b.keys()):
        x=a.get(p,""); y=b.get(p,"")
        if x!=y: out+=list(difflib.unified_diff(x.split("\n"),y.split("\n"),p,p,n=n,lineterm=""))
    return out
