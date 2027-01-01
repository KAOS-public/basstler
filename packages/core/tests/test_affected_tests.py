"""
Tests for choosing the distributions whose tests a change can affect.
"""

from __future__ import annotations

import os
import py_compile
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum, StrEnum
from pathlib import Path, PurePosixPath

import pytest

from basstler.affected_tests import (
    AffectedDistributions,
    BackgroundInstaller,
    PytestExitStatus,
    PytestSuite,
    PytestWord,
    PlaywrightWord,
    PythonWord,
    Resolution,
    SuiteEnvironment,
    SuiteInstallation,
    SuiteRun,
    AnnotationTitle,
    ChoiceRule,
    FailedSuites,
    ReadsJoinExitCode,
    SuiteRunExitCode,
    SuiteSelection,
    UnreadFile,
    TracedSuiteRun,
    UvWord,
    join_reads,
    print_affected_directories,
    print_whether_one_shard_fits,
    run_suites,
)
from basstler.bash import LocatedProgram
from basstler.environment import (
    EnvironmentFlag,
    GitCheckoutVariable,
    GitHubActionsVariable,
    PythonVariable,
)
from basstler.git_configuration import GitConfigurationKey
from basstler.git_option import GitOption
from basstler.git_reference import SymbolicReference
from basstler.git_subcommand import GitSubcommand
from basstler.text_file import TextFile
from basstler.locations import ProjectLocation, WorkspaceLocation
from basstler.package_map import Distribution, Workspace
from basstler.program_call import ProgramCall
from basstler.suite_reads import (
    DeclaredReads,
    ReadTracer,
    SuiteReads,
    SuiteRecord,
    TracedRun,
)

from basstler_testing.constants.paths import (
    RepositoryLocation,
    RuleTextChangeFile,
    SuiteInstallProgram,
)
from basstler_testing.process_tracing import CANNOT_TRACE


@pytest.fixture(scope="module")
def affected() -> AffectedDistributions:
    """
    The selection over this repository's own workspace.
    """
    return AffectedDistributions(
        workspace=Workspace(root=RepositoryLocation.ROOT.value)
    )


def file_of(affected: AffectedDistributions, distribution: Distribution, *parts: str):
    """
    :return: A file of *distribution*, relative to the workspace's root.
    """
    return PurePosixPath(affected.directories[distribution].as_posix(), *parts)


# %% a distribution's own files


def test_a_change_to_a_distributions_code_affects_it_and_every_one_depending_on_it(
    affected: AffectedDistributions,
):
    """
    The plan site's code is imported by the meta package's tests too, so both run.
    """
    changed = file_of(
        affected, Distribution.HUB, WorkspaceLocation.PACKAGE_SOURCE.as_posix(), "a.py"
    )

    assert affected.find_affected_directories(paths=[changed]) == [
        affected.directories[Distribution.META_PACKAGE],
        affected.directories[Distribution.HUB],
    ]


def test_a_change_to_a_distributions_tests_affects_only_it(
    affected: AffectedDistributions,
):
    """
    No other distribution runs another's tests.
    """
    changed = file_of(
        affected, Distribution.HUB, WorkspaceLocation.TESTS.as_posix(), "test_a.py"
    )

    assert affected.find_affected_directories(paths=[changed]) == [
        affected.directories[Distribution.HUB]
    ]


def test_a_change_to_the_foundation_affects_every_distribution_built_on_it(
    affected: AffectedDistributions,
):
    """
    Every distribution but the hatch hook they are built with imports the core.
    """
    changed = file_of(
        affected, Distribution.CORE, WorkspaceLocation.PACKAGE_SOURCE.as_posix(), "a.py"
    )

    assert affected.find_affected_directories(paths=[changed]) == [
        directory
        for distribution, directory in affected.directories.items()
        if distribution is not Distribution.BUILD
    ]


def test_a_change_to_a_distributions_code_affects_every_suite_whose_test_group_installs_it(
    affected: AffectedDistributions,
):
    """
    The meta package's tests import the packaging code through their ``dev`` group
    alone, so a change to it must run them.
    """
    changed = file_of(
        affected,
        Distribution.PACKAGING,
        WorkspaceLocation.PACKAGE_SOURCE.as_posix(),
        "a.py",
    )

    assert affected.directories[
        Distribution.META_PACKAGE
    ] in affected.find_affected_directories(paths=[changed])


# %% files outside the distributions


@pytest.mark.parametrize(
    "changed",
    [
        PurePosixPath(WorkspaceLocation.TEST_SUPPORT.as_posix(), "fixtures.py"),
        PurePosixPath(".github", "workflows", "tests.yml"),
        PurePosixPath("plugin", "hooks", "session-start.sh"),
        PurePosixPath(WorkspaceLocation.LOCK.as_posix()),
        PurePosixPath(WorkspaceLocation.TEST_SUPPORT.as_posix(), "notes.md"),
    ],
    ids=str,
)
def test_a_shared_file_affects_every_distribution(
    affected: AffectedDistributions, changed: PurePosixPath
):
    """
    The tests of most distributions read the workflows, the plugin and the shared
    helpers, so a change to any of them runs every distribution's tests.
    """
    assert affected.find_affected_directories(paths=[changed]) == list(
        affected.directories.values()
    )


@pytest.mark.parametrize(
    "changed",
    [
        PurePosixPath("docs", "SETUP.md"),
        PurePosixPath("plugin", "skills", "plan-create", "plan-schema.md"),
        PurePosixPath("README.md"),
    ],
    ids=str,
)
def test_prose_outside_the_distributions_affects_none(
    affected: AffectedDistributions, changed: PurePosixPath
):
    """
    No test runs differently on Windows for a change to documentation.
    """
    assert affected.find_affected_directories(paths=[changed]) == []


# %% running every suite


@pytest.fixture(scope="module")
def suite_run(affected: AffectedDistributions) -> SuiteRun:
    """
    A run of this workspace's suites at the lowest versions allowed, on a named Python,
    with arguments for pytest.
    """
    return SuiteRun(
        workspace=affected.workspace,
        resolution=Resolution.LOWEST_DIRECT,
        python_version="3.12",
        pytest_arguments=("-x",),
    )


def test_each_distributions_tests_run_in_the_environment_of_that_distribution(
    suite_run: SuiteRun,
):
    """
    A suite sees only its distribution and what that distribution lists for it.
    """
    assert suite_run.suites[:-1] == tuple(
        PytestSuite(
            tests=directory / WorkspaceLocation.TESTS, distribution=distribution
        )
        for distribution, directory in (
            suite_run.workspace.distribution_directories.items()
        )
    )


def test_the_shared_helpers_tests_run_in_the_environment_holding_every_distribution(
    suite_run: SuiteRun,
):
    """
    The helpers serve every distribution's tests, so their own run beside all of them.
    """
    assert suite_run.suites[-1] == PytestSuite(
        tests=suite_run.workspace.root / WorkspaceLocation.TEST_SUPPORT,
        distribution=Distribution.META_PACKAGE,
    )


def test_a_suites_environment_installs_its_distribution_as_the_run_resolves_it(
    suite_run: SuiteRun,
):
    """
    The oldest Python runs at the lowest versions allowed, so a lower bound is tested.
    """
    suite = PytestSuite(tests=Path("tests"), distribution=Distribution.HUB)

    assert suite_run.sync_call(distribution=suite.distribution).words == (
        UvWord.PROGRAM,
        UvWord.SYNC,
        *Resolution.LOWEST_DIRECT.value,
        UvWord.PACKAGE,
        Distribution.HUB,
        UvWord.PYTHON,
        suite_run.python_version,
    )


