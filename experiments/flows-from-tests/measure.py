"""
Compute the reach, the size, the time and the random steps from the kept records.

Usage: python experiments/flows-from-tests/measure.py <records> [<steps file> <choice>]
"""

from __future__ import annotations

import json
import random
import statistics
import sys
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from itertools import product
from pathlib import Path

from draw_pages import FOLDINGS, document_of, read_record

from basstler.flows_from_tests.flows_document import LineView
from basstler.flows_from_tests.folding import PathAndNeighbours
from basstler.text_file import TextFile

SEED = 20261223
"""
What the random draw starts from.
"""

DRAWN_STEPS = 36
"""
How many steps are drawn at random.
"""


@dataclass(frozen=True, kw_only=True)
class DrawnAtRandom:
    """
    One step to check by hand.
    """

    pull_request: int
    """
    Its number.
    """

    commit: str
    """
    The head it was recorded at.
    """

    test: str
    """
    The test whose flow holds it.
    """

    callers: tuple[str, ...]
    """
    The steps above it, the outermost first.
    """

    step_before: str
    """
    The line above it on the same level, empty for the first one.
    """

    step: str
    """
    The file and the name of what is called.
    """

    title: str
    """
    How the page words it.
    """

    called_at_line: int
    """
    The line of the caller it is called at.
    """

    count: int
    """
    How often it is taken there.
    """

    marks: tuple[str, ...]
    """
    What the change did to it.
    """

    is_indirect: bool
    """
    What the page says about it.
    """


def shown_steps(
    lines: tuple[LineView, ...], callers: tuple[str, ...] = ()
) -> Iterator[tuple[tuple[str, ...], str, LineView]]:
    """
    :return: Each step shown at once, with its callers and the line before it.
    """
    before = ""
    for line in lines:
        name = f"{line.path}::{line.code_name}" if line.code_name else line.title
        if not line.is_fold:
            yield callers, before, line
        if line.is_open:
            yield from shown_steps(line.lines, (*callers, name))
        before = name


if __name__ == "__main__":
    records = [read_record(path) for path in sorted(Path(sys.argv[1]).glob("*.pickle"))]
    rows, sizes = [], {}
    for record in records:
        changed = record.observation.change.functions
        surveyed = len(record.observation.reached_names)
        whole = Path(sys.argv[1]) / f"{record.number}.whole.json"
        # Where the whole suites did not run, the survey bounds what any test runs.
        least = most = (
            len(json.loads(TextFile(path=whole).read())["run_by_any_test"])
            if whole.exists()
            else surveyed
        )
        if not whole.exists():
            most = len(changed)
        row = {
            "number": record.number,
            "changed": len(changed),
            "run_by_any_test": least,
            "run_by_any_test_at_most": most,
            "found_by_survey": surveyed,
            "seconds": round(record.seconds),
        }
        for choice, folding in product(record.flows, FOLDINGS):
            document = document_of(record, choice, folding)
            drawn = frozenset().union(
                *(flow.reached(changed=changed) for flow in record.flows[choice])
            )
            row[choice] = len(drawn)
            row[f"{choice} flows"] = len(document.flows)
            row[f"{choice} {type(folding).__name__} lines"] = document.shown_count()
        rows.append(row)
        print(json.dumps(row))
    counted = [row for row in rows if row["changed"]]
    tested = [row for row in counted if row["run_by_any_test"]]
    changed = sum(row["changed"] for row in rows)
    most_unrun = changed - sum(row["run_by_any_test"] for row in rows)
    least_unrun = changed - sum(row["run_by_any_test_at_most"] for row in rows)
    print(f"{len(rows)} records, {len(counted)} counted, {len(tested)} tested")
    print(f"changed functions no test runs: {least_unrun} to {most_unrun} of {changed}")
    print("median seconds", statistics.median(row["seconds"] for row in counted))
    print("slowest", max(row["seconds"] for row in rows))
    for choice in records[0].flows:
        least_met, most_met = (
            sum(row[choice] >= 0.8 * row[bound] for row in tested)
            for bound in ("run_by_any_test_at_most", "run_by_any_test")
        )
        print(
            f"{choice}: {least_met} to {most_met} of {len(tested)} reach 80%", end="; "
        )
        for folding in FOLDINGS:
            key = f"{choice} {type(folding).__name__} lines"
            lines = [row[key] for row in counted]
            print(
                f"{type(folding).__name__} median {statistics.median(lines)} "
                f"most {max(lines)}",
                end="; ",
            )
        print()
    if len(sys.argv) > 2:
        choice = sys.argv[3]
        steps = [
            DrawnAtRandom(
                pull_request=record.number,
                commit=record.head,
                test=flow.test,
                callers=callers,
                step_before=before,
                step=f"{line.path}::{line.code_name}" if line.code_name else line.title,
                title=line.title,
                called_at_line=line.called_at_line,
                count=line.count,
                marks=tuple(line.marks),
                is_indirect=line.is_indirect,
            )
            for record in records
            for flow in document_of(record, choice, PathAndNeighbours()).flows
            for callers, before, line in shown_steps(flow.lines)
        ]
        picked = random.Random(SEED).sample(steps, DRAWN_STEPS)
        TextFile(path=Path(sys.argv[2])).write(
            text=json.dumps([asdict(step) for step in picked], indent=1) + "\n"
        )
        print(f"drew {len(picked)} of {len(steps)} steps shown")
