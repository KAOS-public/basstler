"""
Tests for choosing the distributions whose tests a change can affect.
"""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import pytest

from basstler.affected_tests import (
    AffectedDistributions,
    PytestExitStatus,
    PytestSuite,
    PytestWord,
    PythonWord,
    Resolution,
    SuiteEnvironment,
    SuiteRun,
    SuiteRunExitCode,
    TracedSuiteRun,
    UvWord,
    run_suites,
)
from basstler.environment import GitHubActionsVariable
from basstler.text_file import TextFile
from basstler.locations import WorkspaceLocation
from basstler.package_map import Distribution, Workspace
from basstler.suite_reads import ReadTracer, SuiteReads, TracedRun

from basstler_testing.constants.paths import RepositoryLocation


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

    assert suite_run.sync_call(suite=suite).words == (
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


def stub_calls(
    monkeypatch: pytest.MonkeyPatch, failing: tuple[str, ...]
) -> CallsFailingOne:
    """
    :return: The stand-in now answering every call the suites make.
    """
    calls = CallsFailingOne(failing=failing)
    monkeypatch.setattr(subprocess, "run", calls)
    return calls


@pytest.mark.usefixtures("fake_installed_playwright")
def test_a_failed_install_fails_its_suite_before_its_tests_start(
    suite_run: SuiteRun, hub_suite: PytestSuite, monkeypatch: pytest.MonkeyPatch
):
    """
    Tests that never ran must never read as passed.
    """
    sync = suite_run.sync_call(suite=hub_suite).words
    calls = stub_calls(monkeypatch, sync)

    assert (suite_run.passes(suite=hub_suite), calls.made) == (False, [sync])


@pytest.mark.usefixtures("fake_installed_playwright")
def test_a_failed_browser_install_fails_its_suite(
    suite_run: SuiteRun, hub_suite: PytestSuite, monkeypatch: pytest.MonkeyPatch
):
    """
    The page tests cannot run without their browser.
    """
    browser = suite_run.browser_call(suite=hub_suite).words
    calls = stub_calls(monkeypatch, browser)

    assert (suite_run.passes(suite=hub_suite), calls.made) == (
        False,
        [suite_run.sync_call(suite=hub_suite).words, browser],
    )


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


# %% a run recording what each suite reads


def test_a_suites_own_areas_are_its_distribution_what_its_tests_install_and_the_helpers(
    affected: AffectedDistributions,
):
    """
    The git suite reads its own files, the core it installs and the shared helpers by
    its nature.
    """
    traced_run = TracedSuiteRun(workspace=affected.workspace)
    (git_suite,) = (
        suite for suite in traced_run.suites if suite.distribution is Distribution.GIT
    )

    assert set(traced_run.own_areas(suite=git_suite)) == {
        PurePosixPath(affected.directories[Distribution.GIT].as_posix()),
        PurePosixPath(affected.directories[Distribution.CORE].as_posix()),
        PurePosixPath(WorkspaceLocation.TEST_SUPPORT.as_posix()),
    }


def test_a_run_recording_reads_traces_every_suite_and_reports_each_in_the_summary(
    suite_run: SuiteRun, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """
    Each suite's pytest runs under the tracer, and its report follows in the summary.
    """
    command_run = SuiteRun(workspace=suite_run.workspace)
    root = PurePosixPath(command_run.workspace.root.as_posix())
    summary = tmp_path / "summary.md"
    monkeypatch.setenv(GitHubActionsVariable.STEP_SUMMARY, str(summary))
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

    run_suites(root=command_run.workspace.root, record_reads=True)

    assert traced == [
        command_run.pytest_call(suite=suite).words for suite in command_run.suites
    ]
    assert [
        line
        for line in TextFile(path=summary).read().splitlines()
        if line.startswith("#")
    ] == [
        SuiteReads(root=root, start_directory=root)
        .report(
            suite=PurePosixPath(
                suite.tests.relative_to(command_run.workspace.root).as_posix()
            ),
            own_areas=(),
        )
        .splitlines()[0]
        for suite in command_run.suites
    ]
