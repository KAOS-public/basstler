"""Grade all remarks of all ways on one faulty change together, mixed, without telling the grader which way made them.

usage: grade_remarks.py CASES.json CLONES WORK RUNS_FOLDER[,MORE] GRADES_FOLDER WAYS REPEAT PARALLEL PASS [KEY...] (model from GRADER_MODEL)

GRADE_TEXT names another text for the grader. With control/grade.md it also says which remarks fit only the repair's message.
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
from money import paid

cases, clones, work, runs, grades, ways, repeat, parallel, pass_name, *keys = sys.argv[1:]
cases, clones, work, runs, grades = json.load(open(cases)), pathlib.Path(clones), pathlib.Path(work).resolve(), [pathlib.Path(r) for r in runs.split(",")], pathlib.Path(grades)
grades.mkdir(parents=True, exist_ok=True)
text = {"type": "string"}
grade_text, most = os.environ.get("GRADE_TEXT", "prompts/grade.md"), float(os.environ.get("GRADE_MOST", "0.9"))
message_too = grade_text == "control/grade.md"


def schema(faults):
    """A verdict for each remark: the number of the repair whose fault it names, or 0."""
    verdict = {"type": "integer", "minimum": 0, "maximum": faults}
    also = {"message_only": verdict} if message_too else {}
    return {"type": "object", "required": ["remarks"], "properties": {"remarks": {"type": "array", "items": {
        "type": "object", "required": ["label", "verdict", *also, "why"], "properties": {"label": text, "verdict": verdict, **also, "why": text}}}}}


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
    target = grades / f"{case['key']}-{repeat}-{pass_name}.json"
    if target.exists():
        return case["key"], "kept"
    remarks = []
    for way in ways.split(","):
        folder = next(r / f"{way}-{case['key']}-{repeat}" for r in runs if (r / f"{way}-{case['key']}-{repeat}").exists())
        found = ((json.loads((folder / "answer.json").read_text())["result"] or {}).get("structured_output") or {}).get("remarks", [])
        remarks += [{"run": folder.name, "place": n, **r} for n, r in enumerate(found, 1)]
    if not remarks:
        target.write_text(json.dumps({"result": None, "key": {}}) + "\n")
        return case["key"], "no remarks"
    random.Random(f"{case['key']}{pass_name}").shuffle(remarks)
    labels = {f"R{n}": r for n, r in enumerate(remarks, 1)}
    shown = "\n\n".join(f"{label}\n- Where: {r['where']}\n- Situation: {r['situation']}\n- Before: {r['before']}\n- After: {r['after']}" for label, r in labels.items())
    prompt = (here.parent / grade_text).read_text().format(
        project=case["project"], message=case["message"], diff=git(case["project"], "diff", f"{case['change']}^1", case["change"]), remarks=shown,
        repairs="\n\n".join(show_repair(case["project"], n, fault) for n, fault in enumerate(case["faults"], 1)))
    folder = work / "grading" / f"{case['key']}-{repeat}-{pass_name}"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    outcome = paid(f"{grades.name}/{target.stem}", most + 0.1, lambda: run(prompt, folder, os.environ["GRADER_MODEL"], tools="", schema=schema(len(case["faults"])), extra=["--restricted"], most=most))
    given = sorted(r["label"] for r in outcome["result"]["structured_output"]["remarks"]) if answered(outcome) else []
    complete = given == sorted(labels)
    (target if complete else target.with_suffix(".failed")).write_text(json.dumps(outcome | {"key": labels}, indent=1).replace(str(folder), "<folder>") + "\n")
    shutil.rmtree(folder)
    return case["key"], "complete" if complete else "FAILED", (outcome["result"] or {}).get("total_cost_usd")


with concurrent.futures.ThreadPoolExecutor(int(parallel)) as pool:
    for future in concurrent.futures.as_completed([pool.submit(grade, c) for c in cases if not keys or c["key"] in keys]):
        print(*(("FAILED", repr(future.exception())) if future.exception() else future.result()), flush=True)
