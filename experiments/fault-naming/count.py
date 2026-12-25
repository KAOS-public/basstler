"""Work out every number from the saved runs and grades, and print them as JSON.

Tells, for each way, the share of faults named, with a range of 95% (Wilson).
"""

import collections
import json
import pathlib

here = pathlib.Path(__file__).parent
runs = {f.parent.name: json.loads(f.read_text()) for f in sorted(here.glob("runs/*/run.json"))}
verdicts, second = collections.defaultdict(dict), collections.defaultdict(dict)
for file in sorted(here.glob("grades/*.json")):
    graded = json.loads(file.read_text())
    given = {r["label"]: r["verdict"] for r in graded["result"]["structured_output"]["remarks"]} if graded["result"] else {}
    keep = verdicts if file.stem.endswith("-first") else second
    for label, remark in graded["key"].items():
        keep[remark["run"]][remark["place"]] = given[label] > 0


def rounded(value):
    return round(value, 4)


def wilson(hits, all_of_them, z=1.96):
    middle, spread = (hits + z * z / 2) / (all_of_them + z * z), z * (hits * (all_of_them - hits) / all_of_them + z * z / 4) ** 0.5 / (all_of_them + z * z)
    return [rounded(middle - spread), rounded(middle + spread)]


ways = ["plain", "plain-several", "effects", "examples", "effects-alone", "examples-alone"]
named, detail = {}, {}
for way in ways:
    mine = {name: run for name, run in runs.items() if run["solution"] == way}
    if not mine:
        named[way] = None
        continue
    hits = sorted(name for name in mine if any(verdicts[name].values()))
    named[way] = rounded(len(hits) / len(mine))
    outcomes = [run["outcome"] for run in mine.values()]
    detail[way] = {
        "runs": len(mine), "named": len(hits), "range": wilson(len(hits), len(mine)), "cases": [mine[name]["case"] for name in hits],
        "named_by_the_first_remark": sum(verdicts[name].get(1, False) for name in mine), "remarks": sum(o["remarks"] for o in outcomes),
        "stopped_at_its_money": sum(o["stopped_at_its_money"] for o in outcomes), "dollars": rounded(sum(run["cost"] or 0 for run in mine.values())),
        "passes_the_gate": len(hits) >= 4 if way.endswith("-alone") else None,
    }
    if way.startswith("effects"):
        detail[way]["lists_that_were_empty"] = sum(o["list_was_empty"] for o in outcomes)
    if way.startswith("examples"):
        detail[way]["ran_on_both_sides"] = sum(o["ran"]["old"] > 0 and o["ran"]["new"] > 0 for o in outcomes)
        detail[way]["ran_nothing"] = sum(o["ran"]["old"] + o["ran"]["new"] == 0 for o in outcomes)
twice = [(name, place) for name in second for place in second[name]]
print(json.dumps({
    "counted_runs": sorted(runs), "named": named, "detail": detail,
    "graded_twice": {"remarks": len(twice), "judged_differently": sum(verdicts[n][p] != second[n][p] for n, p in twice)},
}, indent=1, sort_keys=True))