def test_a_suite_runs_in_parallel_with_the_runs_own_arguments(suite_run: SuiteRun):
    """
    The arguments reach pytest after the suite's directory, so they can choose a shard.
    """
    suite = PytestSuite(tests=Path("tests"), distribution=Distribution.HUB)
    interpreter = suite_run.environment_of(distribution=Distribution.HUB).interpreter

    assert suite_run.pytest_call(suite=suite).words == (
        str(interpreter),
        PythonWord.MODULE,
        PytestWord.MODULE,
        str(suite.tests),
        PytestWord.PROCESSES,
        PytestWord.ONE_PER_PROCESSOR,
        PytestWord.DISTRIBUTION,
        PytestWord.TAKING_WAITING_TESTS,
        *suite_run.pytest_arguments,
    )


def test_every_suite_has_an_environment_of_its_own(suite_run: SuiteRun):
    """
    Two suites never share the packages one of them installed.
    """
    environments = {
        suite_run.environment_of(distribution=suite.distribution).directory
        for suite in suite_run.suites
    }

    assert len(environments) == len(suite_run.workspace.distribution_directories)


@pytest.mark.parametrize(
    ("status", "passes"),
    [
        (PytestExitStatus.ALL_PASSED, True),
        (PytestExitStatus.NO_TESTS_COLLECTED, False),
        (PytestExitStatus.TESTS_FAILED, False),
        (PytestExitStatus.INTERRUPTED, False),
    ],
    ids=str,
)
def test_a_suite_collecting_no_tests_fails(status, passes):
    """
    The split leaves a shard it emptied on purpose with the status for a pass, so
    nothing collected is a suite with no tests, or a shard that lost its own.
    """
    assert PytestExitStatus.passes(status=status) is passes


# %% a suite that fails


@dataclass(kw_only=True)
class CallsFailingOne:
    """
    Stands in for :func:`subprocess.run`: records every call and fails the one whose
    words are :attr:`failing`, so no environment is installed and no test runs.
    """

    failing: tuple[str, ...]
    """
    The words of the call that fails.
    """

    made: list[tuple[str, ...]] = field(default_factory=list)
    """
    The words of every call, in the order made.
    """

    def __call__(
        self, words: Sequence[str], **_: object
    ) -> subprocess.CompletedProcess[str]:
        self.made.append(tuple(words))
        status = (
            PytestExitStatus.TESTS_FAILED
            if tuple(words) == self.failing
            else PytestExitStatus.ALL_PASSED
        )
        return subprocess.CompletedProcess(words, status, stdout="")


@pytest.fixture
def hub_suite(suite_run: SuiteRun) -> PytestSuite:
    """
    The plan site's suite, whose environment installs Playwright.
    """
    (suite,) = (
        suite for suite in suite_run.suites if suite.distribution is Distribution.HUB
    )
    return suite


