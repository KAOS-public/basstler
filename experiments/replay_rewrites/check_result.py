"""
Runs the tests of the packages a branch touches on one commit, and records those that
fail.

Run from the repository's root, with a second checkout of it the commit is checked out
in::

    .venv/bin/python experiments/replay_rewrites/check_result.py CHECKOUT RESULTS NAME COMMIT TEST ...
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from cyclopts import run

from basstler.git.commands import GitCommandRunner

SESSION_VARIABLES = ("BASSTLER_", "CLAUDE_CODE_", "GIT_CONFIG_", "VIRTUAL_ENV")
"""
How the variables begin that describe the session a check is started from.
"""


def check_result(
    checkout: Path, results: Path, name: str, commit: str, *tests: str
) -> None:
    """
    Append one line: the name, the commit, the last line of the test run and the tests
    that failed.

    :param checkout: The checkout, whose files are replaced by the commit's.
    :param results: The table to append to.
    :param name: What the commit is, such as ``455 mergiraf``.
    :param commit: The commit.
    :param tests: The test directories or tests to run, those the commit lacks left out.
    """
    git = GitCommandRunner(working_directory=checkout)
    git.run("checkout", "--quiet", "--force", "--detach", commit)
    git.run("clean", "--quiet", "--force", "-d")
    environment = {
        variable: value
        for variable, value in os.environ.items()
        if not variable.startswith(SESSION_VARIABLES)
    }
    programs = checkout.resolve() / ".venv/bin"
    environment["PATH"] = f"{programs.as_posix()}{os.pathsep}{environment['PATH']}"
    subprocess.run(["uv", "sync", "--quiet"], cwd=checkout, env=environment, check=True)
    present = [test for test in tests if (checkout / test.partition("::")[0]).exists()]
    finished = subprocess.run(
        [
            (programs / "python").as_posix(),
            "-m",
            "pytest",
            *present,
            "-q",
            "--no-header",
            "--tb=no",
            "-rfE",
            "-p",
            "no:cacheprovider",
            "-n",
            "0",
        ],
        cwd=checkout,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        check=False,
    )
    lines = finished.stdout.strip().splitlines()
    failed = [
        line.split()[1] for line in lines if line.startswith(("FAILED ", "ERROR "))
    ]
    with results.open("a", encoding="utf-8") as table:
        table.write("\t".join((name, lines[-1], " ".join(failed))) + "\n")
    print(name, lines[-1], failed[:5], flush=True)


if __name__ == "__main__":
    run(check_result)
