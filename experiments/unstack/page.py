"""
Write the page ``unstack.html`` for the recorded open pull requests and their proofs.

Usage: ``python page.py CLONE``. The command ``basstler stack stands-alone --page``
writes the same page for those open now.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

from cases import RecordedCases
from recorded_answers import RecordedAnswers

from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile
from basstler.unstack.report import UnstackReport

RECORDED_AT = datetime(2026, 12, 23, 10, 37, tzinfo=UTC)
"""
When ``data/open_pull_requests.json`` was read.
"""


def main() -> None:
    """
    Write the page beside this script.
    """
    cases = RecordedCases(clone=GitCommandRunner(working_directory=Path(sys.argv[1])))
    stacks = cases.open_stacks
    report = UnstackReport(
        repository=stacks.default_branch.repository,
        answers=tuple(RecordedAnswers(cases=cases).answers()),
        target=stacks.default_branch_commit,
        read_at=RECORDED_AT,
    )
    TextFile(path=Path(__file__).with_name("unstack.html")).write(text=report.html)
    print(report.text)


if __name__ == "__main__":
    main()
