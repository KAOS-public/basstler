"""Draw answers to grade blind: packets without run name or arm, the key kept in a file not read while grading.

usage: python3 -I draw.py <experiment> <snapshots> <packet folder>
The goals whose per-arm grades were already on screen (the five "missed" ones and pypdf-32) are left out of the draw.
"""

# %% draw
import ast
import json
import pathlib
import random
import re
import sys

root, snap, out = (pathlib.Path(a) for a in sys.argv[1:4])
sys.path.append(str(root / "scripts"))
from written_function import written_function

goals = {g["key"]: g for g in json.loads((root / "goals/counted.json").read_text())}
SEEN = {k for k, g in goals.items() if g["kind"] == "missed"} | {"pypdf-32"}
pool = []
for folder in ("several", "single"):
    for path in sorted((root / "runs" / folder).glob("*.json")):
        run = json.loads(path.read_text())
        pool += [(g, f"{folder}/{path.stem}", run["code"]) for g in run["goals"] if g not in SEEN]
drawn = random.Random("judge-2026-12-23").sample(pool, 30)
key = {}
out.mkdir(parents=True, exist_ok=True)


def source(project, place):
    file, name = place.split("::")
    text = (snap / project / file).read_text()
    nodes = [ast.parse(text)]
    for part in name.split("."):
        nodes = [n for node in nodes for n in node.body if getattr(n, "name", None) == part]
    return "\n".join(text.splitlines()[nodes[0].lineno - 1 : nodes[0].end_lineno])


for number, (goal_key, run_name, code) in enumerate(drawn, 1):
    goal = goals[goal_key]
    name = re.search(r"def (\w+)", goal["signature"])[1]
    key[f"{number:02d}"] = {"goal": goal_key, "run": run_name}
    (out / f"{number:02d}.py").write_text(written_function(code, name))
    known = "\n\n".join(f"## KNOWN {p}\n{source(goal['project'], p)}" for p in goal["reused"]) or "## no known function"
    (out / f"{number:02d}.task").write_text(f"{goal_key} ({goal['project']})\n{goal['imports']}\n{goal['signature']}\n\n{goal['goal']}\n\n{known}\n")
(out.parent / "draw-key.json").write_text(json.dumps(key, indent=1))
print(sorted(k["goal"] for k in key.values()))
