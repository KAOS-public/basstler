"""
Which distributions' tests a change can affect, so a pull request runs only those on
Windows, and the run of every suite in an environment of its own, as CI runs them.

Usage::

    "${BASSTLER_PYTHON}" -m basstler.affected_tests --changed-since <base>
    "${BASSTLER_PYTHON}" -m basstler.affected_tests run [-- <pytest arguments>]
    "${BASSTLER_PYTHON}" -m basstler.affected_tests fits-one-shard \\
        --changed-since <base>
    "${BASSTLER_PYTHON}" -m basstler.affected_tests join-reads <records> \\
        --shard-count <n>
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import sysconfig
import tempfile
import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from functools import cached_property, reduce
from enum import Enum, IntEnum, StrEnum
from pathlib import Path, PurePosixPath
from types import TracebackType

import rustworkx
from cyclopts import App

from basstler.bash import LocatedProgram
from basstler.environment import (
    EnvironmentFlag,
    GitCheckoutVariable,
    GitHubActionsVariable,
    OperatingSystemVariable,
    PythonVariable,
    UvVariable,
)
from basstler.exit_codes import ExitCode
from basstler.git_option import GitOption
from basstler.git_reference import SymbolicReference
from basstler.git_subcommand import GitSubcommand
from basstler.locations import (
    ProjectLocation,
    WholeRunLocation,
    WorkspaceLocation,
)
from basstler.package_map import Distribution, Workspace
from basstler.program_call import ProgramCall
from basstler.rule_text_change import RuleTextChange
from basstler.standard_streams import StandardStreamHandler
from basstler.suite_reads import DeclaredReads, ReadTracer, RecordSuffix, SuiteRecord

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

    def own_areas(self, *, distribution: Distribution) -> tuple[PurePosixPath, ...]:
        """
        :return: The areas a suite run in *distribution*'s environment reads by
            its nature: those of the distributions installed there, the shared helpers',
            and the workspace's ``pyproject.toml``, which configures its pytest.
        """
        distributions = {distribution, *self.installed_by(distribution=distribution)}
        return (
            *(
                PurePosixPath(directory.as_posix())
                for installed, directory in self.directories.items()
                if installed in distributions
            ),
            PurePosixPath(WorkspaceLocation.TEST_SUPPORT.as_posix()),
            PurePosixPath(WorkspaceLocation.METADATA.as_posix()),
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

    @property
    def command_line_name(self) -> str:
        """
        :return: The name a command's option, and the tests workflow, take it by.
        """
        return self.name.lower().replace("_", "-")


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
    DISTRIBUTION = "--dist"
    TAKING_WAITING_TESTS = "worksteal"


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

    @classmethod
    def ran_every_test(cls, *, status: int) -> bool:
        """
        :return: Whether a run exiting with *status* ran every test it collected, passed
            or failed, rather than stopping before them or being killed.
        """
        return status in (cls.ALL_PASSED, cls.TESTS_FAILED, cls.NO_TESTS_COLLECTED)


class SuiteRunExitCode(ExitCode):
    """
    The statuses :func:`run_suites` exits with.
    """

    SUCCESS = 0
    SUITES_FAILED = 1


class ReadsJoinExitCode(ExitCode):
    """
    The statuses :func:`join_reads` exits with.
    """

    SUCCESS = 0
    RECORDS_LOST = 1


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
class SuiteInstallation:
    """
    How installing an environment suites run in ended.
    """

    succeeded: bool
    """
    Whether everything the suites need is installed.
    """

    output: str
    """
    What the installing programs printed, in ASCII.
    """


@dataclass(frozen=True, kw_only=True)
class BackgroundInstaller:
    """
    Runs the programs installing environments in the background, one at a time, and ends
    the one running when it is left.
    """

    directory: Path = field(default_factory=Path.cwd)
    """
    The directory the programs are started in.
    """

    leaving: threading.Event = field(default_factory=threading.Event)
    """
    Set once no install is needed any more.
    """

    worker: ThreadPoolExecutor = field(
        default_factory=lambda: ThreadPoolExecutor(max_workers=1)
    )
    """
    The one thread the installs wait for.
    """

    seconds_between_looks: float = 0.1
    """
    How long a running program is left alone before looking whether it ended.
    """

    def __enter__(self) -> BackgroundInstaller:
        """
        :return: The installer, for the installs to be handed to its :attr:`worker`.
        """
        return self

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """
        Drop the installs still waiting and end the running one.
        """
        self.leaving.set()
        self.worker.shutdown(cancel_futures=True)

    def run_program(
        self, *, call: ProgramCall, variables: Mapping[str, str]
    ) -> SuiteInstallation:
        """
        Run one installing program, keeping what it prints from the output of the tests
        running meanwhile.
        """
        with (
            tempfile.TemporaryFile(
                mode="w+", encoding="utf-8", errors="backslashreplace"
            ) as printed,
            subprocess.Popen(
                call.words,
                cwd=self.directory,
                env=variables,
                stdout=printed,
                stderr=subprocess.STDOUT,
            ) as program,
        ):
            while program.poll() is None and not self.leaving.wait(
                timeout=self.seconds_between_looks
            ):
                continue
            program.kill()
            program.wait()
            printed.seek(0)
            # A Windows console's encoding lacks the characters progress bars use.
            output = printed.read().encode("ascii", errors="replace").decode("ascii")
        return SuiteInstallation(succeeded=program.returncode == 0, output=output)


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

    def suite_directory(self, *, suite: PytestSuite) -> PurePosixPath:
        """
        :return: The directory of *suite*'s tests, relative to the workspace's root.
        """
        return PurePosixPath(suite.tests.relative_to(self.workspace.root).as_posix())

    def declared_reads_of(self, *, suite: PytestSuite) -> DeclaredReads:
        """
        :return: What *suite* declares it reads besides its own areas: the shared
            helpers' tests in the workspace's root ``pyproject.toml``, every other suite
            in its distribution's.
        """
        if suite.tests == self.workspace.root / WorkspaceLocation.TEST_SUPPORT:
            return self.workspace.test_support_declared_reads
        return self.workspace.package_map[suite.distribution].declared_reads

    def environment_of(self, *, distribution: Distribution) -> SuiteEnvironment:
        """
        :return: The environment *distribution*'s suites run in.
        """
        return SuiteEnvironment(
            directory=self.workspace.root
            / WorkspaceLocation.SUITE_ENVIRONMENTS
            / distribution
        )

    def sync_call(self, *, distribution: Distribution) -> ProgramCall:
        """
        :return: The call installing *distribution* and its tests' requirements into
            its suites' environment.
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
                distribution,
                *python,
            ),
        )

    def browser_call(self, *, distribution: Distribution) -> ProgramCall:
        """
        :return: The call installing the browser into the environment of
            *distribution*'s suites.
        """
        system_dependencies = (
            (PlaywrightWord.SYSTEM_DEPENDENCIES,)
            if self.browser_system_dependencies
            else ()
        )
        return ProgramCall(
            program=str(self.environment_of(distribution=distribution).interpreter),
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
                PytestWord.DISTRIBUTION,
                PytestWord.TAKING_WAITING_TESTS,
                *self.pytest_arguments,
            ),
        )

    def environment_variables_of(self, *, distribution: Distribution) -> dict[str, str]:
        """
        :return: The variables *distribution*'s suites are installed and run with.
        """
        environment = self.environment_of(distribution=distribution)
        return {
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

    @staticmethod
    def install_announcement(*, distribution: str) -> str:
        """
        :return: What is shown when installing *distribution*'s environment starts.
        """
        return f"Installing the environment of {distribution}"

    def install(
        self, *, distribution: Distribution, installer: BackgroundInstaller
    ) -> SuiteInstallation:
        """
        Install the environment of *distribution*'s suites, and the browser if their
        tests need it.

        :param installer: What runs the installing programs.
        """
        logger.info(self.install_announcement(distribution=distribution))
        variables = self.environment_variables_of(distribution=distribution)
        sync = installer.run_program(
            call=self.sync_call(distribution=distribution), variables=variables
        )
        if (
            not sync.succeeded
            or not self.environment_of(distribution=distribution).has_playwright
        ):
            return sync
        browser = installer.run_program(
            call=self.browser_call(distribution=distribution), variables=variables
        )
        return replace(browser, output=f"{sync.output}{browser.output}")

    def failed_suites(self, *, suites: Sequence[PytestSuite]) -> FailedSuites:
        """
        Run *suites* one after another, showing their output, while the environments of
        the later ones are installed.

        :return: Those that failed, or whose environment did not install.
        """
        with BackgroundInstaller(directory=self.workspace.root) as installer:
            installations = {
                distribution: installer.worker.submit(
                    self.install, distribution=distribution, installer=installer
                )
                for distribution in dict.fromkeys(
                    suite.distribution for suite in suites
                )
            }
            return FailedSuites(
                suite_directories=tuple(
                    self.suite_directory(suite=suite)
                    for suite in suites
                    if not self.passes(
                        suite=suite,
                        installation=installations[suite.distribution].result(),
                    )
                )
            )

    def passes(self, *, suite: PytestSuite, installation: SuiteInstallation) -> bool:
        """
        Run the suite's tests, showing their output below its environment's.

        :param installation: How installing the suite's environment ended.
        :return: Whether the environment installed and no test failed.
        """
        logger.info(installation.output)
        if not installation.succeeded:
            return False
        return PytestExitStatus.passes(
            status=self.pytest_status(
                suite=suite,
                variables=self.environment_variables_of(
                    distribution=suite.distribution
                ),
            )
        )

    def pytest_status(self, *, suite: PytestSuite, variables: Mapping[str, str]) -> int:
        """
        Run the suite's tests in the environment *variables* make.

        :return: The status pytest exited with.
        """
        return subprocess.run(
            self.pytest_call(suite=suite).words,
            cwd=self.workspace.root,
            env=variables,
        ).returncode


@dataclass(frozen=True, kw_only=True)
class TracedSuiteRun(SuiteRun):
    """
    A run of every suite that records the repository paths each one reads, one record
    file per suite.
    """

    record_directory: Path
    """
    The directory each suite's record is written into.
    """

    def pytest_status(self, *, suite: PytestSuite, variables: Mapping[str, str]) -> int:
        """
        :param variables: The suite's environment, to which the run adds that bytecode
            is looked for in an empty directory and never written, so every import of a
            source opens it.
        """
        with tempfile.TemporaryDirectory() as bytecode_directory:
            traced = ReadTracer(root=self.workspace.root).run(
                call=self.pytest_call(suite=suite),
                variables={
                    **variables,
                    PythonVariable.NO_BYTECODE: EnvironmentFlag.TRUE,
                    PythonVariable.BYTECODE_DIRECTORY: bytecode_directory,
                },
                directory=self.workspace.root,
            )
        traced.reads.record_of(
            suite=self.suite_directory(suite=suite),
            ran_every_test=PytestExitStatus.ran_every_test(status=traced.exit_status),
        ).write(directory=self.record_directory)
        return traced.exit_status


@dataclass(frozen=True, kw_only=True)
class RecordedShards:
    """
    The records of a recording run as shards, each shard's in a directory of its own.
    """

    directory: Path
    """
    The directory holding each shard's directory.
    """

    shard_count: int
    """
    How many shards the recording ran as.
    """

    @cached_property
    def records(self) -> tuple[SuiteRecord, ...]:
        """
        Every record any shard wrote.
        """
        return tuple(
            SuiteRecord.read(path=path)
            for path in sorted(self.directory.glob(f"*/*{RecordSuffix.WHOLE}"))
        )

    def joined_record(self, *, suite_directory: PurePosixPath) -> SuiteRecord | None:
        """
        :param suite_directory: A suite's directory, relative to the workspace's root.
        :return: What every shard of the suite read together; none when a shard wrote
            no record of it or did not run all its tests, so its reads are lost.
        """
        records = [
            record
            for record in self.records
            if record.suite == suite_directory and record.ran_every_test
        ]
        if len(records) != self.shard_count:
            return None
        return reduce(lambda joined, record: joined.merged_with(other=record), records)


# %% choosing the suites a change can affect


PATH_SEPARATOR = "\0"
"""
What separates the paths git writes with :attr:`GitOption.NUL_TERMINATED`.
"""


class ChoiceRule(StrEnum):
    """
    Why a suite runs for a change.
    """

    WHOLE_RUN = "every suite runs"
    OWN_AREA = "a changed file is in an area its tests read by their nature"
    DECLARED_READ = "it declares reading a changed file"
    READS_THROUGH_GIT = "it reads the repository through git"


class UnreadFile(Enum):
    """
    What a changed file no suite has in its own areas or declared reads runs.
    """

    RUNS_EVERY_SUITE = "runs-every-suite"
    """
    Every suite, as a read missing from the record cannot be ruled out.
    """

    RUNS_NO_SUITE = "runs-no-suite"
    """
    No suite, as the record shows none reads it.
    """


PULL_REQUEST_UNREAD_FILE = UnreadFile.RUNS_NO_SUITE
"""
What a changed file no suite reads runs on a pull request, as the user chose.
"""


@dataclass(frozen=True, kw_only=True)
class SuiteChoice:
    """
    Whether one suite runs for a change, and why.
    """

    suite: PytestSuite
    """
    The suite chosen or skipped.
    """

    rule: ChoiceRule | None
    """
    Why it runs; none when it is skipped.
    """

    changed_file: PurePosixPath | None = None
    """
    The changed file that decided it, when one did.
    """


@dataclass(frozen=True, kw_only=True)
class SuiteSelection:
    """
    The suites a set of changed files can make pass or fail: those holding a changed
    file in their own areas or their declared reads, and those reading through git.
    """

    run: SuiteRun
    """
    The run whose suites are chosen from.
    """

    changed_files: tuple[PurePosixPath, ...] | None
    """
    The changed files that choose the suites, relative to the workspace's root; none
    when they could not be listed, which runs every suite.
    """

    unread_file: UnreadFile = UnreadFile.RUNS_EVERY_SUITE
    """
    What a changed file no suite reads runs.
    """

    rule_text_modules: tuple[PurePosixPath, ...] = ()
    """
    The changed modules of rules the instructions generated from them stand for in
    :attr:`changed_files`, as nothing but the rules' texts changed.
    """

    @cached_property
    def affected(self) -> AffectedDistributions:
        """
        The distributions of the run's workspace, which give each suite's own areas.
        """
        return AffectedDistributions(workspace=self.run.workspace)

    @classmethod
    def since(
        cls, *, revision: str, run: SuiteRun, unread_file: UnreadFile
    ) -> SuiteSelection:
        """
        :return: The selection for the files changed since *revision*. Where only prose
            and the rules' texts changed, the instructions generated from the rules
            choose in place of the rules' modules.
        """
        root = run.workspace.root
        changed_files = cls.changed_files_since(revision=revision, root=root)
        selection = cls(run=run, changed_files=changed_files, unread_file=unread_file)
        prose = [
            path for path in changed_files or () if path.suffix == ProseSuffix.MARKDOWN
        ]
        others = tuple(path for path in changed_files or () if path not in prose)
        change = RuleTextChange(revision=revision, root=root)
        if not others or not all(
            change.changes_only_texts(path=path) for path in others
        ):
            return selection
        instructions = PurePosixPath(ProjectLocation.AGENTS_INSTRUCTIONS.as_posix())
        return replace(
            selection,
            changed_files=tuple(dict.fromkeys((*prose, instructions))),
            rule_text_modules=others,
        )

    @staticmethod
    def changed_files_since(
        *, revision: str, root: Path
    ) -> tuple[PurePosixPath, ...] | None:
        """
        :return: The files changed between *revision*'s merge base with ``HEAD`` and
            ``HEAD``, in git's order; none when git cannot list them.
        """
        listed = subprocess.run(
            (
                LocatedProgram.GIT,
                GitSubcommand.DIFF,
                GitOption.NAME_ONLY,
                GitOption.NO_RENAMES,
                GitOption.NUL_TERMINATED,
                f"{revision}...{SymbolicReference.HEAD}",
            ),
            cwd=root,
            env=GitCheckoutVariable.environment_in(working_directory=root),
            capture_output=True,
            encoding="utf-8",
        )
        if listed.returncode:
            return None
        return tuple(
            PurePosixPath(text) for text in listed.stdout.split(PATH_SEPARATOR) if text
        )

    @cached_property
    def whole_run_cause(self) -> str | None:
        """
        Why every suite runs, in words; none when the changed files choose.
        """
        if self.changed_files is None:
            return "the changed files could not be listed"
        if not self.changed_files:
            return "no file changed"
        shared = next(
            (
                path
                for path in self.changed_files
                if self.changes_every_suite(path=path)
            ),
            None,
        )
        if shared is not None:
            return f"`{shared}` changes what every suite installs or runs with"
        unread = next(
            (
                path
                for path in self.changed_files
                if not self.read_by_a_suite(path=path)
            ),
            None,
        )
        if unread is None or self.unread_file is UnreadFile.RUNS_NO_SUITE:
            return None
        return f"no suite is recorded reading `{unread}`"

    def read_by_a_suite(self, *, path: PurePosixPath) -> bool:
        """
        :return: Whether a suite has *path* in its own areas or its declared reads.
        """
        return any(
            self.reads_by_record(suite=suite, path=path) is not None
            for suite in self.run.suites
        )

    def reads_by_record(
        self, *, suite: PytestSuite, path: PurePosixPath
    ) -> ChoiceRule | None:
        """
        :return: Why *suite* reads *path* by its record: in its own areas or its
            declared reads; none when it does not.
        """
        own_areas = self.affected.own_areas(distribution=suite.distribution)
        if any(path.is_relative_to(area) for area in own_areas):
            return ChoiceRule.OWN_AREA
        declared = self.run.declared_reads_of(suite=suite)
        if any(path.is_relative_to(read) for read in declared.paths):
            return ChoiceRule.DECLARED_READ
        return None

    @staticmethod
    def changes_every_suite(*, path: PurePosixPath) -> bool:
        """
        :return: Whether *path* is a ``pyproject.toml`` or within a
            :class:`~basstler.locations.WholeRunLocation`.
        """
        return path.name == WorkspaceLocation.METADATA.name or any(
            path.is_relative_to(location.as_posix()) for location in WholeRunLocation
        )

    @cached_property
    def choices(self) -> tuple[SuiteChoice, ...]:
        """
        Whether each suite runs, and why.
        """
        return tuple(self.choice_of(suite=suite) for suite in self.run.suites)

    @property
    def skipped_suite_directories(self) -> tuple[PurePosixPath, ...]:
        """
        The directory of each suite that does not run, in the run's order.
        """
        return tuple(
            self.run.suite_directory(suite=choice.suite)
            for choice in self.choices
            if not choice.rule
        )

    @property
    def chosen_suites(self) -> tuple[PytestSuite, ...]:
        """
        The suites that run, in the run's order.
        """
        return tuple(choice.suite for choice in self.choices if choice.rule)

    @property
    def fits_one_shard(self) -> bool:
        """
        Whether one shard runs every chosen suite within its time limit: all of them
        together do, but for the suite of the distribution installing every other.
        """
        meta_package = self.run.workspace.distribution_directories[
            Distribution.META_PACKAGE
        ]
        return all(
            suite.tests != meta_package / WorkspaceLocation.TESTS
            for suite in self.chosen_suites
        )

    def choice_of(self, *, suite: PytestSuite) -> SuiteChoice:
        """
        :return: Whether *suite* runs for the changed files, and why.
        """
        if self.whole_run_cause is not None:
            return SuiteChoice(suite=suite, rule=ChoiceRule.WHOLE_RUN)
        if self.run.declared_reads_of(suite=suite).git:
            return SuiteChoice(suite=suite, rule=ChoiceRule.READS_THROUGH_GIT)
        for path in self.changed_files:
            rule = self.reads_by_record(suite=suite, path=path)
            if rule is not None:
                return SuiteChoice(suite=suite, rule=rule, changed_file=path)
        return SuiteChoice(suite=suite, rule=None)

    def report(self) -> str:
        """
        :return: Each suite, whether it runs and why, in Markdown.
        """
        if self.whole_run_cause is not None:
            return f"### Every suite runs\n\nAs {self.whole_run_cause}.\n\n"
        modules = ", ".join(f"`{path}`" for path in self.rule_text_modules)
        only_texts = (
            f"Only the rules' texts changed in {modules}, which counts as a change to "
            f"`{ProjectLocation.AGENTS_INSTRUCTIONS.as_posix()}`, generated from them."
        )
        rows = [
            f"| `{self.run.suite_directory(suite=choice.suite)}` | "
            f"{'runs' if choice.rule else 'skipped'} | "
            f"{self.reason_of(choice=choice)} |"
            for choice in self.choices
        ]
        lines = [
            "### Suites chosen for this change",
            "",
            *((only_texts, "") if modules else ()),
            "| Suite | Runs | Why |",
            "|---|---|---|",
            *rows,
        ]
        return "\n".join(lines) + "\n\n"

    @staticmethod
    def reason_of(*, choice: SuiteChoice) -> str:
        """
        :return: Why *choice*'s suite runs or is skipped, in words.
        """
        if choice.rule is None:
            return "no changed file is in its own areas or its declared reads"
        if choice.changed_file is None:
            return choice.rule
        return f"{choice.rule}: `{choice.changed_file}`"


# %% the suites a run failed in, as its GitHub Actions job names them


class WorkflowCommandPart(StrEnum):
    """
    The texts a workflow command is written with, which GitHub Actions reads from a
    job's output.
    """

    ERROR = "::error"
    TITLE = " title="
    MESSAGE = "::"


class AnnotationTitle(StrEnum):
    """
    The titles of the annotations a run of the suites leaves on its job.
    """

    FAILED_SUITES = "Suites failed"


SUITE_SEPARATOR = " "
"""
What separates the suites an annotation names.
"""


@dataclass(frozen=True, kw_only=True)
class FailedSuites:
    """
    The suites a run's tests failed in, as one error annotation of its job names them.
    """

    suite_directories: tuple[PurePosixPath, ...]
    """
    The directory of each failed suite, relative to the workspace's root.
    """

    @classmethod
    def from_annotation_message(cls, *, message: str) -> FailedSuites:
        """
        :return: The suites the :attr:`message` of an annotation names.
        """
        return cls(
            suite_directories=tuple(map(PurePosixPath, message.split(SUITE_SEPARATOR)))
        )

    @property
    def message(self) -> str:
        """
        What the annotation says: the suites' directories.
        """
        return SUITE_SEPARATOR.join(map(str, self.suite_directories))

    @property
    def workflow_command(self) -> str:
        """
        The line that, printed in a job, leaves the annotation on it.
        """
        return (
            f"{WorkflowCommandPart.ERROR}{WorkflowCommandPart.TITLE}"
            f"{AnnotationTitle.FAILED_SUITES}{WorkflowCommandPart.MESSAGE}{self.message}"
        )


# %% the command

app = App(help=__doc__)
"""
The command.
"""


@app.default
def print_affected_directories(*, changed_since: str, root: Path = Path()) -> None:
    """
    Print the directory of each distribution whose tests the files changed since a
    revision can affect, each with a trailing slash, on one line; every distribution's
    when git cannot list them.

    :param changed_since: The revision.
    :param root: The workspace's root.
    """
    selection = SuiteSelection.since(
        revision=changed_since,
        run=SuiteRun(workspace=Workspace(root=root.resolve())),
        unread_file=PULL_REQUEST_UNREAD_FILE,
    )
    affected = selection.affected
    directories = (
        affected.directories.values()
        if selection.changed_files is None
        else affected.find_affected_directories(paths=selection.changed_files)
    )
    logger.info(" ".join(f"{directory.as_posix()}/" for directory in directories))


@app.command(name="run")
def run_suites(
    *pytest_arguments: str,
    resolution: Resolution = Resolution.LOCKED,
    python_version: str | None = None,
    browser_system_dependencies: bool = False,
    record_reads: Path | None = None,
    changed_since: str | None = None,
    unread_file: UnreadFile = UnreadFile.RUNS_EVERY_SUITE,
    root: Path = Path(),
) -> None:
    """
    Run every suite in its own environment and process, and exit with a failure when one
    failed, naming it here and in the GitHub Actions job summary.

    :param pytest_arguments: What every suite's pytest is called with, after ``--``.
    :param resolution: The versions each environment installs.
    :param python_version: The Python each environment is made with.
    :param browser_system_dependencies: Install the system packages the browser needs.
    :param record_reads: Trace each suite and write the record of the repository paths
        it reads into this directory.
    :param changed_since: Run only the suites the files changed since this revision
        can affect, naming each suite run or skipped and why.
    :param unread_file: What a changed file no suite reads runs, with *changed_since*.
    :param root: The workspace's root.
    """
    settings = {
        "workspace": Workspace(root=root.resolve()),
        "resolution": resolution,
        "python_version": python_version,
        "browser_system_dependencies": browser_system_dependencies,
        "pytest_arguments": pytest_arguments,
    }
    if record_reads is not None:
        record_reads.mkdir(parents=True, exist_ok=True)
    run = (
        SuiteRun(**settings)
        if record_reads is None
        else TracedSuiteRun(**settings, record_directory=record_reads)
    )
    suites = run.suites
    if changed_since is not None:
        selection = SuiteSelection.since(
            revision=changed_since, run=run, unread_file=unread_file
        )
        report = selection.report()
        logger.info(report)
        append_to_summary(report)
        suites = selection.chosen_suites
    failed = run.failed_suites(suites=suites)
    if not failed.suite_directories:
        return
    report = f"Tests failed for: {failed.message}"
    logger.error(report)
    append_to_summary(f"{report}\n")
    if GitHubActionsVariable.ACTIONS.is_true():
        logger.info(failed.workflow_command)
    sys.exit(SuiteRunExitCode.SUITES_FAILED)


@app.command(name="fits-one-shard")
def print_whether_one_shard_fits(
    *,
    changed_since: str,
    unread_file: UnreadFile = UnreadFile.RUNS_EVERY_SUITE,
    root: Path = Path(),
) -> None:
    """
    Print ``true`` when one shard is enough for the suites the files changed since a
    revision can affect, and ``false`` when they need every shard.

    :param changed_since: The revision.
    :param unread_file: What a changed file no suite reads runs.
    :param root: The workspace's root.
    """
    selection = SuiteSelection.since(
        revision=changed_since,
        run=SuiteRun(workspace=Workspace(root=root.resolve())),
        unread_file=unread_file,
    )
    logger.info(json.dumps(selection.fits_one_shard))


@app.command(name="join-reads")
def join_reads(directory: Path, *, shard_count: int, root: Path = Path()) -> None:
    """
    Report what each suite read, joined from the records of every shard, here and in the
    GitHub Actions job summary, name each suite reading what it does not declare, and
    exit with a failure naming each suite whose reads a missing record lost.

    :param directory: The directory holding each shard's directory of records.
    :param shard_count: How many shards the recording ran as.
    :param root: The workspace's root.
    """
    run = SuiteRun(workspace=Workspace(root=root.resolve()))
    affected = AffectedDistributions(workspace=run.workspace)
    shards = RecordedShards(directory=directory, shard_count=shard_count)
    lost = []
    undeclared = []
    for suite in run.suites:
        named = f"`{run.suite_directory(suite=suite)}`"
        record = shards.joined_record(suite_directory=run.suite_directory(suite=suite))
        if record is None:
            lost.append(named)
            continue
        own_areas = affected.own_areas(distribution=suite.distribution)
        declared = run.declared_reads_of(suite=suite)
        if declared.leaves_undeclared(record=record, own_areas=own_areas):
            undeclared.append(named)
        report = record.report(own_areas=own_areas, declared=declared)
        logger.info(report)
        append_to_summary(report)
    if undeclared:
        report = (
            "Reads no `[tool.basstler.suite-reads]` declares, by: "
            f"{' '.join(undeclared)}"
        )
        logger.warning(report)
        append_to_summary(f"{report}\n")
    if not lost:
        return
    report = (
        "Reads lost, as a shard wrote no record of what they read or did not run all "
        f"their tests: {' '.join(lost)}"
    )
    logger.error(report)
    append_to_summary(f"{report}\n")
    sys.exit(ReadsJoinExitCode.RECORDS_LOST)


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
