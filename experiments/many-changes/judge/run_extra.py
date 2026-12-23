import json, subprocess, sys, shutil, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from extra_tests import T
def run(prog, steps):
    d = tempfile.mkdtemp(dir=Path(__file__).parent / "tmp"); shutil.copytree(prog, d, dirs_exist_ok=True)
    text = "".join(json.dumps(cmd) + "\n" for cmd, _ in steps)
    r = subprocess.run([sys.executable, "-B", "main.py"], cwd=d, input=text, capture_output=True, text=True, timeout=20)
    shutil.rmtree(d)
    out = r.stdout.splitlines()
    for i, (cmd, exp) in enumerate(steps):
        got = json.loads(out[i]) if i < len(out) else {"crash": r.stderr[-300:]}
        if got != exp: return {"at": i, "cmd": cmd, "expected": exp, "got": got}
if __name__ == "__main__":
    root = Path(sys.argv[1])
    (Path(__file__).parent / "tmp").mkdir(exist_ok=True)
    res = {}
    if len(sys.argv) > 2:  # a single program: project name
        for n, s in T[sys.argv[2]].items():
            f = run(root, s)
            if f: print(n, json.dumps(f))
        sys.exit()
    for d in sorted(root.iterdir()):
        if not (d / "program").is_dir(): continue
        p = d.name.split("-")[0]
        res[d.name] = {n: f for n, s in T[p].items() if (f := run(d / "program", s))}
        print(d.name, len(T[p]) - len(res[d.name]), "/", len(T[p]), list(res[d.name]), flush=True)
    (Path(__file__).parent / "extra_results.json").write_text(json.dumps(res, indent=1))
