"""Count the faults each way names in the control, strictly and loosely, from the saved gradings, and print them as JSON."""

import collections
import json
import pathlib

here = pathlib.Path(__file__).parent
cases = [c["key"] for c in json.loads((here.parent / "missed.json").read_text())]
WAYS = ["plain", "effects-alone", "examples-alone"]


def marks(file):
    """The strict and the loose mark of each remark in one grading."""
    graded = json.loads(file.read_text())
    given = {r["label"]: r for r in graded["result"]["structured_output"]["remarks"]} if graded["result"] else {}
    return {(r["run"], r["place"]): (given[label]["verdict"] > 0, given[label]["verdict"] > 0 or given[label]["message_only"] > 0) for label, r in graded["key"].items()}


def wilson(hits, all_of_them, z=1.96):
    middle, spread = (hits + z * z / 2) / (all_of_them + z * z), z * (hits * (all_of_them - hits) / all_of_them + z * z / 4) ** 0.5 / (all_of_them + z * z)
    return [round(middle - spread, 3), round(middle + spread, 3)]


named = {kind: {way: [] for way in WAYS} for kind in ("strict", "loose")}
twice, differing, unsettled, remarks = 0, [], [], collections.Counter()
for case in cases:
    passes = [marks(f) for p in ("first", "second", "third") if (f := here / "grades" / f"{case}-1-{p}.json").exists()]
    for run, place in passes[0]:
        way = run.removesuffix(f"-{case}-1")
        remarks[way] += 1
        for at, kind in enumerate(("strict", "loose")):
            votes = [p[run, place][at] for p in passes]
            differs = len(votes) > 1 and votes[0] != votes[1]
            if differs:
                (differing if len(votes) == 3 else unsettled).append([run, place, kind])
            if (votes[2] if differs and len(votes) == 3 else votes[0]) and case not in named[kind][way]:
                named[kind][way].append(case)
    twice += len(passes[0]) if len(passes) > 1 else 0
needs_second = [c for c in cases if (f := here / "grades" / f"{c}-1-first.json").exists() and any(l for _, l in marks(f).values())]
costs = [json.loads(line) for line in (here / "money.jsonl").read_text().splitlines()]
print(json.dumps({
    "named": {kind: {way: {"faults": len(found), "range": wilson(len(found), len(cases)), "cases": found} for way, found in ways.items()} for kind, ways in named.items()},
    "remarks": dict(remarks), "remarks_graded_twice": twice, "settled_by_a_third_grading": differing, "differing_but_not_settled": unsettled,
    "needs_second": needs_second, "dollars": {kind: round(sum(c["dollars"] for c in costs if c["what"].startswith(kind)), 4) for kind in ("runs", "grades")},
}, indent=1))
