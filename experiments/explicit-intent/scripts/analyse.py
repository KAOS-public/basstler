"""Recompute every number of the comparison from the raw runs and grades.

usage: analyse.py GOALS.json GRADES_FOLDER OUT.json RUNS_FOLDER ...
"""

import json
import pathlib
import random
import statistics
import sys

goals = {g["key"]: g for g in json.load(open(sys.argv[1]))}
grades, out, folders = pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), [pathlib.Path(f) for f in sys.argv[4:]]
verdicts = {}
for file in grades.glob("*-first.json"):
    read, goal = json.loads(file.read_text()), file.stem.removesuffix("-first")
    for version in read["result"]["structured_output"]["versions"]:
        for run in read["key"].get(version["letter"].strip("# "), []):
            verdicts[goal, run] = version
    for run in read["not written"]:
        verdicts[goal, run] = {"reuse": "not written", "wrong_reuse": [], "duplicated": [], "correct": False}
mean = lambda values: statistics.mean(values) if values else 0.0
MEASURES = {
    "right reuse": lambda v: v["reuse"] == "right",
    "right or part reuse": lambda v: v["reuse"] in ("right", "part"),
    "wrong reuse": lambda v: bool(v["wrong_reuse"]),
    "duplicated": lambda v: bool(v["duplicated"]),
    "duplicated lines": lambda v: sum(d["lines"] for d in v["duplicated"]),
    "correct": lambda v: v["correct"],
}


def interval(differences, clusters):
    """95% interval of the mean difference, drawing whole tasks again 10,000 times."""
    drawing, groups = random.Random(1), {}
    for goal, value in differences.items():
        groups.setdefault(clusters[goal], []).append(value)
    groups, means = list(groups.values()), []
    for _ in range(10000):
        drawn = [v for g in drawing.choices(groups, k=len(groups)) for v in g]
        means.append(mean(drawn))
    means.sort()
    return [round(means[250], 3), round(means[9749], 3)]


report = {}
for folder in folders:
    runs = [json.loads(f.read_text()) | {"name": f"{folder.name}/{f.stem}"} for f in sorted(folder.glob("*.json"))]
    clusters = {g: r["task"] for r in runs for g in r["goals"]}
    here = report[folder.name] = {"tasks": len({r["task"] for r in runs}), "goals": len(clusters)}
    for kind, chosen in {"reuse goals": lambda g: not g["new"], "goals nothing achieves": lambda g: g["new"]}.items():
        table = here[kind] = {"goals": sum(chosen(goals[g]) for g in clusters)}
        for measure, value in MEASURES.items():
            if kind != "reuse goals" and "right" in measure:
                continue
            per_arm = {}
            for run in runs:
                for goal in run["goals"]:
                    if chosen(goals[goal]):
                        per_arm.setdefault(run["arm"], {}).setdefault(goal, []).append(float(value(verdicts[goal, run["name"]])))
            per_arm = {arm: {g: mean(v) for g, v in by_goal.items()} for arm, by_goal in sorted(per_arm.items())}
            row = table[measure] = {arm: round(mean(list(v.values())), 3) for arm, v in per_arm.items()}
            for one, other in (("c", "a"), ("c", "b"), ("b", "a")):
                if one in per_arm and other in per_arm:
                    differences = {g: per_arm[one][g] - per_arm[other][g] for g in per_arm[one]}
                    row[f"{one} minus {other}"] = [round(mean(list(differences.values())), 3), *interval(differences, clusters)]
    costs = here["per task"] = {}
    for arm in sorted({r["arm"] for r in runs}):
        own = [r for r in runs if r["arm"] == arm]
        usage = lambda r: r["result"]["usage"]
        costs[arm] = {
            "runs": len(own), "seconds": round(mean([r["seconds"] for r in own]), 1),
            "dollars": round(mean([r["result"]["total_cost_usd"] for r in own]), 3),
            "tokens read": round(mean([usage(r)["input_tokens"] + usage(r)["cache_creation_input_tokens"] + usage(r)["cache_read_input_tokens"] for r in own])),
            "tokens written": round(mean([usage(r)["output_tokens"] for r in own])),
            "steps": round(mean([len(r["steps"]) for r in own]), 1),
            "used its help": round(mean([float(bool(r["asked"]) if arm == "c" else any("STATEMENTS" in json.dumps(s["input"]) for s in r["steps"])) for r in own]), 2),
        }
out.write_text(json.dumps(report, indent=1))
print(json.dumps(report, indent=1))
