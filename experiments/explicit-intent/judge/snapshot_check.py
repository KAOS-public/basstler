"""Is each goal's added function absent from the snapshot, and each known function present?

usage: python3 -I snapshot_check.py <experiment> <folder holding basstler/ and pypdf/ snapshots>
"""

# %% check
import ast
import collections
import json
import pathlib
import re
import sys

root, snap = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
goals = json.loads((root / "goals/counted.json").read_text())
names = {}
for project in ("basstler", "pypdf"):
    names[project] = collections.defaultdict(list)
    for path in (snap / project).rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names[project][node.name].append(str(path.relative_to(snap / project)))


def present(project, place):
    file, name = place.split("::")
    path = snap / project / file
    if not path.exists():
        return False
    nodes = [ast.parse(path.read_text())]
    for part in name.split("."):
        nodes = [n for node in nodes for n in node.body if getattr(n, "name", None) == part]
    return bool(nodes)


for g in goals:
    project, source = g["project"], str(g["from"])
    missing = [r for r in g["reused"] if not present(project, r)]
    if missing:
        print("MISSING KNOWN", g["key"], missing)
    if "::" in source and present(project, source):
        print("source place exists in snapshot", g["key"], source)
    new_name = re.search(r"def (\w+)", g["signature"])[1]
    if new_name in names[project]:
        print("goal function name already in snapshot", g["key"], new_name, names[project][new_name][:2])
