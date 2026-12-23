"""
Tests of the claims made about a small project's change, by running its tests.
"""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import pytest

from basstler.claims import probe
from basstler.claims.breaks import BreakKind
from basstler.claims.document import (
    BreakVerdict,
    ClaimsDocument,
    TestClaim,
    TestClaimKind,
)
from basstler.claims.investigation import Investigation
from basstler.claims.suite_run import EnvironmentWord, SuiteCheckout
from basstler.git.commands import GitCommandRunner
from basstler_testing.constants.paths import DatasetLocation

# %% the sample project


@dataclass(frozen=True, kw_only=True)
class CheckoutInThisEnvironment(SuiteCheckout):
    """
    Runs a copy's tests with the interpreter running this suite.
    """

    @cached_property
    def interpreter(self) -> Path:
        """
        The interpreter running this suite.
        """
        return Path(sys.executable)

    def install(self) -> None:
        """
        Install nothing.
        """


def commit_sample(*, git: GitCommandRunner, sample: Path) -> str:
    """
    :return: The commit holding *sample* as the repository's only files.
    """
    for name in ("src", "tests"):
        shutil.copytree(sample / name, git.working_directory / name, dirs_exist_ok=True)
    git.run("add", "--all")
    git.run(
        "-c",
        "user.name=Sample",
        "-c",
        "user.email=sample@example.com",
        "commit",
        "--quiet",
        "--message",
        sample.name,
    )
    return git.commit_at(reference="HEAD")


@pytest.fixture(scope="module")
def document(tmp_path_factory: pytest.TempPathFactory) -> Iterator[ClaimsDocument]:
    """
    The claims about the sample change.
    """
    root = tmp_path_factory.mktemp("sample")
    probe_home = tmp_path_factory.mktemp("probe")
    shutil.copy(probe.__file__, probe_home / f"{EnvironmentWord.MODULE}.py")
    git = GitCommandRunner(working_directory=root)
    git.run("init", "--quiet")
    base = commit_sample(git=git, sample=DatasetLocation.CLAIMS / "base")
    head = commit_sample(git=git, sample=DatasetLocation.CLAIMS / "head")
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv(
            "PYTHONPATH", os.pathsep.join(["src", probe_home.as_posix()])
        )
        environment.setenv("PYTHONDONTWRITEBYTECODE", "1")
        yield Investigation(
            git=git,
            title="sample",
            base=base,
            head=head,
            processes=2,
            checkout_type=CheckoutInThisEnvironment,
        ).document()


def claim_about(*, document: ClaimsDocument, test: str) -> TestClaim:
    """
    :return: The claim about the test with this name.
    """
    return next(one for one in document.tests if one.test.endswith(f"::{test}"))


# %% the tests' claims


@pytest.mark.parametrize(
    ("test", "kind"),
    [
        ("test_no_discount", TestClaimKind.KEPT),
        ("test_discount", TestClaimKind.FIXED),
        ("test_label", TestClaimKind.WEAKENED),
        ("test_first", TestClaimKind.WEAKENED),
        ("test_empty_order", TestClaimKind.CRASHED_BEFORE),
        ("test_large_price", TestClaimKind.NEW),
    ],
)
def test_each_test_shows_what_its_runs_say(
    document: ClaimsDocument, test: str, kind: TestClaimKind
) -> None:
    """
    Each test of the sample is written to end as one kind of claim.
    """
    assert claim_about(document=document, test=test).kind is kind


def test_a_fix_shows_the_value_the_base_gave(document: ClaimsDocument) -> None:
    """
    The claim carries the failing line and what it said on the base.
    """
    claim = claim_about(document=document, test="test_discount")
    assert claim.assertion == "assert total([1, 2], 1) == 2"
    assert "assert 4 == 2" in claim.failing_value


def test_a_weakened_test_shows_the_check_it_lost(document: ClaimsDocument) -> None:
    """
    The sample drops one of the two assertions of this test.
    """
    claim = claim_about(document=document, test="test_first")
    assert claim.details == ("first([6]) == 6",)


# %% the breaks


def verdicts(*, document: ClaimsDocument, function: str) -> dict[str, BreakVerdict]:
    """
    :return: The verdict of each kind of break of *function*.
    """
    return {
        one.kind: one.verdict
        for claim in document.functions
        if claim.function == function
        for one in claim.breaks
    }


def test_a_boundary_no_test_checks_is_not_held(document: ClaimsDocument) -> None:
    """
    The sample never calls the function near its boundary.
    """
    found = verdicts(document=document, function="is_large")
    assert found == {
        BreakKind.BOUNDARY_MOVED: BreakVerdict.UNNOTICED,
        BreakKind.NUMBER_CHANGED: BreakVerdict.UNNOTICED,
    }


def test_a_tested_condition_is_held(document: ClaimsDocument) -> None:
    """
    Both branches of the condition have a test in the sample.
    """
    found = verdicts(document=document, function="first")
    assert found == {
        BreakKind.UNDONE: BreakVerdict.NOTICED,
        BreakKind.CONDITION_TRUE: BreakVerdict.NOTICED,
        BreakKind.CONDITION_FALSE: BreakVerdict.NOTICED,
        BreakKind.NUMBER_CHANGED: BreakVerdict.NOTICED,
    }


def test_undoing_a_tested_fix_is_noticed(document: ClaimsDocument) -> None:
    """
    The test that shows the fix fails again once the fix is undone.
    """
    found = verdicts(document=document, function="total")
    assert found == {BreakKind.UNDONE: BreakVerdict.NOTICED}
