"""Print the results of the first step from runs/. usage: python3 count.py"""

import json
from collections import Counter
from pathlib import Path

LIMITS = {"broken rules in all stored runs": 6, "programs with a broken rule": 3}


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def main():
    runs = {p.parent.name: json.loads(p.read_text()) for p in sorted(Path("runs").glob("*/run.json"))}
    counted = {name: run for name, run in runs.items() if run["outcome"].get("finished")}
    each = {}
    for name, run in counted.items():
        verdicts, steps = rows(Path("runs") / name / "verdicts.jsonl"), rows(Path("runs") / name / "steps.jsonl")
        broken = {v["rule"]: v["sort"] for v in verdicts if not v["passed"]}
        each[name] = {"broken_rules": sorted(broken), "sorts": dict(sorted(Counter(broken.values()).items())), "failing_tests": sum(not v["passed"] for v in verdicts),
                      "tests": len(verdicts), "requests": len(steps), "dollars": round(run["cost"], 2), "lines_of_code": steps[-1]["lines"]}
        if run["solution"] == "stored-checked":
            looks = [s["looks"] for s in steps]
            each[name]["checks"] = {"at_the_end": steps[-1]["writer"]["checks"], "dollars_of_the_writer": round(sum(s["writer"]["dollars"] or 0 for s in steps), 2),
                                    "requests_with_a_failing_check": sum(bool(k and k[0]["broken"]) for k in looks),
                                    "kept_with_a_failing_check": sum(bool(k and k[-1]["broken"]) for k in looks)}
    numbers = {way: [len(e["broken_rules"]) for name, e in each.items() if counted[name]["solution"] == way] for way in ("stored", "stored-checked")}
    stored = numbers["stored"]
    print(json.dumps({
        "counted_runs": sorted(counted),
        "broken_rules": {way: sum(found) / len(found) if found else None for way, found in numbers.items()},
        "stored_total": sum(stored), "stored_programs_with_a_broken_rule": sum(n > 0 for n in stored),
        "room": sum(stored) >= LIMITS["broken rules in all stored runs"] and sum(n > 0 for n in stored) >= LIMITS["programs with a broken rule"],
        "dollars": round(sum(run["cost"] for run in runs.values()), 2), "runs": each}, indent=1))


if __name__ == "__main__":
    main()
