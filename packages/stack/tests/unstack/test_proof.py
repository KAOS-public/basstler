"""
Tests for what the checks and tests of a scratch checkout say.
"""

from __future__ import annotations

import shutil
import sys
from dataclasses import replace
from pathlib import Path, PurePosixPath

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.locations import BasstlerVariable
from basstler.unstack.proof import ProofResult, ProvingCheckout, TestedPaths

from basstler_testing.constants.paths import DatasetLocation


@pytest.fixture
def proving_checkout(tmp_path: Path) -> ProvingCheckout:
    """
    :param tmp_path: pytest's per-test temporary directory.
    :return: A checkout of the sample distributions, which borrows the environment
        running this test.
    """
    root = tmp_path / "checkout"
    shutil.copytree(DatasetLocation.PROVED_SUITES, root)
    environment = root / ".venv"
    environment.mkdir()
    for borrowed in ("bin", "lib", "pyvenv.cfg"):
        (environment / borrowed).symlink_to(Path(sys.prefix) / borrowed)
    return ProvingCheckout(git=GitCommandRunner(working_directory=root))


# %% running suites


def test_suites_sharing_module_names_all_run(proving_checkout: ProvingCheckout):
    """
    Every distribution names its test package alike, so one run cannot hold two.
    """
    suites = [
        PurePosixPath("packages/first/tests"),
        PurePosixPath("packages/second/tests"),
    ]

    report = proving_checkout.test(paths=suites)

    assert report.test_count == 3
    assert [name.rpartition("::")[2] for name in report.failures] == [
        "test_one_and_one_are_three"
    ]
    assert report.unstarted_suites == ()
    assert report.suites_failing(among=suites) == {suites[0]}


def test_a_suite_that_does_not_start_is_named(proving_checkout: ProvingCheckout):
    """
    Its silence must not look like a pass.
    """
    suite = PurePosixPath("packages/unstarted/tests")

    report = proving_checkout.test(paths=[suite])

    assert report.test_count == 0
    assert report.unstarted_suites == (suite.as_posix(),)


def test_a_test_that_never_ends_fails_and_the_others_still_run(
    proving_checkout: ProvingCheckout,
):
    """
    A change that adds a time limit has a test that waits for ever without it.
    """
    impatient = replace(proving_checkout, seconds_per_test=2)

    report = impatient.test(paths=[PurePosixPath("packages/endless/tests")])

    assert report.test_count == 2
    assert [name.rpartition("::")[2] for name in report.failures] == [
        "test_nobody_comes"
    ]
    assert report.unstarted_suites == ()


def test_the_callers_installation_is_not_what_is_tested(
    proving_checkout: ProvingCheckout, monkeypatch: pytest.MonkeyPatch
):
    """
    A session of basstler names its own environment to every command it runs.
    """
    monkeypatch.setenv(BasstlerVariable.ENVIRONMENT_DIRECTORY, sys.prefix)

    report = proving_checkout.test(paths=[PurePosixPath("packages/surrounded/tests")])

    assert report.test_count == 1
    assert report.failures == {}


def test_a_suite_that_does_not_start_proves_nothing():
    """
    No test failed, but none ran either.
    """
    result = ProofResult(
        failed_checks=(),
        test_count=0,
        failed_tests={},
        unstarted_suites=("packages/unstarted/tests",),
        changes_code=True,
        own_test_paths=(),
        noticing_tests=(),
    )

    assert not result.passes


@pytest.mark.parametrize(
    ("changes_code", "noticing_tests", "proves"),
    [
        (True, ("test_door",), True),
        (True, (), False),
        (False, (), True),
    ],
)
def test_passing_proves_a_change_of_code_only_when_a_test_notices_it(
    changes_code: bool, noticing_tests: tuple[str, ...], proves: bool
):
    """
    Code no test of its own notices may be broken unseen.
    """
    result = ProofResult(
        failed_checks=(),
        test_count=1,
        failed_tests={},
        unstarted_suites=(),
        changes_code=changes_code,
        own_test_paths=(PurePosixPath("tests/test_door.py"),),
        noticing_tests=noticing_tests,
    )

    assert result.proves == proves


# %% where files belong


@pytest.mark.parametrize(
    ("path", "suite"),
    [
        ("packages/git/src/basstler/git/commit.py", "packages/git/tests"),
        ("packages/git/tests/git/test_commit.py", "packages/git/tests"),
        ("test_support/basstler_testing/fork_checkout.py", "test_support"),
        ("plugin/hooks/hooks.json", "packages/basstler/tests"),
        ("README.md", "packages/basstler/tests"),
    ],
)
def test_the_suite_of_a_file_is_its_distributions(path: str, suite: str):
    """
    A file outside every distribution belongs to the whole package.
    """
    assert TestedPaths.suite_of(path=PurePosixPath(path)) == PurePosixPath(suite)
