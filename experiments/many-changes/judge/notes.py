import ast
from pathlib import Path
from statistics import mean
R = Path(__file__).parent / "exp/results/counted"
out = {}
for d in sorted(R.iterdir()):
    if not (d/"program").is_dir(): continue
    doc = 0; mod = 0
    for f in (d/"program").rglob("*.py"):
        if {"tests","statements"} & set(f.relative_to(d/"program").parts) or f.name.startswith("test_"): continue
        for n in ast.walk(ast.parse(f.read_text())):
            if isinstance(n,(ast.Module,ast.ClassDef,ast.FunctionDef)):
                s = ast.get_docstring(n)
                if s: doc += len(s.splitlines()); mod += len(s.splitlines()) if isinstance(n,ast.Module) else 0
        doc += sum(l.strip().startswith("#") for l in f.read_text().splitlines())
    first = None
    for s in range(1,22):
        pass
    out[d.name] = (doc, mod)
for a in "ANBC":
    v = {k:x for k,x in out.items() if k.split("-")[1]==a}
    print(a, "docstring+comment lines mean", round(mean(x[0] for x in v.values())), "range", min(x[0] for x in v.values()), max(x[0] for x in v.values()), "module docstrings", round(mean(x[1] for x in v.values())))
print({k:v for k,v in out.items() if "-A-" in k})
