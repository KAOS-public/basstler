"""
Whether a change put on another commit passes the project's checks and tests there.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from enum import Enum, StrEnum
from functools import cached_property
from itertools import groupby
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree

from basstler.git.command_options import GitOption
from basstler.git.commands import HasGitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.worktree import ScratchWorktree
from basstler.locations import WorkspaceLocation
from basstler.unstack.own_change import OwnChange

OWN_VARIABLES_PREFIX = "BASSTLER_"
"""
What the names of the environment variables start with that tell a command which
installation of basstler to use.
"""

# %% the checks


class ProjectCheck(Enum):
    """
    The checks of the project besides its tests, each by the words after the
    interpreter's ``-m`` that run it.
    """

    CODE_RULES = ("ruff", "check", ".")
    """
    What the linter enforces.
    """

    FORMATTING = ("ruff", "format", "--check", ".")
    """
    The formatting of every Python file.
    """

    AGENT_INSTRUCTIONS = ("basstler", "code-rules", "agents-md")
    """
    Writes the generated instructions, which must change nothing.
    """

    SKILLS = ("basstler", "skills", "build")
    """
    Writes the generated hooks and skills, which must change nothing.
    """

    CROSSINGS = ("basstler", "code-rules", "new-crossings")
    """
    Finds imports across the packages' boundaries; the commit compared with follows.
    """


class OutcomeTag(StrEnum):
    """
    The elements of a pytest report that mark a test as not passed.
    """

    FAILURE = "failure"
    """
    An assertion of the test failed.
    """

    ERROR = "error"
    """
    The test could not run.
    """


@dataclass(frozen=True, kw_only=True)
class SuiteReport:
    """
    What a run of tests said.
    """

    test_count: int
    """
    How many tests it ran.
    """

    failures: dict[str, str]
    """
    By its name, the first line said about each test that did not pass.
    """

    unstarted_suites: tuple[str, ...] = ()
    """
    The suites in which no test could be collected, so that nothing is known of them.
    """

    @classmethod
    def from_file(cls, *, path: Path) -> SuiteReport:
        """
        :param path: The report pytest wrote.
        :return: What it says.
        """
        cases = list(ElementTree.parse(path).iter("testcase"))
        return cls(
            test_count=len(cases),
            failures={
                f"{case.get('classname')}::{case.get('name')}": (
                    outcome.get("message") or ""
                ).partition("\n")[0]
                for case in cases
                for outcome in case
                if outcome.tag in set(OutcomeTag)
            },
        )

    def suites_failing(
        self, *, among: Collection[PurePosixPath]
    ) -> frozenset[PurePosixPath]:
        """
        :param among: Suites.
        :return: Those of them a failed test is in.
        """
        return frozenset(
            suite
            for suite in among
            if any(
                name.startswith(f"{'.'.join(suite.parts)}.") for name in self.failures
            )
        )

    @classmethod
    def joining(cls, *, reports: Collection[SuiteReport]) -> SuiteReport:
        """
        :param reports: What several runs said.
        :return: What they said together.
        """
        return cls(
            test_count=sum(report.test_count for report in reports),
            failures={
                name: said
                for report in reports
                for name, said in report.failures.items()
            },
            unstarted_suites=tuple(
                suite for report in reports for suite in report.unstarted_suites
            ),
        )


# %% where files belong


class TestedPaths:
    """
    Which files are tests, and which suites test a file.
    """

    @staticmethod
    def is_test_side(*, path: PurePosixPath) -> bool:
        """
        :param path: A file of the repository.
        :return: Whether it is a test or something only tests use.
        """
        return not {
            WorkspaceLocation.TESTS.as_posix(),
            WorkspaceLocation.TEST_SUPPORT.as_posix(),
        }.isdisjoint(path.parts)

    @staticmethod
    def is_test_file(*, path: PurePosixPath) -> bool:
        """
        :param path: A file of the repository.
        :return: Whether pytest collects tests from it.
        """
        return path.name.startswith("test_") and path.suffix == ".py"

    @staticmethod
    def is_code(*, path: PurePosixPath) -> bool:
        """
        :param path: A file of the repository.
        :return: Whether it is anything but a document.
        """
        return path.suffix not in {".md", ".rst"}

    @staticmethod
    def suite_of(*, path: PurePosixPath) -> PurePosixPath:
        """
        :param path: A file of the repository.
        :return: The directory of the tests of the distribution holding it; the shared
            helpers' for theirs, and the whole package's for a file of none.
        """
        first, *others = path.parts
        packages = PurePosixPath("packages")
        tests = WorkspaceLocation.TESTS.as_posix()
        if first == packages.name and others:
            return packages / others[0] / tests
        if first == WorkspaceLocation.TEST_SUPPORT.as_posix():
            return PurePosixPath(first)
        return packages / "basstler" / tests


# %% one checkout


@dataclass(frozen=True, kw_only=True)
class ProvingCheckout(HasGitCommandRunner):
    """
    A scratch worktree of one commit, with an environment of its own.
    """

    seconds_per_test: int = 300
    """
    How long one test may take before it is ended and counted as failed.
    """

    @property
    def root(self) -> Path:
        """
        Where it is.
        """
        return self.git.working_directory

    def switch_to(self, *, commit: GitCommit) -> None:
        """
        Check a commit out and install what it requires.

        :param commit: The commit.
        """
        self.git.run("checkout", GitOption.QUIET, GitOption.FORCE, commit.object_hash)
        self.git.run("clean", GitOption.QUIET, GitOption.FORCE, "-d")
        subprocess.run(
            ["uv", "sync", "--quiet", "--frozen", "--all-packages"],
            cwd=self.root,
            check=True,
        )

    def passes(self, *, check: ProjectCheck, compared_with: GitCommit) -> bool:
        """
        :param check: A check.
        :param compared_with: The commit whose crossings are known.
        :return: Whether it finds nothing and changes no file.
        """
        compared = (
            (compared_with.object_hash,) if check is ProjectCheck.CROSSINGS else ()
        )
        status = self._python(*check.value, *compared).returncode
        rewritten = self.git.run("status", GitOption.PORCELAIN)
        if rewritten:
            self.git.run("checkout", GitOption.QUIET, GitOption.FORCE)
        return status == 0 and not rewritten

    def test(self, *, paths: Collection[PurePosixPath]) -> SuiteReport:
        """
        :param paths: Test files and directories; those the commit lacks are left out.
        :return: What running them said, each suite on its own.
        """
        present = sorted(path for path in paths if (self.root / path).exists())
        return SuiteReport.joining(
            reports=[
                self._test_suite(suite=suite, paths=list(of_suite))
                for suite, of_suite in groupby(
                    present, key=lambda path: TestedPaths.suite_of(path=path)
                )
            ]
        )

    def _test_suite(
        self, *, suite: PurePosixPath, paths: Collection[PurePosixPath]
    ) -> SuiteReport:
        """
        :param suite: One suite.
        :param paths: What to run of it.
        :return: What running it said.
        """
        report = self.root / ".venv" / "proof.xml"
        report.unlink(missing_ok=True)
        self._python(
            "pytest",
            *(path.as_posix() for path in paths),
            "--quiet",
            "--numprocesses=auto",
            "--dist=worksteal",
            f"--override-ini=faulthandler_timeout={self.seconds_per_test}",
            "--override-ini=faulthandler_exit_on_timeout=true",
            f"--junitxml={report.as_posix()}",
        )
        if not report.exists():
            return SuiteReport(
                test_count=0, failures={}, unstarted_suites=(suite.as_posix(),)
            )
        return SuiteReport.from_file(path=report)

    def take_from(self, *, commit: GitCommit, paths: Iterable[PurePosixPath]) -> None:
        """
        Put files back to what another commit holds, deleting those it lacks.

        :param commit: The other commit.
        :param paths: The files.
        """
        for path in paths:
            if self.git.paths_at(path, commit=commit.object_hash):
                self.git.run(
                    "checkout",
                    GitOption.QUIET,
                    commit.object_hash,
                    GitOption.END_OF_OPTIONS,
                    path.as_posix(),
                )
            else:
                (self.root / path).unlink(missing_ok=True)

    def _python(self, *words: str) -> subprocess.CompletedProcess[str]:
        """
        :param words: A module and its arguments.
        :return: How the module's run in the checkout's environment ended, with nothing
            naming the installation of basstler that runs this.
        """
        environment = {
            name: value
            for name, value in os.environ.items()
            if not name.startswith(OWN_VARIABLES_PREFIX)
        }
        interpreter = self.root / ".venv" / "bin" / "python"
        return subprocess.run(
            [interpreter.as_posix(), "-m", *words],
            cwd=self.root,
            env=environment,
            capture_output=True,
            encoding="utf-8",
        )


# %% the proof


@dataclass(frozen=True, kw_only=True)
class ProofResult:
    """
    What the checks and tests said about a change on a commit it was not written on.
    """

    failed_checks: tuple[str, ...]
    """
    The checks that find something the commit below does not have.
    """

    test_count: int
    """
    How many tests of the suites of what it changes ran.
    """

    failed_tests: dict[str, str]
    """
    By name, what was said of each test that fails here and not on the commit below.
    """

    unstarted_suites: tuple[str, ...]
    """
    The suites of what it changes that did not start, whether they do on the commit
    below or not.
    """

    changes_code: bool
    """
    Whether the change touches anything but documents and tests.
    """

    own_test_paths: tuple[PurePosixPath, ...]
    """
    The test files the change adds or changes.
    """

    noticing_tests: tuple[str, ...]
    """
    The tests of those files that fail, and the suites that no longer start, once
    everything but the tests is put back.
    """

    @property
    def passes(self) -> bool:
        """
        Whether every suite started and no check and no test fails.
        """
        return not (self.failed_checks or self.failed_tests or self.unstarted_suites)

    @property
    def proves(self) -> bool:
        """
        Whether everything passes and a test of its own notices when the change is
        missing; documents alone need no test.
        """
        return self.passes and (self.is_noticed or not self.changes_code)

    @property
    def sentence(self) -> str:
        """
        What was run and what it said, for a reader.
        """
        found = [
            *(f"check {name}" for name in self.failed_checks),
            *self.failed_tests,
            *(f"{suite} does not start" for suite in self.unstarted_suites),
        ]
        noticed = (
            f"{len(self.noticing_tests)} of its own tests fail without it"
            if self.own_test_paths
            else "it brings no test"
        )
        if found:
            return f"{self.test_count} tests ran; fails: {', '.join(found[:3])}"
        return f"Checks and {self.test_count} tests pass; {noticed}"

    @property
    def is_noticed(self) -> bool:
        """
        Whether a test of its own fails without it.
        """
        return bool(self.noticing_tests)


@dataclass(frozen=True, kw_only=True)
class Proof(HasGitCommandRunner):
    """
    The checks and tests of a change put on a commit.
    """

    base: GitCommit
    """
    The commit it is put on, with the changes below that are kept.
    """

    commit: GitCommit
    """
    The commit holding the result.
    """

    @cached_property
    def paths(self) -> frozenset[PurePosixPath]:
        """
        The files the change changes there.
        """
        return OwnChange(
            git=self.git, base_commit=self.base, head_commit=self.commit
        ).paths

    @property
    def own_test_paths(self) -> tuple[PurePosixPath, ...]:
        """
        The test files among them.
        """
        return tuple(
            sorted(path for path in self.paths if TestedPaths.is_test_file(path=path))
        )

    @property
    def suites(self) -> frozenset[PurePosixPath]:
        """
        The suites testing them.
        """
        return frozenset(TestedPaths.suite_of(path=path) for path in self.paths)

    def run(self) -> ProofResult:
        """
        Run the checks and the tests in a scratch worktree, which is removed afterwards.

        :return: What they said.
        """
        with ScratchWorktree.added_to(git=self.git) as worktree:
            return self.run_in(checkout=ProvingCheckout(git=worktree))

    def run_in(self, *, checkout: ProvingCheckout) -> ProofResult:
        """
        :param checkout: A scratch worktree to switch as needed.
        :return: What the checks and tests said.
        """
        checkout.switch_to(commit=self.commit)
        failed_checks = [
            check
            for check in ProjectCheck
            if not checkout.passes(check=check, compared_with=self.base)
        ]
        tested = checkout.test(paths=self.suites)
        failed_tests = tested.failures
        noticing: tuple[str, ...] = ()
        if self.own_test_paths:
            checkout.take_from(
                commit=self.base,
                paths=[
                    path
                    for path in self.paths
                    if not TestedPaths.is_test_side(path=path)
                ],
            )
            put_back = checkout.test(paths=self.own_test_paths)
            noticing = (*put_back.failures, *put_back.unstarted_suites)
        if failed_checks or failed_tests:
            checkout.switch_to(commit=self.base)
            failed_checks = [
                check
                for check in failed_checks
                if checkout.passes(check=check, compared_with=self.base)
            ]
            known = checkout.test(paths=tested.suites_failing(among=self.suites))
            failed_tests = {
                name: said
                for name, said in failed_tests.items()
                if name not in known.failures
            }
        return ProofResult(
            failed_checks=tuple(check.name for check in failed_checks),
            test_count=tested.test_count,
            failed_tests=failed_tests,
            unstarted_suites=tested.unstarted_suites,
            changes_code=any(
                TestedPaths.is_code(path=path)
                and not TestedPaths.is_test_side(path=path)
                for path in self.paths
            ),
            own_test_paths=self.own_test_paths,
            noticing_tests=tuple(
                name
                for name in noticing
                if name not in {*tested.failures, *tested.unstarted_suites}
            ),
        )
