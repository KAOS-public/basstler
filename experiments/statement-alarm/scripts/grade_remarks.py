"""Grade the remarks of every arm on one case together, shuffled, without telling the grader which arm made them.

usage: grade_remarks.py CASES.json CLONES WORK RUNS_FOLDER GRADES_FOLDER PARALLEL [PASS] (model from GRADER_MODEL)
"""

import concurrent.futures
import json
import os
import pathlib
import random
import re
import shutil
import subprocess
import sys

here = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(here))
from headless_agent import answered, run

cases, clones, work, runs, grades, parallel, *rest = sys.argv[1:]
cases, clones, work, runs, grades = json.load(open(cases)), pathlib.Path(clones), pathlib.Path(work).resolve(), pathlib.Path(runs), pathlib.Path(grades)
pass_name = rest[0] if rest else "first"
grades.mkdir(parents=True, exist_ok=True)
text = {"type": "string"}
ARMS = os.environ.get("ARMS", "plain,callers").split(",")


def schema(verdict):
    return {"type": "object", "required": ["remarks"], "properties": {"remarks": {"type": "array", "items": {
        "type": "object", "required": ["label", "verdict", "why"], "properties": {"label": text, "verdict": verdict, "why": text}}}}}


def git(project, *arguments):
    return subprocess.run(["git", "-C", clones / project, *arguments], capture_output=True, encoding="utf-8", errors="replace").stdout


def show_repair(project, number, fault):
    """One repair with the tests that tie it to the change."""
    fix, path = fault["fix"], fault["tests"][0].split("::")[0]
    diff = git(project, "diff", f"{fix}^1", fix)
    if len(diff) > 40000:
        diff = f"{diff[:40000]}\n[the rest of the diff is cut off]"
    source, name = git(project, "show", f"{fix}:{path}"), re.sub(r"\[.*", "", fault["tests"][0].split("::")[-1].split(".")[-1])
    found = re.search(rf"^( *)(?:async )?def {re.escape(name)}\b.*?(?=^\1\S(?!.*\) ->)|\Z)", source, re.M | re.S)
    code = found[0][:5000] if found else "(see the diff)"
    return (f"### Repair {number}: message\n\n{fault['message']}\n\n### Repair {number}: the tests that count\n\n" + "\n".join(fault["tests"][:12])
            + f"\n\nThe first of them:\n\n```python\n{code}\n```\n\nHow it failed on the first change:\n\n{fault['failure'][:3000]}\n\n### Repair {number}: diff\n\n```diff\n{diff}\n```")


def grade(case):
    target = grades / f"{case['key']}-{pass_name}.json"
    if target.exists():
        return case["key"], "kept"
    remarks = []
    files = [runs / f"{case['key']}-{arm}.json" for arm in ARMS]
    files = [f for f in files if not f.with_suffix(".none").exists()]
    if missing := [f.name for f in files if not f.exists()]:
        raise FileNotFoundError(f"no valid run yet: {missing}")
    for file in files:
        read = json.loads(file.read_text())
        found = ((read["result"] or {}).get("structured_output") or {}).get("remarks", [])
        remarks += [{"arm": read["arm"], "place": n, **r} for n, r in enumerate(found, 1)]
    if not remarks:
        target.write_text(json.dumps({"result": None, "key": {}}))
        return case["key"], "no remarks"
    random.Random(f"{case['key']}{pass_name}").shuffle(remarks)
    labels = {f"R{n}": r for n, r in enumerate(remarks, 1)}
    shown = "\n\n".join(f"{label}\n- Where: {r['where']}\n- Situation: {r['situation']}\n- Before: {r['before']}\n- After: {r['after']}" for label, r in labels.items())
    values = {"project": case["project"], "message": case["message"], "diff": git(case["project"], "diff", f"{case['change']}^1", case["change"]), "remarks": shown}
    folder = work / "grading" / f"{case['key']}-{pass_name}"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    if case["kind"] == "faulty":
        values["repairs"] = "\n\n".join(show_repair(case["project"], n, fault) for n, fault in enumerate(case["faults"], 1))
        prompt, tools, verdict = "grade.md", "", {"type": "integer", "minimum": 0, "maximum": len(case["faults"])}
    else:
        archive = subprocess.run(["git", "-C", clones / case["project"], "archive", f"{case['change']}^1"], capture_output=True, check=True).stdout
        subprocess.run(["tar", "x", "-C", folder], input=archive, check=True)
        prompt, tools, verdict = "grade-harmless.md", "Read,Grep,Glob", {"enum": ["true", "constructed", "announced", "false"]}
    outcome = run((here.parent / "prompts" / prompt).read_text().format(**values), folder, os.environ["GRADER_MODEL"], tools=tools, schema=schema(verdict), extra=["--restricted"], timeout=900)
    outcome["key"] = labels
    outcome["kind"] = case["kind"]
    given = sorted(r["label"] for r in outcome["result"]["structured_output"]["remarks"]) if answered(outcome) else []
    complete = given == sorted(labels)
    (target if complete else target.with_suffix(".failed")).write_text(json.dumps(outcome, indent=1).replace(str(folder), "<folder>"))
    shutil.rmtree(folder)
    return case["key"], "complete" if complete else "FAILED", (outcome["result"] or {}).get("total_cost_usd")


with concurrent.futures.ThreadPoolExecutor(int(parallel)) as pool:
    for future in concurrent.futures.as_completed([pool.submit(grade, c) for c in cases]):
        print(*(("FAILED", repr(future.exception())) if future.exception() else future.result()), flush=True)
