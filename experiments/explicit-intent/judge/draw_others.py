"""Draw 15 of the pull requests without a rebuild, print their new functions and likely copies.

usage: python3 -I draw_others.py <experiment> <repositories.json> <output folder>
"""

# %% loading
import ast
import collections
import json
import pathlib
import random
import subprocess
import sys

experiment, output = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[3])
repositories = json.loads(pathlib.Path(sys.argv[2]).read_text())
sample = json.loads((experiment / "step2/sample.json").read_text())["pull_requests"]
rebuilt = set(json.loads((experiment / "step2/findings.json").read_text())["summary"]["pull requests with a rebuild"])
others = sorted(p["key"] for p in sample if p["key"] not in rebuilt)
drawn = sorted(random.Random("judge-rebuilds-2026-12-23").sample(others, 15))
output.mkdir(parents=True, exist_ok=True)


def git(project, *arguments):
    return subprocess.run(["git", "-C", repositories[project], *arguments], capture_output=True).stdout


def lines_of(source):
    return [l.strip() for l in source.splitlines() if len(l.strip()) > 12 and not l.strip().startswith(("#", '"""', ":", "def ", "@", "from ", "import "))]


def names_of(source):
    try:
        tree = ast.parse("if 1:\n" + source)
    except SyntaxError:
        return set()
    return {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}


# %% candidates
for key in drawn:
    pull = next(p for p in sample if p["key"] == key)
    project, parent = pull["project"], pull["commit"] + "^1"
    functions = []
    for path in git(project, "ls-tree", "-r", "--name-only", parent).decode().splitlines():
        if not path.endswith(".py") or "test" in path:
            continue
        source = git(project, "show", f"{parent}:{path}").decode("utf-8", "replace")
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                body = "\n".join(source.splitlines()[node.lineno - 1 : node.end_lineno])
                functions.append((f"{path}::{node.name}", body, set(lines_of(body)), names_of(body)))
    frequency = collections.Counter(n for f in functions for n in f[3])
    text = [f"# {key} {pull['commit'][:9]} {pull['title']}"]
    for added in pull["added"]:
        mine_lines, mine_names = set(lines_of(added["source"])), names_of(added["source"])
        scored = []
        for reference, body, lines, names in functions:
            shared_lines = mine_lines & lines
            shared = mine_names & names
            score = 3 * len(shared_lines) + sum(1 / frequency[n] ** 0.5 for n in shared if frequency[n])
            scored.append((score, len(shared_lines), reference))
        best = sorted(scored, reverse=True)[:4]
        text.append(f"\n## {added['function']}\n{added['source']}\n-- candidates: " + "; ".join(f"{r} (same lines {n}, score {s:.1f})" for s, n, r in best))
    (output / f"{key}.txt").write_text("\n".join(text))
    print(key, len(pull["added"]), "functions", sum(len(a["source"].splitlines()) for a in pull["added"]), "lines")
