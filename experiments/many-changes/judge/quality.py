"""Size and shape of the 36 final programs (product code only; tests and statement files counted apart)."""
import ast, collections
from pathlib import Path
from statistics import mean
R = Path(__file__).parent / "exp/results/counted"
def product(d): return [f for f in d.rglob("*.py") if not ({"tests", "statements"} & set(f.relative_to(d).parts)) and not f.name.startswith("test_") and f.name != "conftest.py"]
def lines(files): return sum(len(f.read_text().splitlines()) for f in files)
def norm_dups(files, w=5):
    seen = collections.Counter()
    for f in files:
        class N(ast.NodeTransformer):
            def visit_Name(s, n): n.id = "v"; return n
            def visit_Constant(s, n): n.value = 0; return n
        code = [l.strip() for l in ast.unparse(N().visit(ast.parse(f.read_text()))).splitlines() if l.strip() and not l.strip().startswith(('"', "'", "from ", "import "))]
        for i in range(len(code) - w + 1): seen[tuple(code[i:i+w])] += 1
    return sum(c for c in seen.values() if c > 1)
M = {}
for d in sorted(R.iterdir()):
    if not (d / "program").is_dir(): continue
    pr = d / "program"; files = product(pr)
    funcs = []
    for f in files:
        for n in ast.walk(ast.parse(f.read_text())):
            if isinstance(n, (ast.FunctionDef,)): funcs.append(n.end_lineno - n.lineno + 1)
    tests = [f for f in pr.rglob("*.py") if "tests" in f.relative_to(pr).parts or f.name.startswith("test_")]
    st = [f for f in pr.rglob("*") if f.is_file() and ("statements" in f.relative_to(pr).parts or f.name == "statements.md") and "__pycache__" not in f.parts]
    docs = [f for f in pr.rglob("*.md") if f.name not in ("CLAUDE.md", "statements.md") and ".pytest_cache" not in f.parts]
    M[d.name] = dict(files=len(files), loc=lines(files), biggest_file=max(lines([f]) for f in files), longest_fn=max(funcs), functions=len(funcs),
                     fn_over30=sum(x > 30 for x in funcs), dup_renamed=norm_dups(files), tests=lines(tests), statements=lines(st), notes=lines(docs))
for k in next(iter(M.values())):
    print(f"{k:12}", " | ".join(f"{a} {mean(v:=[m[k] for n,m in M.items() if n.split('-')[1]==a]):7.1f} ({min(v)}-{max(v)})" for a in "ANBC"))
