"""How far the grades can be trusted: agreement of two passes, and a count of called names that needs no judge.

usage: check_grades.py GOALS.json GRADES_FOLDER OUT.json RUNS_FOLDER ...
"""

import ast
import collections
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from written_function import written_function

goals, grades, out, folders = {g["key"]: g for g in json.load(open(sys.argv[1]))}, pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), sys.argv[4:]


def verdicts(file):
    read = json.loads(file.read_text())
    return {run: v for v in read["result"]["structured_output"]["versions"] for run in read["key"][v["letter"].strip("# ")]}


agreement, differing = collections.Counter(), []
for file in sorted(grades.glob("*-second.json")):
    key, second = file.stem.removesuffix("-second"), verdicts(file)
    first = verdicts(grades / f"{key}-first.json")
    for run in first:
        agreement["versions"] += 1
        for what, value in (("reuse", lambda v: v["reuse"]), ("correct", lambda v: v["correct"]), ("wrong reuse", lambda v: bool(v["wrong_reuse"])), ("duplicated", lambda v: bool(v["duplicated"]))):
            same = value(first[run]) == value(second[run])
            agreement[f"same {what}"] += same
            if not same:
                differing.append([key, run, what, value(first[run]), value(second[run])])
called = {}
for folder in folders:
    counts = collections.defaultdict(list)
    for file in sorted(pathlib.Path(folder).glob("*.json")):
        run = json.loads(file.read_text())
        for key in run["goals"]:
            if goals[key]["new"]:
                continue
            code = written_function(run["code"], re.search(r"def (\w+)", goals[key]["signature"])[1])
            names = {getattr(n.func, "attr", getattr(n.func, "id", None)) for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Call)} | {n.attr for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Attribute)}
            known = [k.split("::")[1].split(".")[-1] for k in goals[key]["reused"]]
            counts[run["arm"]].append(sum(k in names for k in known) / len(known))
    called[pathlib.Path(folder).name] = {arm: round(sum(c) / len(c), 3) for arm, c in sorted(counts.items())}
report = {"agreement of two passes": dict(agreement), "where they differ": differing, "share of the known functions called by name": called}
out.write_text(json.dumps(report, indent=1))
print(json.dumps(report, indent=1))
