"""
Compares each rule written in ordinary Python with the same rule as an EQL query.
"""

from __future__ import annotations

import inspect
import os
import statistics
import time
from collections.abc import Callable
from pathlib import Path, PurePosixPath

from cyclopts import App

from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.cross_file_rules.rules import CROSS_FILE_RULES

app = App(help="Compare the rules in Python with the rules as queries.")
"""
The command line.
"""


def processor_seconds(run: Callable[[], object], repeats: int) -> float:
    """
    :param run: Something to run.
    :param repeats: How often.
    :return: The median of the processor time it takes, which other programs on the
        machine change less than the time on the clock.
    """
    taken = []
    for _ in range(repeats):
        start = time.process_time()
        run()
        taken.append(time.process_time() - start)
    return statistics.median(taken)


@app.default
def compare(
    checkout: Path,
    commit: str,
    *,
    leave_out: tuple[PurePosixPath, ...] = (),
    repeats: int = 5,
) -> None:
    """
    Print for each rule the lines and the processor time of both forms.

    :param checkout: The repository.
    :param commit: The commit read.
    :param leave_out: A directory whose code is not the repository's own.
    :param repeats: How often each is timed.
    """
    code = RepositoryCode.at_revision(checkout, commit, leave_out)
    print("load", os.getloadavg())
    for name, rule in CROSS_FILE_RULES.items():
        records = rule.records(code)
        forms = (rule.found_in_python, rule.found_by_query)
        found = [{str(rule.hit(one).places) for one in form(records)} for form in forms]
        lines = [len(inspect.getsource(form).splitlines()) for form in forms]
        if name == "positional-call":
            lines[0] += len(inspect.getsource(rule.hides_a_meaning).splitlines()) - 5
        seconds = [
            processor_seconds(lambda form=form: form(records), repeats)
            for form in forms
        ]
        print(
            f"{name:16} records {len(records):5}  same {found[0] == found[1]}  "
            f"lines {lines[0]} / {lines[1]}  "
            f"seconds {seconds[0]:.4f} / {seconds[1]:.3f}  "
            f"query is {seconds[1] / seconds[0]:.0f} times slower"
        )


if __name__ == "__main__":
    app()
