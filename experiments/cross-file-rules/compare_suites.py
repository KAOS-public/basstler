"""
Says which tests ended differently in two runs of every suite, such as before and after
a fixer.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import cyclopts

from basstler.text_file import TextFile

# %% what one run says


class Outcome(StrEnum):
    """
    How pytest says a test ended.
    """

    PASSED = "PASSED"
    FAILED = "FAILED"
    ERROR = "ERROR"


@dataclass(frozen=True)
class SuiteRun:
    """
    What one suite's run printed.
    """

    output: Path
    """
    The file holding what pytest printed, with one line for each test.
    """

    checkout: Path
    """
    The checkout it ran in, whose path some tests carry in their names.
    """

    def outcomes(self) -> set[tuple[str, str]]:
        """
        :return: How each test ended, beside the test.
        """
        printed = (
            TextFile(self.output).read().replace(self.checkout.resolve().as_posix(), "")
        )
        ended = set()
        for line in printed.splitlines():
            outcome, _, rest = line.partition(" ")
            test = rest.partition(" - ")[0]
            if outcome in set(Outcome) and "::" in test and not rest.startswith(" "):
                ended.add((outcome, test))
        return ended


# %% the command


def main(
    before: Path, before_checkout: Path, after: Path, after_checkout: Path
) -> None:
    """
    Prints, for each suite of the later run, its counts in both and what changed.

    :param before: The folder of the earlier run, one text file for each suite.
    :param before_checkout: The checkout the earlier run read.
    :param after: The folder of the later run.
    :param after_checkout: The checkout the later run read.
    """
    for line in TextFile(after / "summary.txt").read().splitlines():
        output = after / f"{line.split()[0]}.txt"
        earlier_output = before / output.name
        if not output.exists() or not earlier_output.exists():
            print(output.stem, "was not run both times")
            continue
        earlier = SuiteRun(earlier_output, before_checkout).outcomes()
        later = SuiteRun(output, after_checkout).outcomes()
        print(
            output.stem,
            dict(sorted(Counter(outcome for outcome, _ in earlier).items())),
            dict(sorted(Counter(outcome for outcome, _ in later).items())),
            f"changed: {len(earlier ^ later)}",
        )
        for outcome, test in sorted(earlier ^ later):
            print("  ", outcome, test)


if __name__ == "__main__":
    cyclopts.run(main)
