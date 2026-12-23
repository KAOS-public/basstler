"""
Puts the rival's commits through the check the loop's findings went through, and writes
what came out into ``data/rival_checks.json``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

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


@dataclass(frozen=True, kw_only=True)
class AnySourceInWork(AlreadyInWork):
    """
    An open pull request that changes one of several sources makes the tests pass.
    """

    sources: tuple[str, ...]
    """
    The sources the commit changes.
    """

    def changes_file(self, *, path: PurePosixPath, head: str) -> bool:
        """
        See :meth:`AlreadyInWork.changes_file`: asked of every source.
        """
        return any(
            super(AnySourceInWork, self).changes_file(
                path=PurePosixPath(source), head=head
            )
            for source in self.sources
        )


def failing_tests(*, tests: TransplantedTests, main: str) -> tuple[str, ...]:
    """
    :param tests: A commit's tests.
    :param main: The commit to run them on.
    :return: The ids of those that fail there, or the file of those that cannot be read
        there because they import a name the commit adds.
    """
    output = tests.run_on(commit=main, tests=tests.test_modules).output
    return tuple(
        line.partition(" ")[2].partition(" - ")[0].partition("[")[0]
        for line in output.splitlines()
        if line.startswith(("FAILED ", "ERROR packages"))
    )


def check() -> None:
    """
    Run each commit's tests on main, and those that fail there on the open pull requests
    changing its sources. A commit already in the file is not checked again.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    main = git.commit_at(reference="origin/main")
    commits = json.loads(TextFile(path=DATA / "rival_commits.json").read())
    file = DATA / "rival_checks.json"
    checks = json.loads(TextFile(path=file).read())
    for number, commit in commits.items():
        if number in checks:
            continue
        parent = git.commit_at(reference=f"{commit}^")
        tests = TransplantedTests(git=git, commit=git.commit_at(reference=commit))
        # its test files also hold the tests of the rival's earlier commits
        failing = tuple(
            sorted(
                set(failing_tests(tests=tests, main=main))
                & set(failing_tests(tests=tests, main=parent))
            )
        )
        sources = tuple(
            path
            for path in git.run("diff", "--name-only", parent, commit).splitlines()
            if path not in tests.paths and path.endswith((".py", ".sh"))
        )
        reason = "no test fails on main"
        if failing:
            asked = AnySourceInWork(git=git, main=main, tests=tests, sources=sources)
            reason = asked.reason(
                recorded=RecordedFinding(
                    path=file,
                    finding=Finding(
                        title=commit,
                        kind=FindingKind.DEFECT,
                        today="",
                        place=sources[0],
                        test_commit=tests.commit,
                        tests=failing,
                        expected_failure="",
                    ),
                )
            )
        checks[number] = reason
        print(number, commit, failing, reason, flush=True)
        TextFile(path=file).write(text=json.dumps(checks, indent=1) + "\n")


if __name__ == "__main__":
    check()
