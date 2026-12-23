"""
Tests for what the checks and tests of a scratch checkout say.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path, PurePosixPath

import pytest

from basstler.git.commands import GitCommandRunner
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
    report = proving_checkout.test(
        paths=[
            PurePosixPath("packages/first/tests"),
            PurePosixPath("packages/second/tests"),
        ]
    )

    assert report.test_count == 3
    assert [name.rpartition("::")[2] for name in report.failures] == [
        "test_one_and_one_are_three"
    ]
    assert report.unstarted_suites == ()


def test_a_suite_that_does_not_start_is_named(proving_checkout: ProvingCheckout):
    suite = PurePosixPath("packages/unstarted/tests")

    report = proving_checkout.test(paths=[suite])

    assert report.test_count == 0
    assert report.unstarted_suites == (suite.as_posix(),)


def test_a_suite_that_does_not_start_proves_nothing():
    result = ProofResult(
        failed_checks=(),
        test_count=0,
        failed_tests={},
        unstarted_suites=("packages/unstarted/tests",),
        own_test_paths=(),
        noticing_tests=(),
    )

    assert not result.passes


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
    assert TestedPaths.suite_of(path=PurePosixPath(path)) == PurePosixPath(suite)
