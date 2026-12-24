"""
The command line: ``experiment-rules FOLDER``.
"""

from __future__ import annotations

import sys
from argparse import ArgumentParser
from pathlib import Path
from types import TracebackType

from experiment_rules.checks import AFTER_RUNS, BEFORE_RUNS
from experiment_rules.report import Report


def say_why_it_stopped(
    kind: type[BaseException], error: BaseException, trace: TracebackType | None
) -> None:
    """
    Print an error without the lines of code that led to it.

    :param kind: The type of the error.
    :param error: The error.
    :param trace: Where it was raised.
    """
    print(f"The check could not be made. {kind.__name__}: {error}", file=sys.stderr)


def main() -> None:
    """
    Print the report on a folder; the exit code is 0 only if every checked rule holds.
    """
    parser = ArgumentParser(prog="experiment-rules", description=main.__doc__)
    parser.add_argument("folder", type=Path, help="the experiment's folder")
    parser.add_argument(
        "--plan-only", action="store_true", help="check the plan, before the first run"
    )
    parser.add_argument("--all", action="store_true", help="show every problem")
    arguments = parser.parse_args()
    if not arguments.folder.is_dir():
        parser.error(f"there is no folder {arguments.folder}")
    sys.excepthook = say_why_it_stopped
    report = Report.on_folder(
        folder=arguments.folder,
        checks=BEFORE_RUNS if arguments.plan_only else AFTER_RUNS,
    )
    print(report.to_text(most=None if arguments.all else 12))
    sys.exit(0 if report.holds else 1)


if __name__ == "__main__":
    main()
