"""
Puts breaks judged "noticed" in place and runs the tests a judge named, with plain pytest,
without the break and with it.

Usage: python experiments/claims-from-runs/check_noticed.py <claims and tests> <output>
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from itertools import groupby
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.git.worktree import ScratchWorktree
from basstler.text_file import TextFile

from sample import EXPERIMENT, REPOSITORY


def edit_of(*, claim: dict) -> dict:
    """
    :return: The break of the results a claim was drawn from.
    """
    name = f"results/{claim['group']}/{claim['number']}-both.json"
    document = json.loads(TextFile(path=EXPERIMENT / name).read())
    return next(
        one
        for function in document["functions"]
        for one in function["breaks"]
        if (one["path"], one["line"], one["diff"])
        == (claim["path"], claim["line"], claim["diff"])
    )


def broken(*, text: str, edit: dict) -> str:
    """
    :return: *text* with the edit made at the occurrence that starts nearest its line.
    """
    original, starts, start = edit["original"], [], text.find(edit["original"])
    while start >= 0:
        starts.append(start)
        start = text.find(original, start + 1)
    place = min(
        starts, key=lambda one: abs(text.count("\n", 0, one) + 1 - edit["line"])
    )
    return text[:place] + edit["replacement"] + text[place + len(original) :]


def ending_of(*, root: Path, tests: list[str]) -> str:
    """
    :return: The last lines of plain pytest running *tests* in the copy at *root*.
    """
    environment = {
        name: value for name, value in os.environ.items() if name != "VIRTUAL_ENV"
    }
    run = subprocess.run(
        ["uv", "run", "--no-sync", "python", "-m", "pytest", "-q", "--tb=line", *tests],
        cwd=root,
        check=False,
        capture_output=True,
        encoding="utf-8",
        env=environment,
    )
    return "\n".join(run.stdout.splitlines()[-4:])


def main() -> None:
    """
    Check every claim, one copy of the repository for each head.
    """
    claims = json.loads(TextFile(path=Path(sys.argv[1])).read())
    git, rows = GitCommandRunner(working_directory=REPOSITORY), []
    for head, of_head in groupby(claims, key=lambda one: one["head"]):
        with ScratchWorktree.added_to(git=git) as copy:
            root = copy.working_directory
            copy.run("checkout", "--quiet", "--detach", head)
            subprocess.run(
                ["uv", "sync", "--quiet", "--all-packages"], cwd=root, check=True
            )
            for claim in of_head:
                source = TextFile(path=root / claim["path"])
                right = source.read()
                rows.append(
                    {
                        "number": claim["number"],
                        "path": claim["path"],
                        "function": claim["function"],
                        "line": claim["line"],
                        "kind": claim["kind"],
                        "tests": claim["tests_named"],
                        "without_break": ending_of(
                            root=root, tests=claim["tests_named"]
                        ),
                    }
                )
                source.write(text=broken(text=right, edit=edit_of(claim=claim)))
                rows[-1]["with_break"] = ending_of(
                    root=root, tests=claim["tests_named"]
                )
                source.write(text=right)
                print(json.dumps(rows[-1], indent=1), flush=True)
    TextFile(path=Path(sys.argv[2])).write(text=json.dumps(rows, indent=1) + "\n")


if __name__ == "__main__":
    main()
