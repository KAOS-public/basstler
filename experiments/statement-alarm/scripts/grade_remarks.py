"""Grade the remarks of every arm on one case together, shuffled, without telling the grader which arm made them.

usage: grade_remarks.py CASES.json CLONES WORK RUNS_FOLDER GRADES_FOLDER PARALLEL [PASS] (model from GRADER_MODEL)
"""

import concurrent.futures
import json
import os
import pathlib
import random
import shutil
import subprocess
import sys

here = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(here))
from headless_agent import run

cases, clones, work, runs, grades, parallel, *rest = sys.argv[1:]
cases, clones, work, runs, grades = json.load(open(cases)), pathlib.Path(clones), pathlib.Path(work).resolve(), pathlib.Path(runs), pathlib.Path(grades)
pass_name = rest[0] if rest else "first"
grades.mkdir(parents=True, exist_ok=True)
text = {"type": "string"}


def schema(verdict):
    return {"type": "object", "required": ["remarks"], "properties": {"remarks": {"type": "array", "items": {
        "type": "object", "required": ["label", "verdict", "why"], "properties": {"label": text, "verdict": verdict, "why": text}}}}}


def git(project, *arguments):
    return subprocess.run(["git", "-C", clones / project, *arguments], capture_output=True, encoding="utf-8", errors="replace").stdout


def grade(case):
    target = grades / f"{case['key']}-{pass_name}.json"
    if target.exists():
        return case["key"], "kept"
    remarks = []
    for file in sorted(runs.glob(f"{case['key']}-*.json")):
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
        fix = case["fault"]["fix"]
        values |= {"fix_message": case["fault"]["message"], "fix_diff": git(case["project"], "diff", f"{fix}^1", fix)[:40000], "failure": case["fault"]["failure"]}
        prompt, tools, verdict = "grade.md", "", {"type": "boolean"}
    else:
        archive = subprocess.run(["git", "-C", clones / case["project"], "archive", f"{case['change']}^1"], capture_output=True, check=True).stdout
        subprocess.run(["tar", "x", "-C", folder], input=archive, check=True)
        prompt, tools, verdict = "grade-harmless.md", "Read,Grep,Glob", {"enum": ["true", "announced", "false"]}
    outcome = run((here.parent / "prompts" / prompt).read_text().format(**values), folder, os.environ["GRADER_MODEL"], tools=tools, schema=schema(verdict), extra=["--restricted"], timeout=900)
    outcome["key"] = labels
    outcome["kind"] = case["kind"]
    target.write_text(json.dumps(outcome, indent=1).replace(str(folder), "<folder>"))
    shutil.rmtree(folder)
    given = {r["label"] for r in outcome["result"]["structured_output"]["remarks"]}
    return case["key"], "missing", sorted(set(labels) - given), outcome["result"]["total_cost_usd"]


with concurrent.futures.ThreadPoolExecutor(int(parallel)) as pool:
    for future in concurrent.futures.as_completed([pool.submit(grade, c) for c in cases]):
        print(*(("FAILED", repr(future.exception())) if future.exception() else future.result()), flush=True)
