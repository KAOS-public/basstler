"""
Which distributions' tests a change can affect, so a pull request runs only those on
Windows, and the run of every suite in an environment of its own, as CI runs them.

Usage:
    git diff --name-only <base>...<head> | "${BASSTLER_PYTHON}" -m basstler.affected_tests
    "${BASSTLER_PYTHON}" -m basstler.affected_tests run [-- <pytest arguments>]
"""

from __future__ import annotations

import os
import subprocess
import sys
import sysconfig
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import Enum, IntEnum, StrEnum
from functools import cached_property
from pathlib import Path, PurePosixPath

import rustworkx
from cyclopts import App

from basstler.environment import (
    GitHubActionsVariable,
    OperatingSystemVariable,
    PythonVariable,
    UvVariable,
)
from basstler.exit_codes import ExitCode
from basstler.locations import WorkspaceLocation
from basstler.package_map import Distribution, Workspace
from basstler.program_call import ProgramCall
from basstler.standard_streams import StandardStreamHandler
from basstler.suite_reads import ReadTracer

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which prints the command's answer.
"""

# %% the selection


class ProseSuffix(StrEnum):
    """
    The suffixes of files no test runs differently on Windows.
    """

    MARKDOWN = ".md"


@dataclass(frozen=True, kw_only=True)
class AffectedDistributions:
    """
    The distributions whose tests a set of changed files can make pass or fail.
    """

    workspace: Workspace
    """
    The workspace the files belong to.
    """

    @cached_property
    def directories(self) -> dict[Distribution, Path]:
        """
        Each distribution's directory, relative to the workspace's root.
        """
        return {
            distribution: directory.relative_to(self.workspace.root)
            for distribution, directory in (
                self.workspace.distribution_directories.items()
            )
        }

    def find_affected_directories(
        self, *, paths: Iterable[PurePosixPath]
    ) -> list[Path]:
        """
        :param paths: The changed files, relative to the workspace's root.
        :return: The directory of each distribution whose tests they can affect, in
            name order.
        """
        affected = {
            distribution
            for path in paths
            for distribution in self.find_affected_distributions(path=path)
        }
        return [
            directory
            for distribution, directory in self.directories.items()
            if distribution in affected
        ]

    def find_affected_distributions(self, *, path: PurePosixPath) -> set[Distribution]:
        """
        :param path: A changed file, relative to the workspace's root.
        :return: A distribution's own when it changes only its tests, that distribution
            and every one depending on it when it changes its code, none for prose
            outside the distributions and the shared test helpers, and every
            distribution for anything else, which the tests of most of them read.
        """
        owner = next(
            (
                distribution
                for distribution, directory in self.directories.items()
                if path.is_relative_to(directory.as_posix())
            ),
            None,
        )
        if owner is None:
            shared = path.is_relative_to(WorkspaceLocation.TEST_SUPPORT.as_posix())
            if path.suffix == ProseSuffix.MARKDOWN and not shared:
                return set()
            return set(self.directories)
        tests = PurePosixPath(self.directories[owner].as_posix()) / (
            WorkspaceLocation.TESTS.as_posix()
        )
        if path.is_relative_to(tests):
            return {owner}
        return {owner, *self.dependents_of(distribution=owner)}

    def dependents_of(self, *, distribution: Distribution) -> set[Distribution]:
        """
        :return: Every distribution depending on *distribution*, directly or through
            another, in its requirements or in the ``dev`` group its tests run in.
        """
        return self.related_to(distribution=distribution, reachable=rustworkx.ancestors)

    def installed_by(self, *, distribution: Distribution) -> set[Distribution]:
        """
        :return: Every distribution the environment of *distribution*'s tests installs.
        """
        return self.related_to(
            distribution=distribution, reachable=rustworkx.descendants
        )

    def related_to(
        self,
        *,
        distribution: Distribution,
        reachable: Callable[[rustworkx.PyDiGraph, int], set[int]],
    ) -> set[Distribution]:
        """
        :param reachable: The nodes a node reaches in the test environment graph.
        :return: The distributions *reachable* finds from *distribution*.
        """
        graph = self.workspace.package_map.test_environment_graph
        node = next(
            index for index in graph.node_indices() if graph[index] is distribution
        )
        return {graph[index] for index in reachable(graph, node)}


# %% the words of the calls running a suite


class UvWord(StrEnum):
    """
    The words ``uv`` is called with to install a suite's environment.
    """

    PROGRAM = "uv"
    SYNC = "sync"
    PACKAGE = "--package"
    PYTHON = "--python"


class Resolution(Enum):
    """
    The versions a suite's environment installs, as the options of ``uv sync``.
    """

    LOCKED = ("--frozen",)
    """
    The versions the lock names, as every install of a release takes.
    """

    LOWEST_DIRECT = ("--resolution", "lowest-direct")
    """
    The lowest version each requirement allows.
    """


class PythonWord(StrEnum):
    """
    The words an interpreter is called with to run a module.
    """

    MODULE = "-m"


class PlaywrightWord(StrEnum):
    """
    The words Playwright is called with to install the browser the page tests run in.
    """

    MODULE = "playwright"
    INSTALL = "install"
    SYSTEM_DEPENDENCIES = "--with-deps"
    BROWSER = "chromium"


class PytestWord(StrEnum):
    """
    The words pytest is called with to run a suite in parallel.
    """

    MODULE = "pytest"
    PROCESSES = "-n"
    ONE_PER_PROCESSOR = "auto"


class PytestExitStatus(IntEnum):
    """
    The statuses pytest exits with.
    """

    ALL_PASSED = 0
    TESTS_FAILED = 1
    INTERRUPTED = 2
    INTERNAL_ERROR = 3
    USAGE_ERROR = 4
    NO_TESTS_COLLECTED = 5

    @classmethod
    def passes(cls, *, status: int) -> bool:
        """
        :return: Whether a run exiting with *status* failed no test and collected one
            at least, or left its shard empty on purpose, which it reports as passed.
        """
        return status == cls.ALL_PASSED


class SuiteRunExitCode(ExitCode):
    """
    The statuses :func:`run_suites` exits with.
    """

    SUCCESS = 0
    SUITES_FAILED = 1


# %% the run of every suite


@dataclass(frozen=True, kw_only=True)
class SuiteEnvironment:
    """
    The virtual environment one distribution's suites run in.
    """

    directory: Path
    """
    The environment's directory.
    """

    @property
    def executables(self) -> Path:
        """
        The directory of the environment's interpreter and commands.
        """
        return Path(
            sysconfig.get_path("scripts", vars={"base": self.directory}),
        )

    @property
    def interpreter(self) -> Path:
        """
        The environment's interpreter.
        """
        return self.executables / Path(sys.executable).name

    @property
    def has_playwright(self) -> bool:
        """
        Whether the environment installs Playwright, whose tests need its browser.
        """
        return any(self.executables.glob(f"{PlaywrightWord.MODULE}*"))


@dataclass(frozen=True, kw_only=True)
class PytestSuite:
    """
    A directory of tests, run by one pytest process.
    """

    tests: Path
    """
    The directory pytest collects the tests from.
    """

    distribution: Distribution
    """
    The distribution whose environment the tests run in.
    """


@dataclass(frozen=True, kw_only=True)
class SuiteRun:
    """
    A run of every suite of a workspace, each in its distribution's own environment.
    """

    workspace: Workspace
    """
    The workspace whose suites run.
    """

    resolution: Resolution = Resolution.LOCKED
    """
    The versions each environment installs.
    """

    python_version: str | None = None
    """
    The Python each environment is made with, as ``uv`` requests one; ``uv``'s choice
    when none.
    """

    browser_system_dependencies: bool = False
    """
    Whether the browser's install also installs the system packages it needs, which
    takes administrator rights.
    """

    pytest_arguments: tuple[str, ...] = ()
    """
    What every suite's pytest is called with after the suite's directory.
    """

    @cached_property
    def suites(self) -> tuple[PytestSuite, ...]:
        """
        Each distribution's tests, then the shared helpers' own tests in the environment
        of the distribution that installs every other.
        """
        return (
            *(
                PytestSuite(
                    tests=directory / WorkspaceLocation.TESTS, distribution=distribution
                )
                for distribution, directory in (
                    self.workspace.distribution_directories.items()
                )
            ),
            PytestSuite(
                tests=self.workspace.root / WorkspaceLocation.TEST_SUPPORT,
                distribution=Distribution.META_PACKAGE,
            ),
        )

    def environment_of(self, *, distribution: Distribution) -> SuiteEnvironment:
        """
        :return: The environment *distribution*'s suites run in.
        """
        return SuiteEnvironment(
            directory=self.workspace.root
            / WorkspaceLocation.SUITE_ENVIRONMENTS
            / distribution
        )

    def sync_call(self, *, suite: PytestSuite) -> ProgramCall:
        """
        :return: The call installing the suite's distribution and its tests'
            requirements into its environment.
        """
        python = (
            () if self.python_version is None else (UvWord.PYTHON, self.python_version)
        )
        return ProgramCall(
            program=UvWord.PROGRAM,
            arguments=(
                UvWord.SYNC,
                *self.resolution.value,
                UvWord.PACKAGE,
                suite.distribution,
                *python,
            ),
        )

    def browser_call(self, *, suite: PytestSuite) -> ProgramCall:
        """
        :return: The call installing the browser into the suite's environment.
        """
        system_dependencies = (
            (PlaywrightWord.SYSTEM_DEPENDENCIES,)
            if self.browser_system_dependencies
            else ()
        )
        return ProgramCall(
            program=str(
                self.environment_of(distribution=suite.distribution).interpreter
            ),
            arguments=(
                PythonWord.MODULE,
                PlaywrightWord.MODULE,
                PlaywrightWord.INSTALL,
                *system_dependencies,
                PlaywrightWord.BROWSER,
            ),
        )

    def pytest_call(self, *, suite: PytestSuite) -> ProgramCall:
        """
        :return: The call running the suite's tests.
        """
        return ProgramCall(
            program=str(
                self.environment_of(distribution=suite.distribution).interpreter
            ),
            arguments=(
                PythonWord.MODULE,
                PytestWord.MODULE,
                str(suite.tests),
                PytestWord.PROCESSES,
                PytestWord.ONE_PER_PROCESSOR,
                *self.pytest_arguments,
            ),
        )

    def passes(self, *, suite: PytestSuite) -> bool:
        """
        Install the suite's environment and run its tests, showing their output.

        :return: Whether the environment installed and no test failed.
        """
        environment = self.environment_of(distribution=suite.distribution)
        variables = {
            **os.environ,
            UvVariable.PROJECT_ENVIRONMENT: str(environment.directory),
            PythonVariable.IMPORT_PATH: str(
                self.workspace.root / WorkspaceLocation.TEST_SUPPORT
            ),
            OperatingSystemVariable.EXECUTABLE_SEARCH_PATH: os.pathsep.join(
                (
                    str(environment.executables),
                    os.environ[OperatingSystemVariable.EXECUTABLE_SEARCH_PATH],
                )
            ),
        }
        if subprocess.run(self.sync_call(suite=suite).words, env=variables).returncode:
            return False
        if (
            environment.has_playwright
            and subprocess.run(
                self.browser_call(suite=suite).words, env=variables
            ).returncode
        ):
            return False
        return PytestExitStatus.passes(
            status=self.pytest_status(suite=suite, variables=variables)
        )

    def pytest_status(self, *, suite: PytestSuite, variables: Mapping[str, str]) -> int:
        """
        Run the suite's tests in the environment *variables* make.

        :return: The status pytest exited with.
        """
        return subprocess.run(
            self.pytest_call(suite=suite).words, env=variables
        ).returncode


@dataclass(frozen=True, kw_only=True)
class TracedSuiteRun(SuiteRun):
    """
    A run of every suite that records the repository paths each one reads and reports
    them in the GitHub Actions job summary.
    """

    def own_areas(self, *, suite: PytestSuite) -> tuple[PurePosixPath, ...]:
        """
        :return: The directories the suite reads by its nature: its distribution's,
            those of the distributions its tests install, and the shared helpers'.
        """
        affected = AffectedDistributions(workspace=self.workspace)
        distributions = {
            suite.distribution,
            *affected.installed_by(distribution=suite.distribution),
        }
        return (
            *(
                PurePosixPath(directory.as_posix())
                for distribution, directory in affected.directories.items()
                if distribution in distributions
            ),
            PurePosixPath(WorkspaceLocation.TEST_SUPPORT.as_posix()),
        )

    def pytest_status(self, *, suite: PytestSuite, variables: Mapping[str, str]) -> int:
        """
        :meth:`SuiteRun.pytest_status`, reporting the files the suite read while it ran.
        """
        traced = ReadTracer(root=self.workspace.root).run(
            call=self.pytest_call(suite=suite),
            variables=variables,
            directory=Path.cwd(),
        )
        directory = PurePosixPath(
            suite.tests.relative_to(self.workspace.root).as_posix()
        )
        report = traced.reads.report(
            suite=directory, own_areas=self.own_areas(suite=suite)
        )
        logger.info(report)
        append_to_summary(report)
        return traced.exit_status


# %% the command

app = App(help=__doc__)
"""
The command.
"""


@app.default
def print_affected_directories(*, root: Path = Path()) -> None:
    """
    Print the directory of each distribution whose tests the files named on standard
    input can affect, each with a trailing slash, on one line.

    :param root: The workspace's root, which the names are relative to.
    """
    paths = [PurePosixPath(line.strip()) for line in sys.stdin if line.strip()]
    directories = AffectedDistributions(
        workspace=Workspace(root=root.resolve())
    ).find_affected_directories(paths=paths)
    logger.info(" ".join(f"{directory.as_posix()}/" for directory in directories))


@app.command(name="run")
def run_suites(
    *pytest_arguments: str,
    resolution: Resolution = Resolution.LOCKED,
    python_version: str | None = None,
    browser_system_dependencies: bool = False,
    record_reads: bool = False,
    root: Path = Path(),
) -> None:
    """
    Run every suite in its own environment and process, and exit with a failure when one
    failed, naming it here and in the GitHub Actions job summary.

    :param pytest_arguments: What every suite's pytest is called with, after ``--``.
    :param resolution: The versions each environment installs.
    :param python_version: The Python each environment is made with.
    :param browser_system_dependencies: Install the system packages the browser needs.
    :param record_reads: Trace each suite and report the repository paths it reads.
    :param root: The workspace's root.
    """
    run = (TracedSuiteRun if record_reads else SuiteRun)(
        workspace=Workspace(root=root.resolve()),
        resolution=resolution,
        python_version=python_version,
        browser_system_dependencies=browser_system_dependencies,
        pytest_arguments=pytest_arguments,
    )
    failed = [
        suite.tests.relative_to(run.workspace.root).as_posix()
        for suite in run.suites
        if not run.passes(suite=suite)
    ]
    if not failed:
        return
    report = f"Tests failed for: {' '.join(failed)}"
    logger.error(report)
    append_to_summary(f"{report}\n")
    sys.exit(SuiteRunExitCode.SUITES_FAILED)


def append_to_summary(text: str) -> None:
    """
    Append *text* to the GitHub Actions job summary, when there is one.
    """
    summary = GitHubActionsVariable.STEP_SUMMARY.read()
    if summary is None:
        return
    with Path(summary).open("a", encoding="utf-8") as summary_file:
        summary_file.write(text)


if __name__ == "__main__":
    app()
