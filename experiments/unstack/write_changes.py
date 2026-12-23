"""
Write each change proven to stand on the default branch as ``changes/<number>.patch``.

Usage: ``python write_changes.py CLONE``. ``REPORT.md`` says how to look at one.
"""

from __future__ import annotations

import sys
from pathlib import Path

from cases import RecordedCases
from recorded_answers import RecordedAnswers

from basstler.git.commands import GitCommandRunner

MOST_CHANGES = 10
"""
How many are written at most, the shortest first.
"""


def main() -> None:
    """
    Write them, naming the pull request each is taken from.
    """
    cases = RecordedCases(clone=GitCommandRunner(working_directory=Path(sys.argv[1])))
    directory = Path(__file__).parent / "changes"
    directory.mkdir(exist_ok=True)
    proven = [
        answer
        for answer in RecordedAnswers(cases=cases).answers()
        if answer.proof is not None and answer.proof.proves
    ]
    proven.sort(key=lambda answer: answer.change.own_change.line_count)
    for answer in proven[:MOST_CHANGES]:
        number = answer.change.number
        patch = directory / f"{number}.patch"
        cases.clone.run(
            "show",
            "--binary",
            "--full-index",
            f"--output={patch.as_posix()}",
            f"--format=Taken from pull request #{number}: %s%n",
            answer.partial.commit.object_hash,
        )
        print(patch.name, answer.partial.commit.object_hash)


if __name__ == "__main__":
    main()
