"""Arm D: the program's own answers to every goal, without a model.

usage: run_program_alone.py GOALS.json OUT.json
Each goal is asked three times: with the checks, with the checks ignored, and with the purpose sentence alone.
"""

import copy
import json
import pathlib
import sys
import time

here = pathlib.Path(__file__).parent
sys.path.insert(0, str(here))
from goal_query import question_of
from statement_answers import Statement, StatementProgram

goals, out = json.load(open(sys.argv[1])), pathlib.Path(sys.argv[2])
programs = {}
for project in sorted({g["project"] for g in goals}):
    path = here.parent / "statements" / f"{project}.json"
    stated = json.loads(path.read_text())
    variants = {"checked": stated, "checks ignored": copy.deepcopy(stated), "purpose alone": copy.deepcopy(stated)}
    for one in variants["checks ignored"] + variants["purpose alone"]:
        one["status"] = "unchecked"
        for condition in one["needs"] + one["outcomes"]:
            condition["status"] = "unchecked"
    for one in variants["purpose alone"]:
        one["needs"], one["outcomes"] = [], []
    for name, statements in variants.items():
        programs[project, name] = StatementProgram.of_statements([Statement.read(s) for s in statements])
rows = []
for goal in goals:
    asked, row = question_of(goal), {"goal": goal["key"], "kind": goal.get("kind"), "known": goal["reused"]}
    for name in ("checked", "checks ignored", "purpose alone"):
        started = time.time()
        answers = programs[goal["project"], name].answer(asked["text"], asked["have"], asked["want"], count=15)
        row[name] = {
            "seconds": round(time.time() - started, 2),
            "rank": next((n for n, a in enumerate(answers, 1) if any(c.place in goal["reused"] for c in a.calls)), None),
            "answers": [{"calls": [c.place for c in a.calls], "score": round(a.score, 1)} for a in answers[:5]],
        }
    rows.append(row)
out.write_text(json.dumps(rows, indent=1))
for name in ("checked", "checks ignored", "purpose alone"):
    ranks = [r[name]["rank"] for r in rows if r["known"]]
    print(name, "goals", len(ranks), "first", sum(r == 1 for r in ranks), "in five", sum(bool(r) and r <= 5 for r in ranks), "seconds", round(sum(r[name]["seconds"] for r in rows) / len(rows), 2))
