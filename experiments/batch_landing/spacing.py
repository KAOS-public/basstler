"""
How often a pull request, taken as ready the moment it was opened, waits for another
one's test run. Conflicts and failures are left out, and every run has the middle length.

Usage, from the repository's root: ``python -m experiments.batch_landing.spacing``
"""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timedelta

from basstler.text_file import TextFile
from experiments.batch_landing.history import HISTORY_FILE
from experiments.batch_landing.replay import RESULT_FILE

OPENED_FILE = HISTORY_FILE.with_name("opened.tsv")
"""
When each merged pull request was opened and merged, as GitHub records it.
"""


def count_batches(*, ready_times: list[datetime], run: timedelta) -> int:
    """
    :return: How many batches form when each takes every pull request ready by its start
        and the next starts once its run has ended.
    """
    waiting = sorted(ready_times)
    batches = 0
    free_at = waiting[0]
    while waiting:
        started_at = max(free_at, waiting[0])
        waiting = [ready for ready in waiting if ready > started_at]
        free_at = started_at + run
        batches += 1
    return batches


def main() -> None:
    """
    Print the spacing and what batches save.
    """
    rows = list(
        csv.DictReader(io.StringIO(TextFile(path=OPENED_FILE).read()), delimiter="\t")
    )
    opened, merged = (
        [datetime.fromisoformat(row[column]) for row in rows]
        for column in ("opened_at", "merged_at")
    )
    run = timedelta(
        minutes=json.loads(TextFile(path=RESULT_FILE).read())["typical_run_minutes"]
    )
    batches = count_batches(ready_times=opened, run=run)
    spacing = (max(merged) - min(merged)) / (len(merged) - 1)
    print(f"one merge per {spacing / timedelta(minutes=1):.0f} minutes")
    print(f"ready when opened: {batches} batches of {len(rows)}")
    print(f"share of one by one: {batches / len(rows):.2f}")


if __name__ == "__main__":
    main()
