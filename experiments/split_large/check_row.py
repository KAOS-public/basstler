"""
Runs every check on every part of a row, and records what each took.

Run from the repository's root, with a second checkout of it the parts are checked out in::

    .venv/bin/python experiments/split_large/check_row.py CHECKOUT PARENT LAST RESULTS
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path

from cyclopts import run

from row import TEST_DATA, Checkout


SESSION_VARIABLES = ("BASSTLER_", "CLAUDE_CODE_")
"""
How the variables begin that describe the session a check is started from, which some
tests read.
"""


class CheckName(StrEnum):
    """
    The checks a part has to pass.
    """

    RUFF = "ruff check"
    """
    The linter, over the whole repository but this experiment.
    """

    FORMAT = "ruff format"
    """
    The formatter, over the same files.
    """

    CODE_RULES = "code-rules"
    """
    The repository's own rules, on the lines the part changes outside the test data,
    which the repository excludes from them.
    """

    TESTS = "tests"
    """
    The tests of one package the part changes a file of.
    """


# %% one check


@dataclass(frozen=True, kw_only=True)
class CheckRun:
    """
    One check run on one part.
    """

    commit: str
    """
    The part's commit.
    """

    title: str
    """
    The part's title.
    """

    check: CheckName
    """
    The check.
    """

    subject: str
    """
    The package whose tests ran, empty for the other checks.
    """

    passed: bool
    """
    Whether it passed.
    """

    seconds: float
    """
    How long it took.
    """

    last_line: str
    """
    The last line it printed.
    """


# %% every check of one part


@dataclass(frozen=True, kw_only=True)
class PartCheck:
    """
    One part, checked in a checkout of its own.
    """

    checkout: Checkout
    """
    The checkout, whose files are replaced by the part's.
    """

    commit: str
    """
    The part's commit.
    """

    def runs(self) -> Iterator[CheckRun]:
        """
        :return: Every check, run one after the other.
        """
        self.checkout.git("checkout", "--quiet", "--force", "--detach", self.commit)
        self.checkout.git("clean", "--quiet", "--force", "-d")
        excluded = ("--extend-exclude", "experiments", ".")
        yield self.run(CheckName.RUFF, "ruff", "check", *excluded)
        yield self.run(CheckName.FORMAT, "ruff", "format", "--check", *excluded)
        self.checkout.git("reset", "--quiet", "--soft", f"{self.commit}~1")
        yield self.run(
            CheckName.CODE_RULES,
            "basstler",
            "code-rules",
            "check",
            *(path for path in self.changed_paths if self.is_ruled(path=path)),
        )
        self.checkout.git("reset", "--quiet", "--soft", self.commit)
        for package in self.packages:
            yield self.run(
                CheckName.TESTS,
                "pytest",
                f"packages/{package}/tests",
                "-q",
                "-p",
                "no:cacheprovider",
                subject=package,
            )

    @cached_property
    def changed_paths(self) -> tuple[str, ...]:
        """
        The files the part adds or changes.
        """
        listing = self.checkout.git(
            "diff", "--name-only", "--diff-filter=d", f"{self.commit}~1", self.commit
        )
        return tuple(listing.decode("utf-8").splitlines())

    @staticmethod
    def is_ruled(*, path: str) -> bool:
        """
        :param path: A changed file.
        :return: Whether the repository's rules apply to it.
        """
        return path.endswith((".py", "pyproject.toml")) and not path.startswith(
            TEST_DATA
        )

    @property
    def packages(self) -> tuple[str, ...]:
        """
        The packages the part changes a file of, the review triage for its test data.
        """
        found = {
            path.split("/")[1]
            for path in self.changed_paths
            if path.startswith("packages/")
        }
        return tuple(sorted(found or {"review-triage"}))

    def run(self, check: CheckName, *command: str, subject: str = "") -> CheckRun:
        """
        :param check: The check.
        :param command: The command running it, by the name of its program.
        :param subject: The package whose tests it runs, if it runs tests.
        :return: What came of it.
        """
        programs = self.checkout.directory / ".venv/bin"
        environment = {
            name: value
            for name, value in os.environ.items()
            if name != "VIRTUAL_ENV" and not name.startswith(SESSION_VARIABLES)
        }
        started = time.monotonic()
        finished = subprocess.run(
            [(programs / command[0]).as_posix(), *command[1:]],
            cwd=self.checkout.directory,
            env={
                **environment,
                "PATH": f"{programs.as_posix()}{os.pathsep}{os.environ['PATH']}",
            },
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            check=False,
        )
        lines = finished.stdout.strip().splitlines()
        if finished.returncode:
            print("\n".join(lines[-60:]))
        return CheckRun(
            commit=self.commit,
            title=self.checkout.line("log", "-1", "--format=%s", self.commit),
            check=check,
            subject=subject,
            passed=finished.returncode == 0,
            seconds=round(time.monotonic() - started, 1),
            last_line=lines[-1] if lines else "",
        )


# %% the row


def check_row(checkout: Path, parent: str, last: str, results: Path) -> None:
    """
    Check every commit of a row.

    :param checkout: The checkout the parts are checked out in.
    :param parent: The commit the row stands on.
    :param last: The row's last commit.
    :param results: The file each check is added to, one JSON object a line.
    """
    where = Checkout(directory=checkout.resolve())
    commits = where.git("rev-list", "--reverse", f"{parent}..{last}").decode("utf-8")
    for commit in commits.split():
        for each in PartCheck(checkout=where, commit=commit).runs():
            with results.open("a", encoding="utf-8") as file:
                file.write(json.dumps(asdict(each)) + "\n")
            print(
                f"{commit[:9]} {'ok ' if each.passed else 'RED'} {each.seconds:6} "
                f"{each.check} {each.subject} {each.last_line[:90]}"
            )


if __name__ == "__main__":
    run(check_row)
