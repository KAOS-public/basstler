"""
Runs the frozen tool over pull requests, two at a time, and keeps each page, document,
time and load.

``python measures/run_tool.py <plain|values> <output directory> <workers> <number> ...``
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CONTROL = 516
"""
A tuning pull request with one known *Different* test, run first: its result must say so.
"""

REPOSITORY = Path(__file__).parents[3]
"""
The checkout holding the frozen tool.
"""


def run(way: str, output: Path, number: int) -> dict[str, object]:
    """
    :return: How long the tool took for one pull request, and the load beside it.
    """
    load = os.getloadavg()[0]
    started = time.monotonic()
    done = subprocess.run(
        [
            (REPOSITORY / ".venv/bin/basstler").as_posix(),
            "own-tests",
            str(number),
            *(["--values"] if way == "values" else []),
            *("--output", (output / str(number)).as_posix()),
        ],
        cwd=REPOSITORY,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    record = {
        "pull_request": number,
        "way": way,
        "exit_code": done.returncode,
        "wall_seconds": round(time.monotonic() - started, 1),
        "load_before": round(load, 1),
        "load_after": round(os.getloadavg()[0], 1),
        "error": done.stderr[-3000:] if done.returncode else "",
    }
    print(json.dumps(record), flush=True)
    with (output / "times.jsonl").open("a", encoding="utf-8") as lines:
        lines.write(json.dumps(record) + "\n")
    return record


if __name__ == "__main__":
    way, output, workers, *numbers = sys.argv[1:]
    directory = Path(output).resolve()
    (directory / "control").mkdir(parents=True, exist_ok=True)
    run(way, directory / "control", CONTROL)
    control = json.loads(
        (directory / "control" / f"{CONTROL}.json").read_text(encoding="utf-8")
    )
    labels = [test["label"] for test in control["tests"]]
    if labels.count("Different") != 1:
        sys.exit(f"The control failed: {labels}")
    with ThreadPoolExecutor(max_workers=int(workers)) as pool:
        list(pool.map(lambda number: run(way, directory, int(number)), numbers))
