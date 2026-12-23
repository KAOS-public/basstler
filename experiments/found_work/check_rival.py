"""
Puts the rival's commits through the check the loop's findings went through, and writes
what came out into ``data/rival_checks.json``.
"""

from __future__ import annotations

import json
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile
from accept import (
    AlreadyInWork,
    Finding,
    FindingKind,
    RecordedFinding,
    TransplantedTests,
)
from draw_list import DATA


def failing_tests(*, tests: TransplantedTests, main: str) -> tuple[str, ...]:
    """
    :param tests: A commit's tests.
    :param main: The commit to run them on.
    :return: The ids of those that fail there.
    """
    output = tests.run_on(commit=main, tests=tests.test_modules).output
    return tuple(
        line.removeprefix("FAILED ").partition(" - ")[0].partition("[")[0]
        for line in output.splitlines()
        if line.startswith("FAILED ")
    )


def check() -> None:
    """
    Run each commit's tests on main, and those that fail there on the open pull requests
    changing its sources.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    main = git.commit_at(reference="origin/main")
    commits = json.loads(TextFile(path=DATA / "rival_commits.json").read())
    checks: dict[str, list[str]] = {}
    for number, commit in commits.items():
        parent = git.commit_at(reference=f"{commit}^")
        tests = TransplantedTests(git=git, commit=git.commit_at(reference=commit))
        failing = tuple(sorted(set(failing_tests(tests=tests, main=main))))
        sources = [
            path
            for path in git.run("diff", "--name-only", parent, commit).splitlines()
            if path not in tests.paths and path.endswith((".py", ".sh"))
        ]
        repaired_by = [
            AlreadyInWork(git=git, main=main, tests=tests).reason(
                recorded=RecordedFinding(
                    path=DATA / "rival_checks.json",
                    finding=Finding(
                        title=commit,
                        kind=FindingKind.DEFECT,
                        today="",
                        place=place,
                        test_commit=tests.commit,
                        tests=failing,
                        expected_failure="",
                    ),
                )
            )
            for place in sources
            if failing
        ]
        checks[number] = [
            *([] if failing else ["no test fails on main"]),
            *(reason for reason in repaired_by if reason),
        ]
        print(number, commit, failing, checks[number], flush=True)
        TextFile(path=DATA / "rival_checks.json").write(
            text=json.dumps(checks, indent=1) + "\n"
        )


if __name__ == "__main__":
    check()
