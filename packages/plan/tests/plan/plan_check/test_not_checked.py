"""
Tests for what a plan check says it did not look at, which it never takes for a fault.
"""

from __future__ import annotations

import pytest

from basstler.git.commands import GitCommandResult, GitCommandRunner
from basstler.github.client import HttpMethod
from basstler.github.exceptions import GitHubUnreachableError
from basstler.github.repository import Repository
from basstler.plan.plan_check.command import PlanCheckExitCode, check_plans
from basstler.plan.plan_check.finding import FaultKind
from basstler.plan.plan_check.plan_check import PlanCheckReport
from basstler.plan.plan_check.pull_request_mentions import (
    PullRequestMention,
    RepositoryNames,
)

from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .conftest import REPOSITORY, Bakery


def unchecked_subjects(*, report: PlanCheckReport) -> list[str]:
    """
    :param report: What a check reports.
    :return: What it says it did not look at.
    """
    return [unchecked.subject for unchecked in report.not_checked]


# %% what is another repository's


def test_an_item_of_another_repository_is_listed_as_not_checked(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    An item whose work lands in a repository that is not read is not checked.
    """
    report = bakery.report(pull_requests=pull_requests)

    assert unchecked_subjects(report=report) == ["bakery/delivery"]


@pytest.mark.parametrize(
    ("notes", "number"),
    [
        ("Waits for CRAM #7.", "CRAM #7"),
        ("Folded into cook/courier#7.", "cook/courier#7"),
        ("Folded into the upstream's #7.", "upstream's #7"),
        ("In courier's plan, this waits for #7.", "#7"),
        ("Waits for #404.", "#404"),
        ("Builds on cellar-shelves of cook/courier#7.", "cellar-shelves"),
    ],
)
def test_a_number_that_was_not_looked_up_is_listed(
    bakery: Bakery, pull_requests: RecordedPullRequestSource, notes: str, number: str
):
    """
    A number that may be another repository's, or that GitHub does not know, is said.
    """
    bakery.write_plan(identifier="counter", items=[{"notes": notes}])

    report = bakery.report(pull_requests=pull_requests)

    assert unchecked_subjects(report=report)[1:] == [f"{number} in counter/item-0"]
    assert "counter/item-0" not in {finding.part for finding in report.findings}


def test_a_number_of_an_item_landing_elsewhere_than_its_plan_is_not_looked_up(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A bare number there may be of the plan's repository or of the item's own.
    """
    bakery.write_plan(
        identifier="counter",
        default_repository="cook/courier",
        items=[{"repository": REPOSITORY.full_name, "notes": "Waits for #7."}],
    )

    report = bakery.report(pull_requests=pull_requests)

    assert unchecked_subjects(report=report)[1:] == ["#7 in counter/item-0"]


@pytest.mark.parametrize(
    ("text", "is_own"),
    [
        ("#7", True),
        ("bread_and_butter#7", False),
        ("cook/bread_and_butter#7", True),
        ("It takes 5 MB, as #7 says", True),
        ("It is in the BAB, as #7 says", False),
    ],
)
def test_a_fork_does_not_own_a_number_its_upstream_may(text: str, is_own: bool):
    """
    A name both repositories have, and an abbreviation of it, may mean either.
    """
    names = RepositoryNames(
        own=Repository.parse(text="cook/bread_and_butter"),
        others=frozenset(
            {
                Repository.parse(text="guild/bread_and_butter"),
                Repository.parse(text="guild/my_bread"),
            }
        ),
    )
    (mention,) = PullRequestMention.all_in(text=text)

    assert names.certainly_owns(mention=mention, sentence=text) is is_own


# %% what could not be read


def test_pull_requests_that_cannot_be_read_show_no_fault(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Where GitHub does not answer, no fault it would show is claimed.
    """
    failure = GitHubUnreachableError(
        method=HttpMethod.GET, path=REPOSITORY.api_path, reason="down"
    )
    pull_requests.read_failures[REPOSITORY] = failure

    report = bakery.report(pull_requests=pull_requests)

    assert [failed.reason for failed in report.failed_reads] == [str(failure)]
    assert {finding.kind for finding in report.findings} == {
        FaultKind.LANDED_AS_ANOTHER_CHANGE,
        FaultKind.WAIT_IS_OVER,
        FaultKind.NAME_GONE,
        FaultKind.DROPPED_ITEM_KEPT,
        FaultKind.PLANNED_TWICE,
    }


def test_an_empty_listing_of_issues_closes_no_tracking_issue(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A refused listing is empty too, so it shows nothing about the issues plans record.
    """
    pull_requests.issues.clear()

    report = bakery.report(pull_requests=pull_requests)

    assert len(report.failed_reads) == 1
    assert FaultKind.TRACKING_ISSUE_CLOSED not in {
        finding.kind for finding in report.findings
    }


@pytest.fixture
def failing_search(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Make every search of the files of a commit fail, as one that is killed does.
    """
    attempt = GitCommandRunner.attempt

    def attempt_without_search(
        runner: GitCommandRunner, *arguments: str, **settings: object
    ) -> GitCommandResult:
        """
        :param runner: The runner.
        :param arguments: The git command.
        :param settings: How to run it.
        :return: What git answers, a failure to a search.
        """
        if arguments[0] == "grep":
            return attempt(runner, "grep", "--no-such-option")
        return attempt(runner, *arguments, **settings)

    monkeypatch.setattr(GitCommandRunner, "attempt", attempt_without_search)


def test_a_branch_that_cannot_be_compared_makes_no_name_gone(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Whether the item's own branch defines the name is then not known.
    """
    bakery.repository.run_git("checkout", "--quiet", "--orphan", "unrelated")
    bakery.commit(files={}, message="Start over")
    git = bakery.repository.git
    unrelated = git.commit_at(reference="HEAD")
    bakery.repository.run_git("checkout", "--quiet", "-")
    bakery.repository.run_git("update-ref", "refs/remotes/origin/unrelated", unrelated)
    bakery.write_plan(
        identifier="counter",
        items=[{"notes": "Keep light_the_wood.", "branch": "unrelated"}],
    )

    report = bakery.report(pull_requests=pull_requests)

    assert len(report.failed_reads) == 1
    assert "counter/item-0" not in {finding.part for finding in report.findings}


@pytest.mark.usefixtures("failing_search")
def test_a_failed_search_makes_no_name_gone(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Names that could not be looked for are said, never reported as gone.
    """
    report = bakery.report(pull_requests=pull_requests)

    assert len(report.failed_reads) == 1
    assert FaultKind.NAME_GONE not in {finding.kind for finding in report.findings}


def test_a_history_that_is_cut_off_is_a_failed_read(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A clone without all of the default branch's history hides changes, which is said.
    """
    git = bakery.repository.git
    (git.common_directory() / "shallow").write_bytes(
        git.commit_at(reference="HEAD~2").encode() + b"\n"
    )

    report = bakery.report(pull_requests=pull_requests)

    assert len(report.failed_reads) == 1


# %% the command


@pytest.mark.usefixtures("command_line")
def test_the_command_succeeds_where_everything_was_read():
    """
    Faults found, and items of other repositories, are no failure.
    """
    assert check_plans(default_branch_commit="HEAD") is PlanCheckExitCode.SUCCESS


@pytest.mark.usefixtures("command_line", "failing_search")
def test_the_command_fails_where_something_could_not_be_read():
    """
    A caller is not told that all is well by a check that did not see all.
    """
    assert (
        check_plans(default_branch_commit="HEAD")
        is PlanCheckExitCode.NOT_EVERYTHING_READ
    )
