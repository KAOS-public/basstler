"""Rerun the hidden tests on every final program (copy), both readings, and compare with record/ and the causes files."""
import json, os, shutil, subprocess, sys, tempfile, itertools
from pathlib import Path
from statistics import mean
B = Path(sys.argv[1]); R = B/"results"
tot = {}
for run in sorted(R.glob("round-*/*")):
    n = run.parent.name[-1]; proj, arm, _ = run.name.split("-")
    with tempfile.TemporaryDirectory() as c:
        shutil.copytree(run/"program", c, dirs_exist_ok=True)
        bundle = tempfile.mkdtemp()
        subprocess.run(["git","clone","-q",str(run/"program.bundle"),bundle+"/c"],check=True)
        d = subprocess.run(["diff","-rq","--exclude=.git",bundle+"/c",str(run/"program")],capture_output=True,text=True).stdout
        shutil.rmtree(bundle)
        if d: print("bundle differs", run.name, d[:300])
        out = {}
        for either, rec in ((False,"step-20-scenarios"),(True,"step-20-either-output")):
            env = dict(os.environ); env.pop("MESSAGE_ON_EITHER_OUTPUT",None)
            if either: env["MESSAGE_ON_EITHER_OUTPUT"]="1"
            r = subprocess.run([sys.executable,str(B/"harness/hidden_tests.py"),str(B/"projects"/proj),c,"20"],capture_output=True,text=True,env=env,check=True)
            rows=[json.loads(l) for l in r.stdout.splitlines()]
            old=[json.loads(l) for l in (run/f"record/{rec}.jsonl").read_text().splitlines()]
            new={x["scenario"] for x in rows if not x["passed"]}; o={x["scenario"] for x in old if not x["passed"]}
            if new!=o: print("verdict differs", run.name, either, sorted(new-o)[:5], sorted(o-new)[:5])
            out[either]=(new,len(rows))
    key = json.loads((R/f"causes/round-{n}/key.json").read_text())
    place = [k for k,v in key.items() if v==run.name][0]; p,l = place.split("/")
    f = R/f"causes/round-{n}/{p}.json"
    causes = json.loads(f.read_text())[l] if f.exists() else []
    listed = [t for x in causes for t in x["tests"]]
    if sorted(listed)!=sorted(out[True][0]): print("causes mismatch", run.name, set(listed)^out[True][0], len(listed)-len(set(listed)))
    print(run.name, "fail", len(out[True][0]), "/", out[True][1], "first", len(out[False][0]), "causes", len(causes), "open", sum(x["open"] for x in causes), sorted(out[True][0])[:0])
