"""
Lists what each fixer would change in a commit and what it leaves, with the reason.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path, PurePosixPath

from cyclopts import App

from basstler.cross_file_rules.command_line import FIXERS
from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.cross_file_rules.rule import HitPlace
from basstler.text_file import TextFile

app = App(help="List what the fixers change and leave.")
"""
The command line.
"""


def line(place: HitPlace, reason: str | None) -> str:
    """
    :param place: A place a fixer looked at.
    :param reason: Why it was left, ``None`` when it was changed.
    :return: Both as a JSON line.
    """
    return json.dumps(
        {
            "file": place.file.as_posix(),
            "line": place.lines.first,
            "name": place.name,
            "left_because": reason,
        }
    )


@app.default
def list_fixes(
    checkout: Path,
    commit: str,
    repository: str,
    *,
    leave_out: tuple[PurePosixPath, ...] = (),
) -> None:
    """
    Write both fixers' plans to :file:`fixes/`.

    :param checkout: The repository.
    :param commit: The commit read.
    :param repository: The name the files are written under.
    :param leave_out: A directory whose code is not the repository's own.
    """
    code = RepositoryCode.at_revision(checkout, commit, leave_out)
    for rule, fixer in FIXERS.items():
        plan = fixer.plan(code)
        lines = [line(place, None) for place in plan.fixed]
        lines += [line(one.place, one.reason) for one in plan.refusals]
        path = Path(__file__).parent / "fixes" / f"{repository}.{rule}.jsonl"
        path.parent.mkdir(exist_ok=True)
        TextFile(path).write("\n".join(lines) + "\n")
        files = {edit.file for edit in plan.edits}
        print(f"{rule}: changes {len(plan.fixed)} places in {len(files)} files")
        for reason, number in Counter(one.reason for one in plan.refusals).items():
            print(f"  leaves {number}: {reason}")


if __name__ == "__main__":
    app()
