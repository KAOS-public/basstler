"""Does the snapshot already hold a function like the one each goal was drafted from?

usage: python3 -I whole_copies.py <experiment> <snapshots> <basstler history> <pypdf history>
"""

# %% functions
import ast
import difflib
import json
import pathlib
import subprocess
import sys

root, snap = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
history = {"basstler": sys.argv[3], "pypdf": sys.argv[4]}
BASE = {"basstler": "806aa4de", "pypdf": "1aef6fbb"}


def git(project, *arguments):
    done = subprocess.run(["git", "-C", history[project], *arguments], capture_output=True, encoding="utf-8")
    return done.stdout if done.returncode == 0 else ""


def functions(tree, prefix=""):
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield prefix + node.name, node
        elif isinstance(node, ast.ClassDef):
            yield from functions(node, f"{prefix}{node.name}.")


def lines_of(node):
    body = node.body[1:] if isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) else node.body
    return [line.strip() for statement in body for line in ast.unparse(statement).splitlines()]


def drafted_from(project, place):
    file, name = place.split("::")
    last = name.split(".")[-1]
    commits = git(project, "log", "--all", "--reverse", "--format=%H", f"-Sdef {last}(", f"{BASE[project]}..", "--", file).split()
    for commit in commits + ["origin/main", "HEAD"]:
        text = git(project, "show", f"{commit}:{file}")
        found = dict(functions(ast.parse(text))) if text else {}
        if name in found:
            return found[name]
    return None


# %% comparison
snapshot = {}
for project in history:
    snapshot[project] = []
    for path in (snap / project).rglob("*.py"):
        if "tests" not in path.parts:
            snapshot[project] += [(f"{path.relative_to(snap / project)}::{n}", lines_of(f)) for n, f in functions(ast.parse(path.read_text()))]
for goal in json.loads((root / "goals/counted.json").read_text()):
    node = drafted_from(goal["project"], str(goal["from"]))
    if node is None:
        print(goal["key"], "source not found", goal["from"])
        continue
    mine = lines_of(node)
    scored = []
    for place, other in snapshot[goal["project"]]:
        matcher = difflib.SequenceMatcher(None, mine, other, autojunk=False)
        covered = sum(block.size for block in matcher.get_matching_blocks())
        scored.append((covered / len(mine), matcher.ratio(), place))
    covered, ratio, place = max(scored, key=lambda s: (s[1], s[0]))
    if "--all" in sys.argv or (len(mine) >= 5 and (ratio > 0.45 or covered > 0.6)):
        print(f"{goal['key']:16s} lines {len(mine):3d} covered {covered:.2f} ratio {ratio:.2f} {place}  known={place in goal['reused']}")
