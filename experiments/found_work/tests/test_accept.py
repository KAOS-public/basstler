"""
Tests for the accept check: which findings it refuses, on a small shop whose total counts
only the first price.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from accept import (
    BASSTLER,
    AlreadyInWork,
    AlreadyOnRecord,
    Finding,
    FindingKind,
    FindingState,
    NotProven,
    RecordedFinding,
    TransplantedTests,
)

from basstler.git.commands import GitCommandRunner
from basstler.github.repository import PullRequestReference
from basstler.text_file import TextFile

# %% the shop

SOURCE = "shop/price.py"
"""
The shop's source file.
"""

TEST = "tests/test_price.py"
"""
The test the finder wrote for it.
"""

PULL_REQUEST_NUMBER = 7
"""
The pull request open on the shop.
"""


def dataset(name: str) -> str:
    """
    :return: The text of a file of the dataset, without its final newline.
    """
    return TextFile(path=Path(__file__).parent / "dataset" / name).read().rstrip()


@dataclass(frozen=True, kw_only=True)
class Shop:
    """
    The shop's repository.
    """

    git: GitCommandRunner
    """
    Its checkout.
    """

    main: str
    """
    The commit with the defect.
    """

    tests: TransplantedTests
    """
    The commit adding the failing test.
    """


@pytest.fixture
def shop(tmp_path: Path) -> Shop:
    """
    :return: The shop, its own remote and its test committed.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    git.run("remote", "add", "origin", tmp_path.as_posix())
    main = git.commit_files(
        parent=None, files={SOURCE: dataset("price.py")}, message="Shop"
    )
    git.checkout(branch="main", start_point=main)
    test_commit = git.commit_files(
        parent=main, files={TEST: dataset("price_tests.py")}, message="Test"
    )
    tests = TransplantedTests(
        git=git, commit=test_commit, pytest=(sys.executable, "-m", "pytest")
    )
    return Shop(git=git, main=main, tests=tests)


@pytest.fixture
def recorded(shop: Shop, tmp_path: Path) -> RecordedFinding:
    """
    :return: The finding about the shop, alone in its record.
    """
    path = tmp_path / "record" / "01.json"
    path.parent.mkdir()
    finding = Finding(
        title="Only the first price counts",
        kind=FindingKind.DEFECT,
        today="A customer pays for one article only.",
        place=f"{SOURCE}::total",
        test_commit=shop.tests.commit,
        tests=(f"{TEST}::test_every_price_counts",),
        expected_failure="assert 2 == 5",
    )
    TextFile(path=path).write(text=json.dumps(finding.to_json()))
    return RecordedFinding.read(path=path)


def test_decision_is_read_back(recorded: RecordedFinding):
    """
    A decided finding keeps everything it said and gains its state and the reason.
    """
    recorded.decide(state=FindingState.KEPT, note="small")

    assert RecordedFinding.read(path=recorded.path).finding == replace(
        recorded.finding, state=FindingState.KEPT, note="small"
    )


# %% proven on main


def test_failing_test_is_proof(shop: Shop, recorded: RecordedFinding):
    """
    A test that fails on main with the stated text is nothing to refuse for.
    """
    refusal = NotProven(git=shop.git, main=shop.main, tests=shop.tests)

    assert refusal.reason(recorded=recorded) is None


@pytest.mark.parametrize(
    "changed",
    [
        {"tests": (f"{TEST}::test_one_price",)},
        {"expected_failure": "assert 3 == 5"},
        {"tests": (f"{TEST}::test_nowhere",)},
    ],
    ids=["passes today", "fails for another reason", "no such test"],
)
def test_unproven_finding_is_refused(
    shop: Shop, recorded: RecordedFinding, changed: dict[str, object]
):
    """
    Only the stated failure of the named tests proves a finding.
    """
    unproven = replace(recorded, finding=replace(recorded.finding, **changed))
    refusal = NotProven(git=shop.git, main=shop.main, tests=shop.tests)

    assert refusal.reason(recorded=unproven) is not None


# %% on record


@pytest.mark.parametrize(("name", "is_refused"), [("total", True), ("discount", False)])
def test_place_on_record_is_refused(
    shop: Shop, recorded: RecordedFinding, name: str, is_refused: bool
):
    """
    A second finding is refused at the same place, not at another of the same file.
    """
    second = RecordedFinding(
        path=recorded.path.with_name("02.json"),
        finding=replace(recorded.finding, place=f"{SOURCE}::{name}"),
    )
    refusal = AlreadyOnRecord(git=shop.git, main=shop.main, tests=shop.tests)

    assert (refusal.reason(recorded=second) is not None) == is_refused


# %% in work


class OnePullRequestOpen(AlreadyInWork):
    """
    The check on a repository with a single pull request open.
    """

    def open_pull_requests(self) -> tuple[PullRequestReference, ...]:
        """
        :return: The one pull request.
        """
        return (PullRequestReference(repository=BASSTLER, number=PULL_REQUEST_NUMBER),)


@pytest.mark.parametrize(
    ("source", "is_refused"), [("price_of_all.py", True), ("price.py", False)]
)
def test_pull_request_that_passes_the_test_is_work_begun(
    shop: Shop, recorded: RecordedFinding, source: str, is_refused: bool
):
    """
    A pull request changing the source refuses the finding only when it fixes it.
    """
    head = shop.git.commit_files(
        parent=shop.main, files={SOURCE: f"{dataset(source)}\n"}, message="Change"
    )
    shop.git.run("update-ref", f"refs/pull/{PULL_REQUEST_NUMBER}/head", head)
    refusal = OnePullRequestOpen(git=shop.git, main=shop.main, tests=shop.tests)

    assert (refusal.reason(recorded=recorded) is not None) == is_refused


def test_pull_request_without_shared_history_is_passed_over(
    shop: Shop, recorded: RecordedFinding
):
    """
    A pull request begun before main's history was rewritten cannot be merged with it.
    """
    head = shop.git.commit_files(
        parent=None, files={SOURCE: dataset("price_of_all.py")}, message="Old"
    )
    shop.git.run("update-ref", f"refs/pull/{PULL_REQUEST_NUMBER}/head", head)
    refusal = OnePullRequestOpen(git=shop.git, main=shop.main, tests=shop.tests)

    assert refusal.reason(recorded=recorded) is None


# %% tests of several distributions


def test_each_distribution_is_run_on_its_own(shop: Shop):
    """
    Two directories of tests, each a package with a ``conftest.py``, cannot share a run.
    """
    directories = ("first/tests", "second/tests")
    files = {
        f"{directory}/{name}": text
        for directory in directories
        for name, text in (
            ("__init__.py", ""),
            ("conftest.py", ""),
            ("test_price.py", dataset("price_tests.py")),
        )
    }
    commit = shop.git.commit_files(parent=shop.main, files=files, message="Tests")
    tests = replace(shop.tests, commit=commit)
    fixed = shop.git.commit_files(
        parent=shop.main, files={SOURCE: dataset("price_of_all.py")}, message="Fix"
    )

    assert tests.run_on(commit=fixed, tests=tests.test_modules).passed
    assert not tests.run_on(commit=shop.main, tests=tests.test_modules).passed
