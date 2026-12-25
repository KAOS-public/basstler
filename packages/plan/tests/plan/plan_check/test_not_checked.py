"""
Tests for what a plan check says it did not look at, which it never takes for a fault.
"""

from __future__ import annotations

import pytest

from basstler.git.commands import GitCommandResult, GitCommandRunner
from basstler.github.client import HttpMethod
from basstler.github.exceptions import GitHubUnreachableError
from basstler.github.repository import PullRequestReference, Repository
from basstler.plan.plan_check.command import PlanCheckExitCode, check_plans
from basstler.plan.model import ItemStatus, PlanDocument
from basstler.plan.plan_check.finding import FaultKind
from basstler.plan.plan_check.plan_check import PlanCheckReport
from basstler.plan.plan_check.pull_request_mentions import (
    PullRequestMention,
    RepositoryNames,
)

from basstler.shell_configuration import FetchedBranchReference
from basstler.text_file import TextFile

from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .conftest import DATASET, REPOSITORY, Bakery, tracking_issue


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
        ("Waits for #7 upstream.", "#7"),
        ("Waits for PR #7 on the upstream repository.", "#7"),
        ("Waits for #404.", "#404"),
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

    assert unchecked_subjects(report=report)[1:] == [f"{number} of counter/item-0"]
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

    assert unchecked_subjects(report=report)[1:] == ["#7 of counter/item-0"]