@pytest.fixture
def fake_installed_playwright(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Every suite's environment holds Playwright, whatever is installed.
    """
    monkeypatch.setattr(SuiteEnvironment, "has_playwright", property(lambda _: True))


@pytest.fixture
def without_playwright(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    No suite's environment holds Playwright, whatever is installed.
    """
    monkeypatch.setattr(SuiteEnvironment, "has_playwright", property(lambda _: False))


def stub_calls(
    monkeypatch: pytest.MonkeyPatch, failing: tuple[str, ...]
) -> CallsFailingOne:
    """
    :return: The stand-in now answering every call the suites and their installs make.
    """
    calls = CallsFailingOne(failing=failing)
    monkeypatch.setattr(subprocess, "run", calls)
    stub_installs(monkeypatch, calls)
    return calls


def stub_installs(
    monkeypatch: pytest.MonkeyPatch,
    calls: Callable[[Sequence[str]], subprocess.CompletedProcess[str]],
) -> None:
    """
    Have *calls* answer every installing program instead of starting it.
    """

    def answer(
        _: BackgroundInstaller, *, call: ProgramCall, variables: Mapping[str, str]
    ) -> SuiteInstallation:
        """
        Stand in for :meth:`BackgroundInstaller.run_program`.
        """
        return SuiteInstallation(
            succeeded=calls(call.words).returncode == PytestExitStatus.ALL_PASSED,
            output="",
        )

    monkeypatch.setattr(BackgroundInstaller, "run_program", answer)


def failure_of(run: SuiteRun, suite: PytestSuite) -> FailedSuites:
    """
    :return: What *run* answers when *suite* alone failed.
    """
    return FailedSuites(suite_directories=(run.suite_directory(suite=suite),))


@pytest.mark.usefixtures("fake_installed_playwright")
def test_a_failed_install_fails_its_suite_before_its_tests_start(
    suite_run: SuiteRun, hub_suite: PytestSuite, monkeypatch: pytest.MonkeyPatch
):
    """
    Tests that never ran must never read as passed.
    """
    sync = suite_run.sync_call(distribution=hub_suite.distribution).words
    calls = stub_calls(monkeypatch, sync)

    assert suite_run.failed_suites(suites=[hub_suite]) == failure_of(
        suite_run, hub_suite
    )
    assert calls.made == [sync]


@pytest.mark.usefixtures("fake_installed_playwright")
def test_a_failed_browser_install_fails_its_suite(
    suite_run: SuiteRun, hub_suite: PytestSuite, monkeypatch: pytest.MonkeyPatch
):
    """
    The page tests cannot run without their browser.
    """
    browser = suite_run.browser_call(distribution=hub_suite.distribution).words
    calls = stub_calls(monkeypatch, browser)

    assert suite_run.failed_suites(suites=[hub_suite]) == failure_of(
        suite_run, hub_suite
    )
    assert calls.made == [
        suite_run.sync_call(distribution=hub_suite.distribution).words,
        browser,
    ]


@pytest.mark.usefixtures("fake_installed_playwright")
def test_a_failed_suite_fails_the_run_and_is_named_in_the_job_summary(
    suite_run: SuiteRun,
    hub_suite: PytestSuite,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    """
    A shard that hides a failed suite would pass the pull request.
    """
    command_run = SuiteRun(workspace=suite_run.workspace)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv(GitHubActionsVariable.STEP_SUMMARY, str(summary))
    stub_calls(monkeypatch, command_run.pytest_call(suite=hub_suite).words)

    with pytest.raises(SystemExit) as exit_status:
        run_suites(root=command_run.workspace.root)

    assert exit_status.value.code == SuiteRunExitCode.SUITES_FAILED
    assert (
        hub_suite.tests.relative_to(command_run.workspace.root).as_posix()
        in TextFile(path=summary).read()
    )


@pytest.mark.parametrize(
    ("in_actions", "annotated"), [(EnvironmentFlag.TRUE, True), (None, False)]
)
@pytest.mark.usefixtures("fake_installed_playwright")
def test_a_failed_suite_is_named_in_an_annotation_of_the_actions_job(
    suite_run: SuiteRun,
    hub_suite: PytestSuite,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    in_actions,
    annotated,
):
    """
    The issue reporting the default branch's failure reads which suites failed from the
    job's annotations; outside GitHub Actions nothing is printed for it.
    """
    command_run = SuiteRun(workspace=suite_run.workspace)
    if in_actions is None:
        monkeypatch.delenv(GitHubActionsVariable.ACTIONS, raising=False)
    else:
        monkeypatch.setenv(GitHubActionsVariable.ACTIONS, in_actions)
    stub_calls(monkeypatch, command_run.pytest_call(suite=hub_suite).words)

    with pytest.raises(SystemExit):
        run_suites(root=command_run.workspace.root)

    annotation = FailedSuites(
        suite_directories=(command_run.suite_directory(suite=hub_suite),)
    )
    assert (
        annotation.workflow_command in capsys.readouterr().out.splitlines()
    ) == annotated


def test_the_annotation_is_titled_and_says_which_suites_failed():
    """
    GitHub reads ``::error title=<title>::<message>`` from a job's output as an error
    annotation.
    """
    failed = FailedSuites(suite_directories=(PurePosixPath("packages/hub/tests"),))

    assert failed.workflow_command == (
        f"::error title={AnnotationTitle.FAILED_SUITES}::{failed.message}"
    )


def test_an_annotations_message_reads_back_as_the_failed_suites():
    """
    ``packages/hub/tests`` and ``test_support`` failed.
    """
    failed = FailedSuites(
        suite_directories=(
            PurePosixPath("packages/hub/tests"),
            PurePosixPath("test_support"),
        )
    )
    assert FailedSuites.from_annotation_message(message=failed.message) == failed


@pytest.mark.usefixtures("fake_installed_playwright")
def test_a_failed_suite_leaves_every_other_suite_to_run(
    suite_run: SuiteRun, hub_suite: PytestSuite, monkeypatch: pytest.MonkeyPatch
):
    """
    One run reports every suite that fails, not only the first.
    """
    command_run = SuiteRun(workspace=suite_run.workspace)
    calls = stub_calls(monkeypatch, command_run.pytest_call(suite=hub_suite).words)

    with pytest.raises(SystemExit):
        run_suites(root=command_run.workspace.root)

    assert [words for words in calls.made if PytestWord.MODULE in words] == [
        command_run.pytest_call(suite=suite).words for suite in command_run.suites
    ]


# %% a suite of another checkout than the current directory


@pytest.fixture
def elsewhere(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """
    The current directory, which is outside the workspace whose suites run.
    """
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.mark.usefixtures("elsewhere", "without_playwright")
def test_a_suites_environment_is_installed_in_the_workspace_it_belongs_to(
    suite_run: SuiteRun,
    hub_suite: PytestSuite,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    ``uv`` installs the code of the checkout it is started in, so started elsewhere the
    suite would pass or fail for another checkout's code.
    """
    printing_directory = ProgramCall(
        program=sys.executable,
        arguments=(str(SuiteInstallProgram.PRINTING_DIRECTORY.value),),
    )
    monkeypatch.setattr(SuiteRun, "sync_call", lambda *_, **__: printing_directory)
    monkeypatch.setattr(
        SuiteRun, "pytest_status", lambda *_, **__: PytestExitStatus.ALL_PASSED
    )

    suite_run.failed_suites(suites=[hub_suite])

    assert str(suite_run.workspace.root) in capsys.readouterr().out.splitlines()


@pytest.mark.usefixtures("elsewhere")
def test_a_suite_runs_in_the_workspace_it_belongs_to(
    suite_run: SuiteRun, hub_suite: PytestSuite, monkeypatch: pytest.MonkeyPatch
):
    """
    Pytest is started in the suite's own checkout.
    """
    directories: list[Path] = []

    def run(
        words: Sequence[str], *, env: Mapping[str, str], cwd: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        """
        Stand in for :func:`subprocess.run`: record the directory the call starts in.
        """
        directories.append(cwd or Path.cwd())
        return subprocess.CompletedProcess(words, PytestExitStatus.ALL_PASSED)

    monkeypatch.setattr(subprocess, "run", run)

    suite_run.pytest_status(suite=hub_suite, variables={})

    assert directories == [suite_run.workspace.root]


@pytest.fixture(scope="module")
def scratch_suite_run(
    suite_run: SuiteRun, tmp_path_factory: pytest.TempPathFactory
) -> SuiteRun:
    """
    A run of the same suites in a git repository of its own, holding every
    ``pyproject.toml`` of this workspace.
    """
    source = suite_run.workspace.root
    root = tmp_path_factory.mktemp("workspace").resolve()
    for metadata in (
        source / WorkspaceLocation.METADATA,
        *(
            directory / WorkspaceLocation.METADATA
            for directory in suite_run.workspace.package_directories
        ),
    ):
        copy = root / metadata.relative_to(source)
        copy.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=copy).write(text=TextFile(path=metadata).read())
    for directory in suite_run.workspace.package_directories:
        (root / directory.relative_to(source) / WorkspaceLocation.PACKAGE_SOURCE).mkdir(
            parents=True
        )
    subprocess.run(
        [
            LocatedProgram.GIT,
            GitSubcommand.INITIALIZE,
            GitOption.QUIET,
            root.as_posix(),
        ],
        check=True,
    )
    return replace(suite_run, workspace=Workspace(root=root))


@pytest.fixture
def scratch_hub_suite(scratch_suite_run: SuiteRun) -> PytestSuite:
    """
    The plan site's suite in the repository of :func:`scratch_suite_run`.
    """
    return suite_of(scratch_suite_run, "packages/hub/tests")


@pytest.mark.usefixtures("elsewhere")
def test_a_traced_suite_runs_in_the_workspace_it_belongs_to(
    scratch_suite_run: SuiteRun,
    scratch_hub_suite: PytestSuite,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    """
    Recording what a suite reads changes nothing about where it runs.
    """
    root = PurePosixPath(scratch_suite_run.workspace.root.as_posix())
    directories: list[Path] = []

    def trace(_: ReadTracer, call, variables, directory) -> TracedRun:
        """
        Stand in for :meth:`ReadTracer.run`: record the directory the call starts in.
        """
        directories.append(directory)
        return TracedRun(
            exit_status=PytestExitStatus.ALL_PASSED,
            reads=SuiteReads(root=root, start_directory=root),
        )

    monkeypatch.setattr(ReadTracer, "run", trace)
    run = TracedSuiteRun(
        workspace=scratch_suite_run.workspace, record_directory=tmp_path
    )

    run.pytest_status(suite=scratch_hub_suite, variables={})

    assert directories == [scratch_suite_run.workspace.root]


# %% environments installed ahead


@dataclass(kw_only=True)
class CallsHoldingFirstSuite:
    """
    Stands in for :func:`subprocess.run`: the first suite's tests go on until every
    environment is installed, or give up and fail.
    """

    installing: set[tuple[str, ...]]
    """
    The words of the installs still to be made.
    """

    all_installed: threading.Event = field(default_factory=threading.Event)
    """
    Set once :attr:`installing` is empty.
    """

    def __call__(
        self, words: Sequence[str], **_: object
    ) -> subprocess.CompletedProcess[str]:
        """
        Answer an install at once, and a suite's tests once everything is installed.
        """
        if tuple(words) in self.installing:
            self.installing.remove(tuple(words))
            if not self.installing:
                self.all_installed.set()
        elif PytestWord.MODULE in words and not self.all_installed.wait(timeout=10):
            return subprocess.CompletedProcess(words, PytestExitStatus.TESTS_FAILED)
        return subprocess.CompletedProcess(words, PytestExitStatus.ALL_PASSED, "")


@pytest.mark.usefixtures("without_playwright")
def test_every_environment_is_installed_while_the_first_suite_runs(
    suite_run: SuiteRun, monkeypatch: pytest.MonkeyPatch
):
    """
    A shard then waits for the install of the first suite's environment alone.
    """
    installs = {
        suite_run.sync_call(distribution=suite.distribution).words
        for suite in suite_run.suites
    }
    calls = CallsHoldingFirstSuite(installing=set(installs))
    monkeypatch.setattr(subprocess, "run", calls)
    stub_installs(monkeypatch, calls)

    assert suite_run.failed_suites(suites=suite_run.suites) == FailedSuites(
        suite_directories=()
    )


@pytest.mark.usefixtures("without_playwright")
def test_an_environment_two_suites_share_is_installed_once(
    suite_run: SuiteRun, monkeypatch: pytest.MonkeyPatch
):
    """
    Installing into an environment whose tests are running could change them.
    """
    sharing = [
        suite
        for suite in suite_run.suites
        if suite.distribution is Distribution.META_PACKAGE
    ]
    calls = stub_calls(monkeypatch, failing=())

    suite_run.failed_suites(suites=sharing)

    assert len(sharing) == 2
    assert [words for words in calls.made if PytestWord.MODULE not in words] == [
        suite_run.sync_call(distribution=Distribution.META_PACKAGE).words
    ]


# %% the programs installing environments


class JournalEvent(StrEnum):
    """
    What :attr:`SuiteInstallProgram.JOURNALING` writes into its journal.
    """

    STARTED = "started"
    ENDED = "ended"


@dataclass(frozen=True, kw_only=True)
class JournaledRun(SuiteRun):
    """
    A run whose installs are programs that write when they start and end into a journal,
    and whose suites pass without running.
    """

    journal: TextFile
    """
    The journal every install writes into.
    """

    install_seconds: float = 0.0
    """
    How long each install takes.
    """

    def journaling_call(self, *, name: str, seconds: float) -> ProgramCall:
        """
        :return: The call of a program that goes by *name* in the journal and takes
            *seconds*.
        """
        return ProgramCall(
            program=sys.executable,
            arguments=(
                str(SuiteInstallProgram.JOURNALING.value),
                str(self.journal.path),
                name,
                str(seconds),
            ),
        )

    def sync_call(self, *, distribution: Distribution) -> ProgramCall:
        """
        A program that goes by its distribution's name.
        """
        return self.journaling_call(name=distribution, seconds=self.install_seconds)

    def browser_call(self, *, distribution: Distribution) -> ProgramCall:
        """
        A program that goes by the browser's name.
        """
        return self.journaling_call(
            name=PlaywrightWord.BROWSER, seconds=self.install_seconds
        )

    def pytest_status(self, *, suite: PytestSuite, variables: Mapping[str, str]) -> int:
        """
        Pass at once.
        """
        return PytestExitStatus.ALL_PASSED


@dataclass(frozen=True, kw_only=True)
class InterruptedRun(JournaledRun):
    """
    A run the user interrupts during the first suite, once the second install started.
    """

    capture: pytest.CaptureFixture[str]
    """
    What captures the output of the run.
    """

    start_timeout_seconds: float = 30.0
    """
    How long the second install may take to start before the test fails.
    """

    def sync_call(self, *, distribution: Distribution) -> ProgramCall:
        """
        Every install but the first takes longer than the test.
        """
        is_first = distribution is self.suites[0].distribution
        return self.journaling_call(name=distribution, seconds=0.0 if is_first else 5.0)

    def pytest_status(self, *, suite: PytestSuite, variables: Mapping[str, str]) -> int:
        """
        Interrupt once the second install wrote that it started, with what the run had
        printed until then.
        """
        second_start = f"{self.suites[1].distribution} {JournalEvent.STARTED}"
        deadline = time.monotonic() + self.start_timeout_seconds
        while second_start not in self.journal.read().splitlines():
            assert time.monotonic() < deadline, "the second install never started"
            time.sleep(0.01)
        raise KeyboardInterrupt(self.capture.readouterr().out)


@dataclass(frozen=True, kw_only=True)
class Interruption:
    """
    A run that was interrupted while its second environment was being installed.
    """

    run: InterruptedRun
    """
    The run.
    """

    output_before: str
    """
    What the run had printed when it was interrupted.
    """


@pytest.fixture
def journal(tmp_path: Path) -> TextFile:
    """
    An empty journal for the installs of a run.
    """
    journal = TextFile(path=tmp_path / "journal.txt")
    journal.write(text="")
    return journal


@pytest.fixture
def interruption(
    suite_run: SuiteRun,
    journal: TextFile,
    capsys: pytest.CaptureFixture[str],
    without_playwright: None,
) -> Interruption:
    """
    A run of every suite, interrupted.
    """
    run = InterruptedRun(workspace=suite_run.workspace, journal=journal, capture=capsys)
    with pytest.raises(KeyboardInterrupt) as interrupt:
        run.failed_suites(suites=run.suites)
    (output_before,) = interrupt.value.args
    return Interruption(run=run, output_before=output_before)


def test_an_interrupt_ends_the_running_install_and_starts_no_other(
    interruption: Interruption,
):
    """
    The second install never writes that it ended, and no third one starts.
    """
    first, second = (suite.distribution for suite in interruption.run.suites[:2])

    assert interruption.run.journal.read().splitlines() == [
        f"{first} {JournalEvent.STARTED}",
        f"{first} {JournalEvent.ENDED}",
        f"{second} {JournalEvent.STARTED}",
    ]


def test_an_install_is_named_as_it_starts(interruption: Interruption):
    """
    The second install was still running when the run was interrupted, and was named.
    """
    run = interruption.run
    first, second = (suite.distribution for suite in run.suites[:2])

    assert [
        line
        for line in interruption.output_before.splitlines()
        if line.startswith(run.install_announcement(distribution=""))
    ] == [
        run.install_announcement(distribution=first),
        run.install_announcement(distribution=second),
    ]


@pytest.mark.usefixtures("without_playwright")
def test_an_install_starts_only_once_the_one_before_it_ended(
    suite_run: SuiteRun, journal: TextFile
):
    """
    One install at a time leaves the other processors to the tests running meanwhile.
    """
    run = JournaledRun(
        workspace=suite_run.workspace, journal=journal, install_seconds=0.2
    )
    suites = run.suites[:3]

    run.failed_suites(suites=suites)

    assert journal.read().splitlines() == [
        f"{suite.distribution} {event}" for suite in suites for event in JournalEvent
    ]


@pytest.mark.usefixtures("fake_installed_playwright")
def test_everything_the_installs_of_a_suite_print_is_shown(
    suite_run: SuiteRun, journal: TextFile, capsys: pytest.CaptureFixture[str]
):
    """
    A failed install is explained only by what its programs printed on either stream.
    """
    run = JournaledRun(workspace=suite_run.workspace, journal=journal)
    suite = run.suites[0]

    run.failed_suites(suites=[suite])

    printed = capsys.readouterr().out.splitlines()
    assert [line for line in printed if " on standard " in line] == [
        f"{name} on standard {stream}"
        for name in (suite.distribution, PlaywrightWord.BROWSER)
        for stream in ("output", "error")
    ]


def installation_by(program: SuiteInstallProgram) -> SuiteInstallation:
    """
    :return: How installing an environment with *program* ended.
    """
    with BackgroundInstaller() as installer:
        return installer.run_program(
            call=ProgramCall(program=sys.executable, arguments=(str(program.value),)),
            variables=os.environ,
        )


def test_what_an_install_prints_is_kept_in_ascii():
    """
    A Windows console may encode none of a progress bar's characters.
    """
    assert installation_by(
        SuiteInstallProgram.DRAWING_PROGRESS_BAR
    ) == SuiteInstallation(succeeded=True, output="? 100%\n")


def test_an_install_that_exits_with_an_error_did_not_succeed():
    """
    A suite must not run in an environment that is only partly installed.
    """
    assert installation_by(SuiteInstallProgram.FAILING) == SuiteInstallation(
        succeeded=False, output="no such package\n"
    )


# %% a run recording what each suite reads


def test_a_suites_own_areas_are_its_distribution_what_its_tests_install_and_the_helpers(
    affected: AffectedDistributions,
):
    """
    The git suite reads its own files, the core it installs, the shared helpers and the
    workspace's ``pyproject.toml``, which configures its pytest, by its nature.
    """
    assert set(affected.own_areas(distribution=Distribution.GIT)) == {
        PurePosixPath(affected.directories[Distribution.GIT].as_posix()),
        PurePosixPath(affected.directories[Distribution.CORE].as_posix()),
        PurePosixPath(WorkspaceLocation.TEST_SUPPORT.as_posix()),
        PurePosixPath(WorkspaceLocation.METADATA.as_posix()),
    }


def test_a_run_recording_reads_traces_every_suite_and_writes_the_record_of_each(
    suite_run: SuiteRun, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """
    Each suite's pytest runs under the tracer, and its record lands in the directory the
    run is given, for the run joining the shards.
    """
    command_run = SuiteRun(workspace=suite_run.workspace)
    root = PurePosixPath(command_run.workspace.root.as_posix())
    stub_calls(monkeypatch, failing=())
    traced: list[tuple[str, ...]] = []

    def trace(_: ReadTracer, call, variables, directory) -> TracedRun:
        """
        Stand in for :meth:`ReadTracer.run`: record the call and answer a passing run.
        """
        traced.append(call.words)
        return TracedRun(
            exit_status=PytestExitStatus.ALL_PASSED,
            reads=SuiteReads(root=root, start_directory=root),
        )

    monkeypatch.setattr(ReadTracer, "run", trace)
    records = tmp_path / "records"

    run_suites(root=command_run.workspace.root, record_reads=records)

    assert traced == [
        command_run.pytest_call(suite=suite).words for suite in command_run.suites
    ]
    assert sorted(
        SuiteRecord.read(path=path).suite for path in records.iterdir()
    ) == sorted(
        command_run.suite_directory(suite=suite) for suite in command_run.suites
    )


@pytest.mark.parametrize(
    ("status", "ran_every_test"),
    [
        (PytestExitStatus.ALL_PASSED, True),
        (PytestExitStatus.TESTS_FAILED, True),
        (PytestExitStatus.NO_TESTS_COLLECTED, True),
        (PytestExitStatus.INTERRUPTED, False),
        (PytestExitStatus.INTERNAL_ERROR, False),
        (PytestExitStatus.USAGE_ERROR, False),
        (-9, False),
    ],
)
def test_a_record_says_whether_its_pytest_ran_every_test(
    scratch_suite_run: SuiteRun,
    scratch_hub_suite: PytestSuite,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    status,
    ran_every_test,
):
    """
    A failed test still ran, so its suite's reads are whole; a run that stopped before
    its tests, or was killed, read only part of what they read.
    """
    root = PurePosixPath(scratch_suite_run.workspace.root.as_posix())
    monkeypatch.setattr(
        ReadTracer,
        "run",
        lambda *_, **__: TracedRun(
            exit_status=status, reads=SuiteReads(root=root, start_directory=root)
        ),
    )
    run = TracedSuiteRun(
        workspace=scratch_suite_run.workspace, record_directory=tmp_path
    )

    run.pytest_status(suite=scratch_hub_suite, variables={})

    (record,) = (SuiteRecord.read(path=path) for path in tmp_path.iterdir())
    assert record.ran_every_test == ran_every_test


def test_a_traced_suite_writes_no_bytecode(
    scratch_suite_run: SuiteRun,
    scratch_hub_suite: PytestSuite,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    """
    With a source's bytecode cached, Python only looks the source up, which would read
    as a tool's probe; so no suite leaves bytecode for the next one.
    """
    root = PurePosixPath(scratch_suite_run.workspace.root.as_posix())
    seen: list[Mapping[str, str]] = []

    def trace(_: ReadTracer, call, variables, directory) -> TracedRun:
        """
        Stand in for :meth:`ReadTracer.run`: record the variables and answer a passing
        run.
        """
        seen.append(variables)
        return TracedRun(
            exit_status=PytestExitStatus.ALL_PASSED,
            reads=SuiteReads(root=root, start_directory=root),
        )

    monkeypatch.setattr(ReadTracer, "run", trace)
    run = TracedSuiteRun(
        workspace=scratch_suite_run.workspace, record_directory=tmp_path
    )

    run.pytest_status(suite=scratch_hub_suite, variables={})

    (variables,) = seen
    assert variables[PythonVariable.NO_BYTECODE] == EnvironmentFlag.TRUE


def test_a_traced_suite_finds_no_bytecode_cached_before_it(
    scratch_suite_run: SuiteRun,
    scratch_hub_suite: PytestSuite,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    """
    Bytecode left by an earlier run sits beside its source; the suite looks for it in a
    directory of its own, which holds none.
    """
    root = PurePosixPath(scratch_suite_run.workspace.root.as_posix())
    cache_contents: list[list[Path]] = []

    def trace(_: ReadTracer, call, variables, directory) -> TracedRun:
        """
        Stand in for :meth:`ReadTracer.run`: record the bytecode cache's contents.
        """
        cache = Path(variables[PythonVariable.BYTECODE_DIRECTORY])
        cache_contents.append(list(cache.iterdir()))
        return TracedRun(
            exit_status=PytestExitStatus.ALL_PASSED,
            reads=SuiteReads(root=root, start_directory=root),
        )

    monkeypatch.setattr(ReadTracer, "run", trace)
    run = TracedSuiteRun(
        workspace=scratch_suite_run.workspace, record_directory=tmp_path
    )

    run.pytest_status(suite=scratch_hub_suite, variables={})

    assert cache_contents == [[]]


@pytest.mark.skipif(CANNOT_TRACE, reason="this run cannot start a tracer")
def test_a_package_whose_bytecode_is_cached_is_recorded_as_read(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """
    ``import package`` with ``package/__pycache__`` holding its bytecode would only look
    ``package/__init__.py`` up, which reads as a tool's probe; the suite opens it.
    """
    repository = tmp_path / "repository"
    (repository / "package").mkdir(parents=True)
    subprocess.run(
        [
            LocatedProgram.GIT,
            GitSubcommand.INITIALIZE,
            GitOption.QUIET,
            str(repository),
        ],
        check=True,
    )
    source = repository / "package" / "__init__.py"
    TextFile(path=source).write(text="VALUE = 1\n")
    py_compile.compile(str(source), doraise=True)
    suite = PytestSuite(
        tests=repository / WorkspaceLocation.TESTS, distribution=Distribution.HUB
    )
    run = TracedSuiteRun(
        workspace=Workspace(root=repository), record_directory=tmp_path
    )
    monkeypatch.setattr(
        TracedSuiteRun,
        "pytest_call",
        lambda *_, **__: ProgramCall(
            program=sys.executable, arguments=("-c", "import package")
        ),
    )
    monkeypatch.chdir(repository)

    run.pytest_status(suite=suite, variables=dict(os.environ))

    (record,) = (SuiteRecord.read(path=path) for path in tmp_path.glob("*.json"))
    assert PurePosixPath("package/__init__.py") in record.repository_paths


# %% joining the records of the shards


SHARD_COUNT = 4
"""
How many shards the recordings of these tests run as.
"""


@pytest.fixture
def summary(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """
    The GitHub Actions job summary the command writes.
    """
    summary = tmp_path / "summary.md"
    monkeypatch.setenv(GitHubActionsVariable.STEP_SUMMARY, str(summary))
    return summary


def record_every_suite(
    run: SuiteRun, records: Path, shards: range, path: PurePosixPath
) -> None:
    """
    Write, for each of *shards*, a record of every suite having read *path* in it.
    """
    for shard in shards:
        directory = records / f"shard-{shard}"
        directory.mkdir(parents=True)
        for suite in run.suites:
            SuiteRecord(
                suite=run.suite_directory(suite=suite),
                repository_paths=frozenset({path / str(shard)}),
                git_record_paths=frozenset(),
                unplaced_path_count=0,
                ran_every_test=True,
            ).write(directory=directory)


def test_joining_the_shards_reports_every_suite_with_the_reads_of_all_its_shards(
    suite_run: SuiteRun, summary: Path, tmp_path: Path
):
    """
    Each shard of a suite read ``test_support/<shard>``, so the suite read all four, all
    in an area every suite reads by its nature.
    """
    records = tmp_path / "records"
    shared = PurePosixPath(WorkspaceLocation.TEST_SUPPORT.as_posix())
    record_every_suite(suite_run, records, range(SHARD_COUNT), shared)
    affected = AffectedDistributions(workspace=suite_run.workspace)

    join_reads(records, shard_count=SHARD_COUNT, root=suite_run.workspace.root)

    assert TextFile(path=summary).read() == "".join(
        SuiteRecord(
            suite=suite_run.suite_directory(suite=suite),
            repository_paths=frozenset(
                shared / str(shard) for shard in range(SHARD_COUNT)
            ),
            git_record_paths=frozenset(),
            unplaced_path_count=0,
            ran_every_test=True,
        ).report(
            own_areas=affected.own_areas(distribution=suite.distribution),
            declared=suite_run.declared_reads_of(suite=suite),
        )
        for suite in suite_run.suites
    )


def test_undeclared_reads_are_named_without_failing_the_join(
    suite_run: SuiteRun, summary: Path, tmp_path: Path
):
    """
    No suite declares ``never-declared``: each is named in the last line, and the join
    passes, as an undeclared read never stops a release.
    """
    records = tmp_path / "records"
    record_every_suite(
        suite_run, records, range(SHARD_COUNT), PurePosixPath("never-declared")
    )

    join_reads(records, shard_count=SHARD_COUNT, root=suite_run.workspace.root)

    last_line = TextFile(path=summary).read().splitlines()[-1]
    assert [
        f"`{suite_run.suite_directory(suite=suite)}`" in last_line
        for suite in suite_run.suites
    ] == [True] * len(suite_run.suites)


def record_file_of(records: Path, shard: int, suite_directory: PurePosixPath) -> Path:
    """
    :return: The file in which *shard* recorded the suite of *suite_directory*.
    """
    (path,) = (
        path
        for path in (records / f"shard-{shard}").iterdir()
        if SuiteRecord.read(path=path).suite == suite_directory
    )
    return path


def join_outcome(
    suite_run: SuiteRun, records: Path, summary: Path, suite_directory: PurePosixPath
) -> tuple[int, bool, bool]:
    """
    Join *records*, expecting the join to fail.

    :return: The status it exited with, whether the summary reports the suite of
        *suite_directory* as read, and whether its last line names that suite as lost.
    """
    with pytest.raises(SystemExit) as exit_status:
        join_reads(records, shard_count=SHARD_COUNT, root=suite_run.workspace.root)
    text = TextFile(path=summary).read()
    heading = SuiteRecord(
        suite=suite_directory,
        repository_paths=frozenset(),
        git_record_paths=frozenset(),
        unplaced_path_count=0,
        ran_every_test=True,
    ).report(own_areas=(), declared=DeclaredReads())
    return (
        exit_status.value.code,
        heading.splitlines()[0] in text,
        f"`{suite_directory}`" in text.splitlines()[-1],
    )


def test_a_suite_a_shard_has_no_record_of_is_reported_lost_never_as_read_nothing(
    suite_run: SuiteRun, hub_suite: PytestSuite, summary: Path, tmp_path: Path
):
    """
    A shard that timed out during the hub suite wrote no record of it: the hub suite's
    reads are lost, and the join fails.
    """
    records = tmp_path / "records"
    record_every_suite(suite_run, records, range(SHARD_COUNT), PurePosixPath("docs"))
    hub_directory = suite_run.suite_directory(suite=hub_suite)
    record_file_of(records, 2, hub_directory).unlink()

    assert join_outcome(suite_run, records, summary, hub_directory) == (
        ReadsJoinExitCode.RECORDS_LOST,
        False,
        True,
    )


def test_a_suite_whose_tests_a_shard_did_not_all_run_is_reported_lost(
    suite_run: SuiteRun, hub_suite: PytestSuite, summary: Path, tmp_path: Path
):
    """
    A shard whose hub suite stopped at a collection error recorded only what the
    collection read: the hub suite's reads are lost, and the join fails.
    """
    records = tmp_path / "records"
    record_every_suite(suite_run, records, range(SHARD_COUNT), PurePosixPath("docs"))
    hub_directory = suite_run.suite_directory(suite=hub_suite)
    interrupted = record_file_of(records, 2, hub_directory)
    replace(SuiteRecord.read(path=interrupted), ran_every_test=False).write(
        directory=interrupted.parent
    )

    assert join_outcome(suite_run, records, summary, hub_directory) == (
        ReadsJoinExitCode.RECORDS_LOST,
        False,
        True,
    )


def test_a_shard_that_left_no_records_loses_every_suite(
    suite_run: SuiteRun, summary: Path, tmp_path: Path
):
    """
    A shard cancelled before its upload leaves no directory: nothing is reported as
    read.
    """
    records = tmp_path / "records"
    record_every_suite(
        suite_run, records, range(SHARD_COUNT - 1), PurePosixPath("docs")
    )

    with pytest.raises(SystemExit) as exit_status:
        join_reads(records, shard_count=SHARD_COUNT, root=suite_run.workspace.root)

    assert (
        exit_status.value.code,
        [
            line
            for line in TextFile(path=summary).read().splitlines()
            if line.startswith("#")
        ],
    ) == (ReadsJoinExitCode.RECORDS_LOST, [])


# %% choosing the suites a change can affect


def suite_of(run: SuiteRun, directory: str) -> PytestSuite:
    """
    :return: The suite of *run* whose tests are in *directory*.
    """
    (suite,) = (
        suite
        for suite in run.suites
        if run.suite_directory(suite=suite) == PurePosixPath(directory)
    )
    return suite


@pytest.mark.parametrize(
    "changed",
    [
        "uv.lock",
        "packages/hub/pyproject.toml",
        "test_support/basstler_testing/fixtures.py",
        ".github/workflows/tests.yml",
        "scripts/format_docstrings.py",
    ],
)
def test_a_file_every_suite_runs_with_runs_every_suite(
    suite_run: SuiteRun, changed: str
):
    """
    The lock, a ``pyproject.toml``, the shared helpers, the workflows and the scripts
    change how every suite installs or runs.
    """
    selection = SuiteSelection(run=suite_run, changed_files=(PurePosixPath(changed),))

    assert selection.chosen_suites == suite_run.suites


@pytest.mark.parametrize("changed_files", [None, ()], ids=["unlisted", "none"])
def test_no_list_of_changed_files_runs_every_suite(suite_run: SuiteRun, changed_files):
    """
    When git could not list the changed files, or listed none, nothing is skipped.
    """
    selection = SuiteSelection(run=suite_run, changed_files=changed_files)

    assert selection.chosen_suites == suite_run.suites


@pytest.mark.parametrize(
    ("suite", "changed", "rule"),
    [
        (
            "packages/hub/tests",
            "packages/hub/src/basstler/plan_site/page.py",
            ChoiceRule.OWN_AREA,
        ),
        ("packages/hub/tests", "packages/hub/tests/test_page.py", ChoiceRule.OWN_AREA),
        (
            "packages/notes/tests",
            "packages/core/tests/test_bash.py",
            ChoiceRule.OWN_AREA,
        ),
        ("packages/git/tests", "packages/hub/src/basstler/plan_site/page.py", None),
        ("packages/hub/tests", "plugin/skills/a/SKILL.md", ChoiceRule.DECLARED_READ),
        ("packages/hub/tests", "docs/index.md", None),
        ("test_support", "docs/index.md", ChoiceRule.DECLARED_READ),
        ("packages/rules/tests", "docs/index.md", ChoiceRule.READS_THROUGH_GIT),
    ],
)
def test_a_suite_runs_for_a_change_to_what_it_reads(
    suite_run: SuiteRun, suite: str, changed: str, rule
):
    """
    Each suite beside a changed file and why it runs, or ``None`` when it is skipped::

        - the hub suite for its own code and tests, and the notes suite, which installs the
          core, for the core's tests
        - not the git suite for the hub's code: its environment does not install the hub
        - the hub suite for a skill, which it declares reading, and not for a page of the
          documentation, which it does not
        - the shared helpers' suite for the documentation, which it declares reading
        - the rules suite for anything, as it reads the repository through git
    """
    choice = SuiteSelection(
        run=suite_run, changed_files=(PurePosixPath(changed),)
    ).choice_of(suite=suite_of(suite_run, suite))

    assert choice.rule == rule


@pytest.mark.parametrize(
    ("unread_file", "runs_every_suite"),
    [(UnreadFile.RUNS_EVERY_SUITE, True), (UnreadFile.RUNS_NO_SUITE, False)],
)
def test_a_file_no_suite_reads_runs_every_suite_unless_told_otherwise(
    suite_run: SuiteRun, unread_file, runs_every_suite
):
    """
    No suite has ``never-read.md`` in its own areas or declared reads.
    """
    selection = SuiteSelection(
        run=suite_run,
        changed_files=(PurePosixPath("never-read.md"),),
        unread_file=unread_file,
    )

    assert (selection.chosen_suites == suite_run.suites) == runs_every_suite


def test_by_default_a_file_no_suite_reads_runs_every_suite(suite_run: SuiteRun):
    """
    Without a choice, a read the record missed cannot skip a suite.
    """
    selection = SuiteSelection(
        run=suite_run, changed_files=(PurePosixPath("never-read.md"),)
    )

    assert selection.chosen_suites == suite_run.suites


def test_a_run_choosing_from_the_changes_by_default_runs_every_suite_for_an_unread_file(
    suite_run: SuiteRun, monkeypatch: pytest.MonkeyPatch, summary: Path
):
    """
    The command, given no choice, runs every suite for ``never-read.md``.
    """
    command_run = SuiteRun(workspace=suite_run.workspace)
    monkeypatch.setattr(
        SuiteSelection,
        "changed_files_since",
        staticmethod(lambda revision, root: (PurePosixPath("never-read.md"),)),
    )
    calls = stub_calls(monkeypatch, failing=())

    run_suites(
        root=command_run.workspace.root, changed_since=f"{SymbolicReference.HEAD}^1"
    )

    assert [words for words in calls.made if PytestWord.MODULE in words] == [
        command_run.pytest_call(suite=suite).words for suite in command_run.suites
    ]


def test_a_run_choosing_from_the_changes_runs_only_the_chosen_suites_and_reports_each(
    suite_run: SuiteRun, monkeypatch: pytest.MonkeyPatch, summary: Path
):
    """
    A change to a page of the documentation runs the suites declaring it or reading
    through git; the summary has a row for every suite, run or skipped.
    """
    command_run = SuiteRun(workspace=suite_run.workspace)
    changed = (PurePosixPath("docs/index.md"),)
    monkeypatch.setattr(
        SuiteSelection,
        "changed_files_since",
        staticmethod(lambda revision, root: changed),
    )
    calls = stub_calls(monkeypatch, failing=())
    selection = SuiteSelection(run=command_run, changed_files=changed)

    run_suites(
        root=command_run.workspace.root, changed_since=f"{SymbolicReference.HEAD}^1"
    )

    rows = [
        line
        for line in TextFile(path=summary).read().splitlines()
        if line.startswith("| `")
    ]
    assert (
        [words for words in calls.made if PytestWord.MODULE in words],
        len(rows),
    ) == (
        [
            command_run.pytest_call(suite=suite).words
            for suite in selection.chosen_suites
        ],
        len(command_run.suites),
    )


@pytest.mark.parametrize(
    "suite",
    ["packages/basstler/tests", "packages/core/tests", "packages/plan/tests"],
)
def test_a_suite_with_repositories_of_its_own_is_skipped_for_a_page_it_does_not_read(
    suite_run: SuiteRun, suite: str
):
    """
    None of these suites reads the repository through git or declares reading
    ``docs/index.md``.
    """
    choice = SuiteSelection(
        run=suite_run, changed_files=(PurePosixPath("docs/index.md"),)
    ).choice_of(suite=suite_of(suite_run, suite))

    assert choice.rule is None


@pytest.mark.parametrize(
    ("changed_files", "fits"),
    [
        ((PurePosixPath("docs/index.md"),), True),
        ((PurePosixPath("AGENTS.md"),), True),
        ((PurePosixPath("plugin/hooks/hooks.json"),), False),
        ((PurePosixPath("docs/index.md"), PurePosixPath("README.md")), False),
        ((PurePosixPath("uv.lock"),), False),
        (None, False),
    ],
)
def test_one_shard_is_enough_unless_the_suite_of_every_distribution_is_chosen(
    suite_run: SuiteRun, changed_files, fits
):
    """
    Each change beside whether one shard runs all its suites: not once it chooses the
    ``basstler`` suite, as the hooks, the readme, the lock and an unlisted change do.
    """
    selection = SuiteSelection(run=suite_run, changed_files=changed_files)

    assert selection.fits_one_shard == fits


@pytest.mark.parametrize(
    ("changed_file", "printed"),
    [("docs/index.md", "true"), ("README.md", "false")],
)
def test_the_command_prints_whether_one_shard_is_enough(
    suite_run: SuiteRun,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    changed_file: str,
    printed: str,
):
    """
    A workflow compares what is printed with ``true``.
    """
    monkeypatch.setattr(
        SuiteSelection,
        "changed_files_since",
        staticmethod(lambda revision, root: (PurePosixPath(changed_file),)),
    )

    print_whether_one_shard_fits(
        changed_since=f"{SymbolicReference.HEAD}^1", root=suite_run.workspace.root
    )

    assert capsys.readouterr().out.strip() == printed


def test_the_files_changed_since_a_revision_are_listed_by_git(tmp_path: Path):
    """
    On top of a commit holding ``old.md`` and ``gone.md``, a commit renaming ``old.md``
    to ``new.md``, deleting ``gone.md`` and adding ``docs/a.md`` and ``two words.md``
    lists every one of them, a rename as both its paths.
    """

    def git(*words: str) -> None:
        """
        Run git with *words* in the test's directory, under a throwaway identity.
        """
        subprocess.run(
            [
                LocatedProgram.GIT,
                GitOption.CONFIGURATION,
                f"{GitConfigurationKey.USER_NAME}=a",
                GitOption.CONFIGURATION,
                f"{GitConfigurationKey.USER_EMAIL}=a@b",
                *words,
            ],
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    git(GitSubcommand.INITIALIZE, GitOption.QUIET)
    TextFile(path=tmp_path / "old.md").write(
        text="a text long enough to be found renamed\n"
    )
    TextFile(path=tmp_path / "gone.md").write(text="removed\n")
    git(GitSubcommand.ADD, ".")
    git(GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "first")
    git(GitSubcommand.MOVE, "old.md", "new.md")
    git(GitSubcommand.REMOVE, GitOption.QUIET, "gone.md")
    (tmp_path / "docs").mkdir()
    TextFile(path=tmp_path / "docs" / "a.md").write(text="a\n")
    TextFile(path=tmp_path / "two words.md").write(text="b\n")
    git(GitSubcommand.ADD, ".")
    git(GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "second")

    assert SuiteSelection.changed_files_since(
        revision=f"{SymbolicReference.HEAD}^1", root=tmp_path
    ) == (
        PurePosixPath("docs/a.md"),
        PurePosixPath("gone.md"),
        PurePosixPath("new.md"),
        PurePosixPath("old.md"),
        PurePosixPath("two words.md"),
    )


def test_a_revision_git_cannot_read_lists_no_files(tmp_path: Path):
    """
    Outside a repository, the selection cannot tell what changed.
    """
    assert (
        SuiteSelection.changed_files_since(
            revision=f"{SymbolicReference.HEAD}^1", root=tmp_path
        )
        is None
    )


def test_the_files_changed_are_the_named_repository_s(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Another repository named by git's environment is not asked.
    """
    identity = (
        GitOption.CONFIGURATION,
        f"{GitConfigurationKey.USER_NAME}=a",
        GitOption.CONFIGURATION,
        f"{GitConfigurationKey.USER_EMAIL}=a@b",
    )
    for words in (
        (GitSubcommand.INITIALIZE, GitOption.QUIET),
        (
            *identity,
            GitSubcommand.COMMIT,
            GitOption.QUIET,
            GitOption.ALLOW_EMPTY,
            GitOption.MESSAGE,
            "first",
        ),
    ):
        subprocess.run([LocatedProgram.GIT, *words], cwd=tmp_path, check=True)
    monkeypatch.setenv(GitCheckoutVariable.DIRECTORY, str(tmp_path / "another"))

    assert (
        SuiteSelection.changed_files_since(
            revision=SymbolicReference.HEAD, root=tmp_path
        )
        == ()
    )


# %% a change to nothing but the rules' texts


class RuleTextFile(Enum):
    """
    A file a change to the rules' texts changes, relative to the workspace's root.
    """

    MODULE = PurePosixPath(WorkspaceLocation.CODE_RULES.as_posix()) / "quality.py"
    """
    A module of rules.
    """

    INSTRUCTIONS = PurePosixPath(ProjectLocation.AGENTS_INSTRUCTIONS.as_posix())
    """
    The instructions generated from the rules.
    """


@pytest.fixture
def commit_change(
    scratch_suite_run: SuiteRun,
) -> Callable[[Mapping[PurePosixPath, str]], SuiteRun]:
    """
    Commits :attr:`RuleTextChangeFile.BASE` as :attr:`RuleTextFile.MODULE` and, on top of it,
    the texts of the files it is given; returns the run of that repository's suites.
    """
    root = scratch_suite_run.workspace.root

    def commit(texts: Mapping[PurePosixPath, str]) -> None:
        """
        Commit *texts* under a throwaway identity.
        """
        for path, text in texts.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            TextFile(path=root / path).write(text=text)
        identity = (
            GitOption.CONFIGURATION,
            f"{GitConfigurationKey.USER_NAME}=a",
            GitOption.CONFIGURATION,
            f"{GitConfigurationKey.USER_EMAIL}=a@b",
        )
        message = (GitOption.QUIET, GitOption.ALLOW_EMPTY, GitOption.MESSAGE, "a")
        for words in (
            (GitSubcommand.ADD, "."),
            (*identity, GitSubcommand.COMMIT, *message),
        ):
            subprocess.run([LocatedProgram.GIT, *words], cwd=root, check=True)

    def commit_on_base(texts: Mapping[PurePosixPath, str]) -> SuiteRun:
        """
        Commit the base, then *texts*.
        """
        base = TextFile(path=RuleTextChangeFile.BASE.value).read()
        commit(
            {
                RuleTextFile.MODULE.value: base,
                RuleTextFile.INSTRUCTIONS.value: "before\n",
            }
        )
        commit(texts)
        return scratch_suite_run

    return commit_on_base


def selection_since_base(run: SuiteRun) -> SuiteSelection:
    """
    :return: The selection of a pull request for the last commit of *run*'s repository.
    """
    return SuiteSelection.since(
        revision=f"{SymbolicReference.HEAD}^1",
        run=run,
        unread_file=UnreadFile.RUNS_NO_SUITE,
    )


def test_new_rule_texts_run_the_suites_a_change_to_the_instructions_runs(
    commit_change,
):
    """
    The rules' texts reach the tests only through the generated instructions, and the
    report names the module this was decided for.
    """
    run = commit_change(
        {
            RuleTextFile.MODULE.value: TextFile(
                path=RuleTextChangeFile.REWORDED.value
            ).read(),
            RuleTextFile.INSTRUCTIONS.value: "after\n",
        }
    )
    selection = selection_since_base(run)

    assert (
        selection.chosen_suites
        == SuiteSelection(
            run=run, changed_files=(RuleTextFile.INSTRUCTIONS.value,)
        ).chosen_suites
    )
    assert selection.rule_text_modules == (RuleTextFile.MODULE.value,)
    assert RuleTextFile.MODULE.value.as_posix() in selection.report()


@pytest.mark.parametrize(
    "texts",
    [
        {
            RuleTextFile.MODULE.value: TextFile(
                path=RuleTextChangeFile.NEW_CHECKER.value
            ).read(),
            RuleTextFile.INSTRUCTIONS.value: "after\n",
        },
        {
            RuleTextFile.MODULE.value: TextFile(
                path=RuleTextChangeFile.REWORDED.value
            ).read(),
            PurePosixPath("packages/git/src/basstler/git/a.py"): "",
        },
        {
            RuleTextFile.MODULE.value.with_name("added.py"): TextFile(
                path=RuleTextChangeFile.REWORDED.value
            ).read()
        },
    ],
    ids=["a new checker", "code beside the texts", "a module the base lacks"],
)
def test_a_change_to_code_runs_what_its_files_run(commit_change, texts):
    """
    Once any changed file is code, every changed file chooses its suites.
    """
    run = commit_change(texts)

    assert (
        selection_since_base(run).chosen_suites
        == SuiteSelection(
            run=run,
            changed_files=tuple(texts),
            unread_file=UnreadFile.RUNS_NO_SUITE,
        ).chosen_suites
    )


@pytest.mark.parametrize(
    ("text", "affects_any"),
    [
        (TextFile(path=RuleTextChangeFile.REWORDED.value).read(), False),
        (TextFile(path=RuleTextChangeFile.NEW_CHECKER.value).read(), True),
    ],
    ids=["reworded rules", "a new checker"],
)
def test_windows_runs_for_the_rules_code_and_not_for_their_texts(
    commit_change, capsys: pytest.CaptureFixture[str], text: str, affects_any: bool
):
    """
    Windows runs once a directory is printed.
    """
    run = commit_change({RuleTextFile.MODULE.value: text})
    capsys.readouterr()

    print_affected_directories(
        changed_since=f"{SymbolicReference.HEAD}^1", root=run.workspace.root
    )

    assert bool(capsys.readouterr().out.strip()) == affects_any


def test_changes_that_cannot_be_listed_affect_every_distribution(
    suite_run: SuiteRun, capsys: pytest.CaptureFixture[str]
):
    """
    A revision git does not know lists no changes, so nothing is left out.
    """
    print_affected_directories(
        changed_since="no-such-revision", root=suite_run.workspace.root
    )

    assert len(capsys.readouterr().out.split()) == len(
        suite_run.workspace.distribution_directories
    )
