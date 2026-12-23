"""Every mismatch (not only the first) of the failing extra tests, with the two known answer shapes of A/C forgiven."""
import json, subprocess, sys, shutil, tempfile
from pathlib import Path
HERE = Path(__file__).parent; sys.path.insert(0, str(HERE))
from extra_tests import T
def norm(g):
    if isinstance(g, dict):
        if isinstance(g.get("before"), dict) and list(g["before"])==["minutes"]: g = {**g, "before": g["before"]["minutes"]}
        if "items" in g: g = {**g, "items": [{k: i[k] for k in ("item","title","state","priority")} for i in g["items"]]}
    return g
res = json.load(open(HERE/"extra_results.json"))
for run, fails in res.items():
    for name in fails:
        steps = T[run.split("-")[0]][name]
        d = tempfile.mkdtemp(dir=HERE/"tmp"); shutil.copytree(HERE/"exp/results/counted"/run/"program", d, dirs_exist_ok=True)
        r = subprocess.run([sys.executable,"-B","main.py"],cwd=d,input="".join(json.dumps(c)+"\n" for c,_ in steps),capture_output=True,text=True,timeout=20); shutil.rmtree(d)
        bad = [(i, c["do"], e, norm(json.loads(o))) for i,((c,e),o) in enumerate(zip(steps, r.stdout.splitlines())) if norm(json.loads(o))!=e]
        print(run, name, "clean after forgiving" if not bad else [(i,d_,json.dumps(o)[:80]) for i,d_,e,o in bad[:4]])
