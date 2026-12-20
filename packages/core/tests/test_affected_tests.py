"""
Tests for choosing the distributions whose tests a change can affect.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest

from basstler.affected_tests import (
    AffectedDistributions,
    PytestExitStatus,
    PytestSuite,
    PytestWord,
    PythonWord,
    Resolution,
    SuiteRun,
    UvWord,
)
from basstler.locations import WorkspaceLocation
from basstler.package_map import Distribution, Workspace

from basstler_testing.constants.paths import RepositoryLocation


@pytest.fixture(scope="module")
def affected() -> AffectedDistributions:
    """
    The selection over this repository's own workspace.
    """
    return AffectedDistributions(Workspace(RepositoryLocation.ROOT.value))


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

    assert affected.of_changed_files([changed]) == [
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

    assert affected.of_changed_files([changed]) == [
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

    assert affected.of_changed_files([changed]) == [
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

    assert affected.directories[Distribution.META_PACKAGE] in affected.of_changed_files(
        [changed]
    )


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
    assert affected.of_changed_files([changed]) == list(affected.directories.values())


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
    assert affected.of_changed_files([changed]) == []


# %% running every suite


@pytest.fixture(scope="module")
def suite_run(affected: AffectedDistributions) -> SuiteRun:
    """
    A run of this workspace's suites at the lowest versions allowed, on a named Python,
    with arguments for pytest.
    """
    return SuiteRun(
        affected.workspace,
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
        PytestSuite(directory / WorkspaceLocation.TESTS, distribution)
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
        suite_run.workspace.root / WorkspaceLocation.TEST_SUPPORT,
        Distribution.META_PACKAGE,
    )


def test_a_suites_environment_installs_its_distribution_as_the_run_resolves_it(
    suite_run: SuiteRun,
):
    """
    The oldest Python runs at the lowest versions allowed, so a lower bound is tested.
    """
    suite = PytestSuite(Path("tests"), Distribution.HUB)

    assert suite_run.sync_call(suite).words == (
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
    suite = PytestSuite(Path("tests"), Distribution.HUB)
    interpreter = suite_run.environment_of(Distribution.HUB).interpreter

    assert suite_run.pytest_call(suite).words == (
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
        suite_run.environment_of(suite.distribution).directory
        for suite in suite_run.suites
    }

    assert len(environments) == len(suite_run.workspace.distribution_directories)


@pytest.mark.parametrize(
    ("status", "passes"),
    [
        (PytestExitStatus.ALL_PASSED, True),
        (PytestExitStatus.NO_TESTS_COLLECTED, True),
        (PytestExitStatus.TESTS_FAILED, False),
        (PytestExitStatus.INTERRUPTED, False),
    ],
    ids=str,
)
def test_a_shard_holding_none_of_a_suites_tests_passes(status, passes):
    """
    A small suite has no test in some shard, which pytest reports as nothing collected.
    """
    assert PytestExitStatus.passes(status) is passes
