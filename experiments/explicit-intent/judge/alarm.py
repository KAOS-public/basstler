"""Redraw the 20 functions of the alarm test and print each change with what noticed it.

usage: python3 -I alarm.py <experiment>
"""

# %% loading
import difflib
import json
import pathlib
import random
import sys

experiment = pathlib.Path(sys.argv[1])
number = 0
for project in ("basstler", "pypdf"):
    statements = json.loads((experiment / f"statements/{project}.json").read_text())
    rows = json.loads((experiment / f"runs/staleness-{project}.json").read_text())
    eligible = [s for s in statements if s["lines"] >= 5 and s["outcomes"] and not any("abstract" in d for d in s["decorators"])]
    picked = random.Random(f"stale{project}").sample(eligible, len(rows))
    print(f"{project}: eligible {len(eligible)}, redrawn picks equal to the run's: {[f'{s['file']}::{s['name']}' for s in picked] == [r['function'] for r in rows]}")

    # %% showing
    for row in rows:
        number += 1
        check, tests = row["false: check noticed"], row["false: tests noticed"]
        results = row["results"]
        statuses = [c["status"] for c in results["unchanged"]["conditions"]]
        print(f"\n{'=' * 90}\n{number:02d} {row['function']}  [{row['status before']}; conditions {statuses}]")
        print(f"sentence: {row['sentence']}")
        print("\n".join(list(difflib.unified_diff(row["source"].splitlines(), row["false_version"].splitlines(), lineterm="", n=2))[2:]))
        print(f"CHECK noticed: {check}")
        if check:
            print("  why:", [(c["status"], c["condition"], c["why"]) for c in results["false"]["conditions"] if c["text"] in check])
        print(f"TESTS noticed: {tests[:3]}{' ...' if len(tests) > 3 else ''} ({len(tests)})")
