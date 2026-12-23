"""Compute every measure of the gate from the raw runs and grades.

usage: analyse.py CASES.json RUNS_FOLDER GRADES_FOLDER [FIRST_N]
"""

import collections
import json
import math
import pathlib
import sys

cases, runs, grades = json.load(open(sys.argv[1])), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
first = int(sys.argv[4]) if len(sys.argv) > 4 else 10**6
ARMS = ("plain", "callers")


def interval(hits, total, z=1.96):
    """The 95% Wilson interval of a share, in percent."""
    share = hits / total
    middle, spread = share + z * z / (2 * total), z * math.sqrt(share * (1 - share) / total + z * z / (4 * total * total))
    return [round(100 * (middle + s * spread) / (1 + z * z / total)) for s in (-1, 1)]


def verdicts(case):
    """Arm, place and verdict of every remark on a case."""
    read = json.loads((grades / f"{case['key']}-first.json").read_text())
    given = (read["result"] or {}).get("structured_output", {}).get("remarks", [])
    return [(read["key"][r["label"]]["arm"], read["key"][r["label"]]["place"], r["verdict"]) for r in given]


faulty = [c for c in cases if c["kind"] == "faulty" and c["order"] <= first]
named = {arm: {c["key"]: min((p for a, p, v in verdicts(c) if a == arm and v), default=0) for c in faulty} for arm in ARMS}
for arm in ARMS:
    hits, total = sum(bool(p) for p in named[arm].values()), len(faulty)
    print(arm, f"names {hits} of {total}, misses {total - hits} = {100 * (total - hits) / total:.0f}%, interval", interval(total - hits, total), "by the first remark alone", sum(p == 1 for p in named[arm].values()))
print("by neither", [k for k in named["plain"] if not named["plain"][k] and not named["callers"][k]])
for project in sorted({c["project"] for c in faulty}):
    own = [c["key"] for c in faulty if c["project"] == project]
    print(" ", project, len(own), {arm: sum(bool(named[arm][k]) for k in own) for arm in ARMS})
harmless = [c for c in cases if c["kind"] == "harmless" and (grades / f"{c['key']}-first.json").exists()]
for arm in ARMS if harmless else ():
    count = collections.Counter(v for c in harmless for a, _, v in verdicts(c) if a == arm)
    print(arm, "remarks on", len(harmless), "harmless changes:", dict(count))
costs = [json.loads(f.read_text())["result"]["total_cost_usd"] for folder in (runs, grades) for f in folder.glob("*.json") if json.loads(f.read_text())["result"]]
print("dollars", round(sum(costs), 2))
