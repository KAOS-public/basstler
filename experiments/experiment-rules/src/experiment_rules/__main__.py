"""
The command line: ``experiment-rules FOLDER``.
"""

from __future__ import annotations

import sys
from argparse import ArgumentParser
from pathlib import Path

from experiment_rules.checks import AFTER_RUNS, BEFORE_RUNS
from experiment_rules.report import Report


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
    report = Report.on_folder(
        folder=arguments.folder,
        checks=BEFORE_RUNS if arguments.plan_only else AFTER_RUNS,
    )
    print(report.to_text(most=None if arguments.all else 12))
    sys.exit(0 if report.holds else 1)


if __name__ == "__main__":
    main()
