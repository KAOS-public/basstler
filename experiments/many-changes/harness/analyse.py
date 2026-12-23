"""Recompute every number of the comparison from the raw records. usage: analyse.py <results folder>  (writes summary.json there)"""

import itertools
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

ARMS, STEPS = "ANBC", 21


def chains(folder):
    """The counted chains: {(project, arm, repeat): [the record of each step]}."""
    found = {}
    for run in sorted(p for p in folder.iterdir() if (p / "record").is_dir()):
        project, arm, repeat = run.name.split("-")
        records = [json.loads(p.read_text()) for p in sorted((run / "record").glob("step-??.json"))]
        for record in records:
            path = run / "record" / f"step-{record['step']:02d}-scenarios.jsonl"
            record["rows"] = [json.loads(line) for line in path.read_text().splitlines()]
        if len(records) == STEPS and repeat.isdigit():
            found[project, arm, repeat] = records
    groups = {(p, r) for p, _, r in found if all((p, a, r) in found for a in ARMS)}
    return {k: v for k, v in found.items() if (k[0], k[2]) in groups}


def failing(record):
    return 100 * mean(not r["passed"] for r in record["rows"])


def fault(row):
    """What the first wrong answer of a scenario is about: the command, and the two results or the fields that differ."""
    wrong = row["first_wrong"]
    expected, found = wrong["expected"], wrong["found"]
    if not isinstance(found, dict) or "ok" not in found:
        return wrong["command"]["do"], "no answer"
    if not (expected["ok"] and found["ok"]):
        return wrong["command"]["do"], expected.get("error", "accepted"), found.get("error", "accepted")
    return wrong["command"]["do"], *sorted(k for k in {*expected, *found} if expected.get(k, "missing") != found.get(k, "missing"))


def faults(record):
    return len({fault(r) for r in record["rows"] if not r["passed"]})


def broken_cells(record):
    """The pairs of a rule and the step from which it can be tried in which at least one scenario fails."""
    return len({(r["rule"], r["since"]) for r in record["rows"] if not r["passed"]})


def broken_later(records):
    """Scenarios that passed at one step and fail at a later one."""
    seen, broken = set(), set()
    for record in records:
        for row in record["rows"]:
            if row["passed"]:
                seen.add(row["scenario"])
            elif row["scenario"] in seen:
                broken.add(row["scenario"])
    return len(broken)


def share(records, kind):
    total = sum(r[f"{kind}_total"] for r in records)
    return 100 * (1 - sum(r[f"{kind}_passed"] for r in records) / total)


def growth(records, field):
    return mean(r[field] for r in records[-5:]) / mean(r[field] for r in records[:5])


def numbers(records):
    last = records[-1]
    return {
        "faults": faults(last), "faults_mean": mean(map(faults, records)), "broken_cells": broken_cells(last), "failing_at_the_end": failing(last), "failing_mean": mean(map(failing, records)),
        "failing_new": share(records, "new"), "failing_carried": share(records, "carried"), "failing_old": share(records, "old"),
        "broken_later": broken_later(records), "steps_without_failure": sum(all(r["passed"] for r in s["rows"]) for s in records),
        "dollars": sum(r["dollars"] + r.get("dollars_of_lost_attempts", 0) for r in records), "minutes": sum(r["seconds"] for r in records) / 60,
        "output_tokens": sum(r["output_tokens"] for r in records), "input_tokens": sum(r["input_tokens"] for r in records),
        "dollar_growth": growth(records, "dollars"), "token_growth": growth(records, "output_tokens"),
        "code_lines_touched": mean(r["code_lines_touched"] for r in records[1:]),
        "lines": last["lines"], "test_lines": last["test_lines"], "duplicated_share": 100 * last["duplicated_share"],
        "largest_complexity": last["largest_complexity"], "complex_functions": last["complex_functions"],
    }


def permutation_p(values, first, second):
    """Two-sided exact p for the mean difference when the arms are exchanged only within a project."""
    projects = sorted({p for p, _, _ in values})
    choices, observed = [], 0
    for project in projects:
        ones = [v for (p, a, _), v in values.items() if p == project and a == first]
        twos = [v for (p, a, _), v in values.items() if p == project and a == second]
        both = ones + twos
        observed += mean(ones) - mean(twos)
        choices.append([mean(both[i] for i in c) - mean(both[i] for i in range(len(both)) if i not in c)
                        for c in itertools.combinations(range(len(both)), len(ones))])
    totals = [sum(c) for c in itertools.product(*choices)]
    return sum(abs(t) >= abs(observed) - 1e-9 for t in totals) / len(totals)


def main():
    folder = Path(sys.argv[1])
    found = chains(folder)
    table = {k: numbers(v) for k, v in found.items()}
    print("chains:", len(found))
    by_arm = defaultdict(dict)
    for measure in next(iter(table.values())):
        cells = []
        for arm in ARMS:
            values = [t[measure] for (p, a, r), t in table.items() if a == arm]
            by_arm[measure][arm] = {"mean": mean(values), "low": min(values), "high": max(values)}
            cells.append(f"{arm} {mean(values):9.2f} ({min(values):.2f} to {max(values):.2f})")
        print(f"{measure:24}", " | ".join(cells))
    comparisons = {}
    for measure in ("faults", "faults_mean", "broken_cells", "failing_at_the_end", "failing_mean", "dollars", "output_tokens", "code_lines_touched", "lines"):
        for first, second in (("C", "B"), ("B", "A"), ("C", "A"), ("N", "A"), ("B", "N")):
            values = {k: t[measure] for k, t in table.items()}
            per_project = {p: round(mean(v for (q, a, _), v in values.items() if (q, a) == (p, first))
                                    - mean(v for (q, a, _), v in values.items() if (q, a) == (p, second)), 3)
                           for p in sorted({p for p, _, _ in values})}
            comparisons[f"{measure} {first}-{second}"] = {"per_project": per_project, "p": permutation_p(values, first, second)}
            print(f"{measure} {first}-{second}", per_project, f"p={comparisons[f'{measure} {first}-{second}']['p']:.4f}")
    steps = {arm: [{"failing": mean(failing(v[i]) for (p, a, r), v in found.items() if a == arm),
                    "low": min(failing(v[i]) for (p, a, r), v in found.items() if a == arm),
                    "high": max(failing(v[i]) for (p, a, r), v in found.items() if a == arm),
                    "dollars": mean(v[i]["dollars"] for (p, a, r), v in found.items() if a == arm)} for i in range(STEPS)] for arm in ARMS}
    (folder / "summary.json").write_text(json.dumps({"chains": {"-".join(k): v for k, v in table.items()}, "arms": by_arm,
                                                     "comparisons": comparisons, "steps": steps}, indent=1))


if __name__ == "__main__":
    main()
