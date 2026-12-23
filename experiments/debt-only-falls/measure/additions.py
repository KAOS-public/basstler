"""
Print every held-out addition with its code, the lines the pull request wrote in it, and
where the base already holds the offending line: ``additions.py [<context lines>]``.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from basstler.code_rules.debt.record import DebtRecordFile
from replay import MECHANICAL

DATA = Path(__file__).resolve().parents[1] / "data"
"""
The directory of the held-out records.
"""


def git(*arguments: str) -> str:
    """
    :return: What the git command prints.
    """
    return subprocess.run(
        ["git", *arguments], capture_output=True, encoding="utf-8"
    ).stdout


if __name__ == "__main__":
    context = int(sys.argv[1]) if sys.argv[1:] else 6
    number = 0
    for record in DebtRecordFile(path=DATA / "held-out.jsonl").read():
        if record.pull_request_number == MECHANICAL:
            continue
        for violation in record.added:
            number += 1
            path = violation.path.as_posix()
            source = git("show", f"{record.commit}:{path}").splitlines()
            line = source[violation.line - 1]
            in_base = git("grep", "-nF", line.strip(), record.base, "--", "*.py")
            blame = git(
                "blame", "-s", "-L", f"{violation.line},{violation.line}",
                f"{record.base}..{record.commit}", "--", path,
            )  # fmt: skip
            print(
                f"\n=== {number} #{record.pull_request_number} {violation.rule_name} "
                f"{path}:{violation.line} {violation.qualified_name}\n"
                f"    {violation.description}\n"
                f"    written by this pull request: {not blame.startswith('^')}; "
                f"base holds this line: {[found.split(':')[1] for found in in_base.splitlines()][:3]}"
            )
            start = max(violation.line - 2, 0)
            print("\n".join(source[start : violation.line - 1 + context]))
