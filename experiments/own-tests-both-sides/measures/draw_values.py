"""
Draws the lines of Values that are checked by hand: ``python measures/draw_values.py``.

Each line names the test files of its pull request that spell the function's class and name,
or else either, or else all of them, for ``plain_calls.py``.
"""

from __future__ import annotations

import json
import random
import subprocess
from pathlib import Path

RESULTS = Path(__file__).parents[1] / "results"
SEED = 20261226
DRAWN = 20

order = json.loads((RESULTS.parent / "held-out.json").read_text(encoding="utf-8"))
lines = []
for number in order["order"]:
    page = RESULTS / "values" / f"{number}.json"
    if not page.is_file():
        continue
    comparison = json.loads(page.read_text(encoding="utf-8"))
    tests = sorted({test["test"].split("::")[0] for test in comparison["tests"]})
    lines += [
        {"pull_request": number, "tests": tests, **line}
        for line in comparison["values"]
    ]


def naming_tests(line: dict) -> list[str]:
    """
    :return: The test files to run to see the function of *line* called.
    """
    commit = order["merge_commits"][str(line["pull_request"])]
    words = line["function"].split(".")[:: len(line["function"].split(".")) - 1 or 1]
    found = [
        {
            test
            for test in line["tests"]
            if word
            in subprocess.run(
                ["git", "show", f"{commit}:{test}"],
                capture_output=True,
                encoding="utf-8",
                check=True,
            ).stdout
        }
        for word in words
    ]
    chosen = set.intersection(*found) or set.union(*found) or set(line["tests"])
    return sorted(chosen)


drawn = random.Random(SEED).sample(lines, DRAWN)
drawn = [{**line, "tests": naming_tests(line)} for line in drawn]
(RESULTS / "values-lines.json").write_text(
    json.dumps(drawn, indent=1) + "\n", encoding="utf-8"
)
print(len(lines), "lines,", len(drawn), "drawn")
