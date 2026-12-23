"""
Sort the recorded pile, write the page and the data, and print what hypotheses H1, H1b
and H1c ask.

Usage: ``python sort_recorded.py CLONE``, where ``CLONE`` holds ``refs/pull/*/head``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from recorded import Recording

from basstler.git.commands import GitCommandRunner
from basstler.github.repository import Repository
from basstler.open_pull_requests.groups import AnswerCount, PileGroup
from basstler.open_pull_requests.report import PileReport
from basstler.open_pull_requests.sorting import PullRequestSorter
from basstler.text_file import TextFile


def summary(report: PileReport) -> str:
    """
    :param report: The sorted pile.
    :return: The numbers of the first three hypotheses.
    """
    pile = report.pile
    lines = []
    for group in pile.groups:
        release = pile.release(group=group)
        lines.append(
            f"{group}: {release.member_count} pull requests, "
            f"{pile.answers_in(group=group)} answers, frees "
            f"{pile.freed_in(group=group):,} lines, {release.next_count} go on at once, "
            f"{release.later_count} later"
        )
    together = [
        one
        for one in pile.pull_requests
        if one.group.answers is not AnswerCount.ONE_EACH
    ]
    count = len(pile.pull_requests)
    waiting = len(pile.members(group=PileGroup.WAITS))
    lines += [
        f"H1: {len(together)} of {count} settled together ({len(together) / count:.0%})",
        f"H1b: {len(together) - waiting} of the {count - waiting} that wait for none "
        f"({(len(together) - waiting) / (count - waiting):.0%})",
        f"H1c: {pile.answer_count} answers",
    ]
    return "\n".join(lines)


def main() -> None:
    """
    Sort the recorded pile and write it down.
    """
    recording = Recording(clone=GitCommandRunner(working_directory=Path(sys.argv[1])))
    report = PileReport(
        repository=Repository(owner="KAOS-public", name="basstler"),
        pile=PullRequestSorter().sort(pile=recording.pile),
        read_at=recording.taken_at,
    )
    here = Path(__file__).parent
    TextFile(path=here / "pile.html").write(text=report.html)
    TextFile(path=here / "data" / "pile.json").write(
        text=json.dumps(report.to_json(), indent=1)
    )
    print(summary(report))


if __name__ == "__main__":
    main()
