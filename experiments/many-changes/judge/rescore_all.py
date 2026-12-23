import json, sys, subprocess
from pathlib import Path
E = Path(__file__).parent / "exp"
sys.path.insert(0, str(E / "harness")); sys.dont_write_bytecode = True
from scenarios import Project, check
out = {}
for run in sorted((E / "results/counted").iterdir()):
    if not (run / "program").is_dir(): continue
    p = run.name.split("-")[0]
    now = check(Project(E / "projects" / p), run / "program", 21)
    rec = [json.loads(l) for l in (run / "record/step-21-scenarios.jsonl").read_text().splitlines()]
    a = {r["scenario"] for r in now if not r["passed"]}; b = {r["scenario"] for r in rec if not r["passed"]}
    out[run.name] = [r for r in now if not r["passed"]]
    if a != b: print("DIFF", run.name, len(a), len(b), flush=True)
json.dump(out, open(Path(__file__).parent / "rescored.json", "w"))
print("done", len(out))
