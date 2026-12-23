"""
Check the recorded history adds up: ``check_total.py`` compares the sum of every commit's
changes with the count of every file of the newest commit, line by line.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from basstler.code_rules.debt.record import DebtRecordFile
from basstler.text_file import TextFile

DATA = Path(__file__).resolve().parents[1] / "data"
"""
The directory of the history and of the baseline of its newest commit.
"""

if __name__ == "__main__":
    summed: Counter[tuple[str, str]] = Counter()
    for record in DebtRecordFile(path=DATA / "history.jsonl").read():
        for change in record.count_changes:
            summed[change.rule_name, change.package] += change.change
    counted: Counter[tuple[str, str]] = Counter()
    baseline = TextFile(path=DATA / "baseline-f5622eafe.txt").read()
    for line in baseline.splitlines():
        if line:
            rule_name, package, count = line.split("\t")
            counted[rule_name, package] = int(count)
    print("summed", summed.total(), "counted", counted.total())
    for key in sorted({*summed, *counted}):
        if summed[key] != counted[key]:
            print("differs", key, summed[key], counted[key])