@pytest.mark.parametrize(
    ("text", "is_own"),
    [
        ("#7", True),
        ("bread_and_butter#7", False),
        ("cook/bread_and_butter#7", True),
        ("It takes 5 MB, as #7 says", True),
        ("It is in the BAB, as #7 says", False),
        ("After #7", True),
        ("It lands upstream, as #7 says", False),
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
        FaultKind.NAME_GONE,
        FaultKind.DROPPED_ITEM_KEPT,
        FaultKind.PLANNED_TWICE,
    }


def test_an_empty_listing_of_issues_closes_no_issue(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A refused listing is empty too, so it shows nothing about the issues plans name.
    """
    pull_requests.issues.clear()
    pull_requests.issue_urls[PullRequestReference(repository=REPOSITORY, number=3)] = (
        REPOSITORY.issue_url(number=3)
    )
    bakery.write_plan(identifier="counter", items=[{"notes": "Waits for #3."}])

    report = bakery.report(pull_requests=pull_requests)

    assert [failed.subject for failed in report.failed_reads] == [
        f"open issues of {REPOSITORY}"
    ]
    assert unchecked_subjects(report=report)[1:] == ["#3 of counter/item-0"]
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


def test_a_branch_that_cannot_be_read_makes_no_name_gone(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Whether the item's own branch defines the name is then not known, though its text
    cites a commit that does.
    """
    git = bakery.repository.git
    cited = git.commit_at(reference="HEAD~2")
    bakery.repository.run_git("checkout", "--quiet", "--orphan", "unrelated")
    bakery.commit(files={}, message="Start over")
    bakery.publish_branch(name="unrelated", commit=git.commit_at(reference="HEAD"))
    bakery.repository.run_git("checkout", "--quiet", "-")
    bakery.write_plan(
        identifier="counter",
        items=[
            {
                "notes": f"Keep light_the_wood of {cited[:9]}.",
                "status": status.value,
                "branch": branch,
            }
            for branch, status in (
                ("unrelated", ItemStatus.IN_PROGRESS),
                ("no-such-branch", ItemStatus.IN_PROGRESS),
                ("unrelated", ItemStatus.NOT_STARTED),
            )
        ],
    )

    report = bakery.report(pull_requests=pull_requests)

    assert unchecked_subjects(report=report)[1:] == [
        "branch unrelated of counter/item-0",
        "branch no-such-branch of counter/item-1",
        "branch unrelated of counter/item-2",
    ]
    assert "counter" not in {finding.part[:7] for finding in report.findings}


@pytest.mark.parametrize("apostrophe", ["'", "\N{RIGHT SINGLE QUOTATION MARK}"])
@pytest.mark.parametrize("sentence", ["Waits for {}", "Builds on {}"])
@pytest.mark.parametrize("name", ["cellar-shelves", "proofing-box", "unheard-of"])
def test_an_item_of_another_persons_notes_is_not_looked_for_in_these(
    bakery: Bakery,
    pull_requests: RecordedPullRequestSource,
    sentence: str,
    name: str,
    apostrophe: str,
):
    """
    Whether these plans held an item of the name before says nothing of it.
    """
    notes = sentence.format(
        f"{name} in the oven plan (pastry-cook{apostrophe}s notes)."
    )
    bakery.write_plan(identifier="counter", items=[{"notes": notes}])

    report = bakery.report(pull_requests=pull_requests)

    assert unchecked_subjects(report=report)[1:] == [f"{name} of counter/item-0"]
    assert "counter/item-0" not in {finding.part for finding in report.findings}


@pytest.mark.parametrize(
    "whose",
    [
        "the item's",
        "The item's",
        "each item's",
        "Every baker's",
        "that plan's",
        "today's",
        "Yesterday's",
        "today\N{RIGHT SINGLE QUOTATION MARK}s",
    ],
)
def test_the_notes_of_an_item_are_not_another_persons(
    bakery: Bakery, pull_requests: RecordedPullRequestSource, whose: str
):
    """
    Only what is said to be someone's is.
    """
    bakery.write_plan(
        identifier="counter",
        items=[{"notes": f"Waits for proofing-box: {whose} notes say so."}],
    )

    report = bakery.report(pull_requests=pull_requests)

    assert "counter/item-0" in {finding.part for finding in report.findings}


@pytest.mark.parametrize("name", ["no-title", "empty-title", "odd-status", "a-list"])
def test_a_plan_that_cannot_be_read_stops_no_other(
    bakery: Bakery, pull_requests: RecordedPullRequestSource, name: str
):
    """
    Nothing is said of what it holds, not even that no plan holds it.
    """
    before = bakery.report(pull_requests=pull_requests).findings
    manifest = DATASET / "unreadable-notes" / f"{name}.yaml"
    path = PlanDocument.MANIFEST.path_within_notes_branch(plan_identifier="cellar")
    bakery.write_notes(files={path: TextFile(path=manifest).read()})
    bakery.write_plan(
        identifier="counter",
        items=[
            {"depends_on": ["cellar/bread-knife"]},
            {"blockers": ["bread-knife"]},
            {"blockers": ["cellar/dough-mixer-stand"]},
            {"notes": "Waits for cellar/proofing-box."},
        ],
    )
    pull_requests.issues[REPOSITORY] += [
        tracking_issue(number=2, title="[plan-tracking] cellar")
    ]

    report = bakery.report(pull_requests=pull_requests)

    assert "plan cellar" in unchecked_subjects(report=report)
    assert {
        "cellar/bread-knife of counter/item-0",
        "bread-knife of counter/item-1",
        "cellar/dough-mixer-stand of counter/item-2",
        "cellar/proofing-box of counter/item-3",
    } <= set(unchecked_subjects(report=report))
    assert "cellar" not in {
        finding.part
        for finding in report.findings
        if finding.kind is FaultKind.TRACKING_ISSUE_WITHOUT_PLAN
    }
    assert {
        finding.part
        for finding in report.findings
        if finding.part.startswith("counter/")
    } == set()
    assert set(before) <= set(report.findings)


def test_a_branch_not_begun_hides_no_name_that_is_gone(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    An item nobody started may record the name its branch is to have.
    """
    bakery.write_plan(
        identifier="counter",
        items=[{"notes": "Keep light_the_wood.", "branch": "no-such-branch"}],
    )

    findings = bakery.findings(pull_requests=pull_requests, kind=FaultKind.NAME_GONE)

    (finding,) = (each for each in findings if each.part == "counter/item-0")
    assert (
        "its recorded branch no-such-branch is not on the remote"
        in finding.evidence[1].quote
    )


def test_reading_a_branch_leaves_the_persons_own_references_alone(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    What the clone last saw of its remote is the person's.
    """
    commit = bakery.repository.git.commit_at(reference="HEAD~2")
    bakery.publish_branch(name="old", commit=commit)
    bakery.write_plan(
        identifier="counter",
        items=[{"notes": "Keep light_the_wood.", "branch": "old"}],
    )
    remote_branches = ("for-each-ref", "refs/remotes", "refs/heads")
    before = bakery.repository.git.run(*remote_branches)

    bakery.report(pull_requests=pull_requests)

    assert bakery.repository.git.run(*remote_branches) == before


@pytest.mark.usefixtures("failing_search")
def test_a_failed_search_makes_no_name_gone(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Names that could not be looked for are said, never reported as gone.
    """
    report = bakery.report(pull_requests=pull_requests)

    assert [failed.subject for failed in report.failed_reads] == [
        "names of code the plans mention"
    ]
    assert FaultKind.NAME_GONE not in {finding.kind for finding in report.findings}


@pytest.mark.parametrize(
    "reference", ["HEAD~2", f"{FetchedBranchReference.PERSONAL_NOTES}~1"]
)
def test_a_history_that_is_cut_off_is_a_failed_read(
    bakery: Bakery, pull_requests: RecordedPullRequestSource, reference: str
):
    """
    A clone without all of the default branch's or the plans' history hides changes,
    which is said.
    """
    bakery.notes_branch.fetch()
    git = bakery.repository.git
    (git.common_directory() / "shallow").write_bytes(
        git.commit_at(reference=reference).encode() + b"\n"
    )

    report = bakery.report(pull_requests=pull_requests)

    assert [failed.subject for failed in report.failed_reads] == ["the history"]


# %% the command


@pytest.mark.usefixtures("command_line")
def test_the_command_succeeds_where_everything_was_read():
    """
    Faults found, and items of other repositories, are no failure.
    """
    assert check_plans(default_branch_commit="HEAD") is PlanCheckExitCode.SUCCESS


def test_the_command_runs_from_a_directory_of_the_project(
    command_line: Bakery, monkeypatch: pytest.MonkeyPatch
):
    """
    The plans are the clone's, wherever in it the command is started.
    """
    monkeypatch.chdir(command_line.repository.project_root / "kitchen")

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
