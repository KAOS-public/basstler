"""The rule of CLAUDE.md: no run of 5 or more equal lines stands twice."""

from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN = 5


def test_no_repeated_run_of_lines():
    runs = Counter()
    for path in ROOT.rglob("*.py"):
        lines = [line.strip() for line in path.read_text().splitlines()]
        runs.update(tuple(lines[i : i + RUN]) for i in range(len(lines) - RUN + 1))
    repeated = [run for run, times in runs.items() if times > 1 and any(run)]
    assert repeated == []
