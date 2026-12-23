"""Run all of basstler's tests on each change that only its own distribution's tests had missed.

usage: <basstler environment python> alarm_all_tests.py <experiment> <copy of the basstler snapshot with its environment> [function ...]

Functions named are left out, as already run.
"""

# %% loading
import json
import os
import pathlib
import subprocess
import sys

experiment, snapshot = (pathlib.Path(a) for a in sys.argv[1:3])
statements = {f"{s['file']}::{s['name']}": s for s in json.loads((experiment / "statements/basstler.json").read_text())}


def failures():
    environment = {k: v for k, v in os.environ.items() if not k.startswith(("BASSTLER_", "CLAUDE"))}
    done = subprocess.run([sys.executable, "-m", "pytest", "-n", "4", "-q", "-p", "no:cacheprovider"], cwd=snapshot, env=environment, capture_output=True, encoding="utf-8")
    return {line.split(" - ")[0] for line in done.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))}, done.stdout.strip().splitlines()[-1]


# %% comparing
baseline, summary = failures()
print("unchanged:", summary, flush=True)
for row in json.loads((experiment / "runs/staleness-basstler.json").read_text()):
    if row["false: tests noticed"] or row["function"].split("::")[-1] in sys.argv[3:]:
        continue
    one = statements[row["function"]]
    file = snapshot / one["file"]
    original = file.read_text()
    lines = original.splitlines()
    lines[one["line"] - 1 : one["line"] - 1 + one["lines"]] = row["false_version"].strip("\n").splitlines()
    file.write_text("\n".join(lines) + "\n")
    failed, summary = failures()
    file.write_text(original)
    print(row["function"].split("::")[-1], "newly failing:", sorted(failed - baseline)[:6], len(failed - baseline), "|", summary, flush=True)
