"""Show each claimed rebuild: the new function at its commit and the existing one at the parent.

usage: python3 -I rebuild_show.py <experiment> <repositories.json>
"""

# %% loading
import ast
import json
import pathlib
import subprocess
import sys

experiment = pathlib.Path(sys.argv[1])
repositories = json.loads(pathlib.Path(sys.argv[2]).read_text())
sample = {p["key"]: p for p in json.loads((experiment / "step2/sample.json").read_text())["pull_requests"]}


def read(project, revision, path):
    shown = subprocess.run(["git", "-C", repositories[project], "show", f"{revision}:{path}"], capture_output=True)
    return shown.stdout.decode("utf-8", "replace") if shown.returncode == 0 else None


def function_source(project, revision, reference):
    path, name = reference.split("::")
    source = read(project, revision, path)
    if source is None:
        return f"<no file {path} at {revision}>"
    scope = ast.parse(source)
    for part in name.split("."):
        found = [n for n in ast.iter_child_nodes(scope) if getattr(n, "name", None) == part]
        if not found:
            return f"<no {name} in {path} at {revision}>"
        scope = found[-1]
    start = min([d.lineno for d in scope.decorator_list] + [scope.lineno])
    return "\n".join(source.splitlines()[start - 1 : scope.end_lineno])


# %% showing
for row in json.loads((experiment / "step2/findings.json").read_text())["findings"]:
    pull = sample[row["pull request"]]
    project, commit = pull["project"], pull["commit"]
    added = next((a["source"] for a in pull["added"] if a["function"] == row["added"]), "<not in sample>")
    print(f"\n{'=' * 100}\n{row['pull request']} {commit[:9]} rebuilt={row['rebuilt']} part={row['part']} passes={len(row['passes'])}")
    print(f"--- added {row['added']}\n{added}")
    print(f"--- existing before {row['existing']}\n{function_source(project, commit + '^1', row['existing'])}")
