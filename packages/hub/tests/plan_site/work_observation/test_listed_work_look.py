"""
Tests of the look at the work of the owner's lists alone.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest

from basstler.github.exceptions import GitHubUnreachableError
from basstler.github.issue import DatedIssue, ListedPullRequest
from basstler.github.repository import IssueReference, PullRequestReference
from basstler.plan.model import ItemStatus
from basstler.plan_site.work_observation.listed_work_look import ListedWorkLook
from basstler.recommender.observations import (
    Observations,
    ObservedWork,
    RepositoryListing,
)
from basstler.recommender.private_inputs import SetAsideReason
from basstler.recommender.shown_days import ListedTask, ShownDay, ShownDays
from basstler.recommender.work_reference import WorkReference
from basstler.recommender.work_task import TaskKind
from basstler_testing.calls_awaiting_company import CallsAwaitingCompany
from basstler_testing.manifest_builders import manifest_item
from basstler_testing.recorded_pull_requests import OPEN, RecordedPullRequestSource

from .conftest import FORK, LOOK, ObservedWorld
from .test_state_gathering import (
    CLOSED_AT,
    COLLEAGUE,
    EARLIER_COMMIT,
    LATER_DAY,
    NEWEST_COMMIT,
    OWNER_ACCOUNT,
    PLANNED_DAY,
    clients_issue,
    finishing,
    gather_state,
    list_review,
    listed_on_github,
    plan_of,
    review_of,
    show_beside_list,
    with_clients_issues,
)

# %% what the tests share

REFRESH = LOOK + timedelta(hours=2)
"""
When the work of the lists is looked at again.
"""

PAINT_DOOR = PullRequestReference(repository=FORK, number=7)
"""
The pull request of the plan's item that a list holds.
"""


def oiling(**overrides: object) -> dict[str, object]:
    """
    :param overrides: Further keys of the item.
    :return: An item of the same plan that no list holds.
    """
    return manifest_item("oil-hinge", title="Oil the hinge", **overrides)


def refresh(*, world: ObservedWorld) -> Observations:
    """
    :param world: A world looked at before.
    :return: What is known once the work of its lists was looked at again.
    """
    return world.look(made_at=REFRESH, look_type=ListedWorkLook)


def work_named(
    *, work: WorkReference, observations: Observations
) -> ObservedWork | None:
    """
    :param work: A piece of work.
    :param observations: What was seen.
    :return: What was seen of it, ``None`` without it.
    """
    return next((seen for seen in observations.works if seen.work == work), None)


@pytest.fixture
def listed_world(observed_world: ObservedWorld) -> ObservedWorld:
    """
    :return: A world where a list gave the owner to review an item with pull request 7, and
        no list another item of the plan.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7), oiling()), day=PLANNED_DAY
    )
    source = observed_world.pull_requests
    source.reading_account = OWNER_ACCOUNT
    source.records[PAINT_DOOR] = replace(
        OPEN,
        title="Paint the door",
        author=OWNER_ACCOUNT,
        head_commit=NEWEST_COMMIT.object_hash,
    )
    list_review(
        world=observed_world,
        work=observed_world.reference_of(item_identifier="paint-door"),
        days_ago=3,
    )
    return observed_world


# %% what is looked at again


@pytest.mark.parametrize(
    ("change", "is_over", "is_blocked"),
    [
        ({"status": ItemStatus.DONE.value}, True, False),
        ({"status": ItemStatus.BLOCKED.value}, False, True),
    ],
    ids=["done", "blocked"],
)
def test_the_new_status_of_a_listed_item_is_seen(
    change: dict[str, str],
    is_over: bool,
    is_blocked: bool,
    listed_world: ObservedWorld,
):
    """
    That of an item no list holds waits for the look at everything.
    """
    before = listed_world.look()
    listed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7, **change), oiling(**change)),
        day=LATER_DAY,
    )

    after = refresh(world=listed_world)

    painted, oiled = (
        listed_world.reference_of(item_identifier=identifier)
        for identifier in ("paint-door", "oil-hinge")
    )
    seen = work_named(work=painted, observations=after)
    assert (seen.certain_end is not None, seen.is_blocked) == (is_over, is_blocked)
    assert work_named(work=oiled, observations=after) == work_named(
        work=oiled, observations=before
    )


def test_a_review_of_a_listed_item_is_seen_sent(listed_world: ObservedWorld):
    """
    Until its pull request has a newer commit.
    """
    item = listed_world.reference_of(item_identifier="paint-door")
    source = listed_world.pull_requests
    listed_world.look()
    source.reviews[PAINT_DOOR] = [review_of(commit=EARLIER_COMMIT)]
    source.records[PAINT_DOOR] = replace(
        source.records[PAINT_DOOR], head_commit=EARLIER_COMMIT.object_hash
    )

    reviewed = refresh(world=listed_world)
    source.records[PAINT_DOOR] = replace(
        source.records[PAINT_DOOR], head_commit=NEWEST_COMMIT.object_hash
    )
    pushed_to = refresh(world=listed_world)

    assert [
        (
            work_named(work=item, observations=seen).pull_request.is_review_sent,
            [review.covers_newest_commit for review in seen.sent_reviews],
        )
        for seen in (reviewed, pushed_to)
    ] == [(True, [True]), (False, [False])]


def test_a_review_beside_the_list_is_seen_sent(listed_world: ObservedWorld):
    """
    Of a pull request no plan names.
    """
    reference = PullRequestReference(repository=FORK, number=15)
    source = listed_world.pull_requests
    source.records[reference] = replace(
        OPEN, author=COLLEAGUE, head_commit=NEWEST_COMMIT.object_hash
    )
    show_beside_list(
        world=listed_world,
        work=IssueReference(repository=FORK, number=15),
        task_kind=TaskKind.REVIEW,
    )
    listed_world.look()
    source.reviews[reference] = [review_of()]

    [sent] = refresh(world=listed_world).sent_reviews

    assert (sent.pull_request.number, sent.covers_newest_commit) == (15, True)


@pytest.mark.parametrize(
    "pull_request",
    [None, ListedPullRequest(merged_at=LOOK)],
    ids=["issue", "pull request"],
)
def test_listed_work_of_no_plan_is_seen_closed(
    pull_request: ListedPullRequest | None, listed_world: ObservedWorld
):
    """
    Another one closed since then waits for the look at everything.
    """
    listed, unlisted = (
        IssueReference(repository=FORK, number=number) for number in (21, 31)
    )
    list_review(world=listed_world, work=listed, days_ago=3)
    listed_world.look()
    listed_world.pull_requests.dated_issues[FORK] = [
        listed_on_github(number=work.number, pull_request=pull_request, closed_at=LOOK)
        for work in (listed, unlisted)
    ]

    after = refresh(world=listed_world)

    assert (
        work_named(work=listed, observations=after).certain_end.state
        is SetAsideReason.DONE_ELSEWHERE
    )
    assert work_named(work=unlisted, observations=after) is None


def test_the_issues_of_the_lists_are_read_side_by_side(
    listed_world: ObservedWorld, monkeypatch: pytest.MonkeyPatch
):
    """
    A list names many, each read on its own.
    """
    works = tuple(
        IssueReference(repository=FORK, number=number) for number in (21, 31, 41)
    )
    ShownDays(
        days=(
            ShownDay(
                day=(LOOK - timedelta(days=3)).date(),
                works=works,
                tasks=tuple(
                    ListedTask(
                        work=work,
                        task_kind=TaskKind.REVIEW,
                        points_by_area={"tooling": 1},
                    )
                    for work in works
                ),
            ),
        )
    ).write_to(folder=listed_world.private_folder)
    listed_world.look()
    listed_world.pull_requests.dated_issues[FORK] = [
        listed_on_github(number=work.number, pull_request=None, closed_at=LOOK)
        for work in works
    ]
    company = CallsAwaitingCompany(expected_count=len(works))
    read_issue = RecordedPullRequestSource.issue

    def read_in_company(
        source: RecordedPullRequestSource, *, reference: IssueReference
    ) -> DatedIssue | None:
        """
        Read *reference* once the others are asked for too.
        """
        company.wait()
        return read_issue(source, reference=reference)

    monkeypatch.setattr(RecordedPullRequestSource, "issue", read_in_company)

    after = refresh(world=listed_world)

    assert all(
        work_named(work=work, observations=after).certain_end is not None
        for work in works
    )


# %% what stays


def test_everything_else_stays_as_the_look_at_everything_saw_it(
    listed_world: ObservedWorld,
):
    """
    Its time and its sources too, so that the next look at everything is not put off.
    """
    before = listed_world.look()

    after = refresh(world=listed_world)

    assert (after.made_at, after.sources) == (before.made_at, before.sources)
    assert {work.work_name for work in after.works} == {
        work.work_name for work in before.works
    }


def test_nothing_is_asked_when_no_list_holds_open_work(listed_world: ObservedWorld):
    """
    The work of the only list is over.
    """
    listed_world.notes.save_plans(
        plan_of(finishing(status=ItemStatus.DONE.value), oiling()), day=LATER_DAY
    )
    before = listed_world.look()
    asked = tuple(listed_world.pull_requests.looked_up)

    after = refresh(world=listed_world)

    assert after == before
    assert tuple(listed_world.pull_requests.looked_up) == asked


# %% issues of accounts that go first


@pytest.mark.parametrize(
    ("change", "numbers"),
    [
        ({}, [41, 42]),
        ({"closed_at": CLOSED_AT}, [42]),
        ({"assignees": (COLLEAGUE,)}, [42]),
    ],
    ids=["unchanged", "closed", "assigned to a colleague"],
)
def test_an_issue_that_waited_for_the_owner_is_read_again(
    change: dict[str, object], numbers: list[int], observed_world: ObservedWorld
):
    """
    Although no list held it yet.
    """
    client_world = with_clients_issues(world=observed_world)
    client_world.look()
    issues = client_world.pull_requests.dated_issues[FORK]
    issues[0] = clients_issue(number=41, **change)

    after = refresh(world=client_world)

    assert [issue.work.number for issue in after.priority_issues] == numbers


def test_an_issue_opened_since_the_last_look_is_found(observed_world: ObservedWorld):
    """
    Although no list holds anything and no such issue was known.
    """
    client_world = with_clients_issues(world=observed_world)
    issues = client_world.pull_requests.dated_issues.pop(FORK)
    assert client_world.look().priority_issues == ()
    client_world.pull_requests.dated_issues[FORK] = issues

    after = refresh(world=client_world)

    assert [issue.work.number for issue in after.priority_issues] == [41, 42]


def test_the_command_writes_which_repository_refused_its_issues(
    observed_world: ObservedWorld, monkeypatch: pytest.MonkeyPatch
):
    """
    Though the look at the lists' work keeps every other source as it was.
    """
    client_world = with_clients_issues(world=observed_world)
    folder = client_world.private_folder
    client_world.owner.write_to(folder=folder)
    gather_state(world=client_world, monkeypatch=monkeypatch)
    before = Observations.read_from(folder=folder)
    client_world.pull_requests.issue_refusals[FORK] = GitHubUnreachableError(
        method="GET", path="issues", reason="gone"
    )

    gather_state("--only-listed-work", world=client_world, monkeypatch=monkeypatch)

    after = Observations.read_from(folder=folder)
    refused = RepositoryListing.ISSUES.source_name(repository=FORK)
    assert after.source_by_name[refused].problem is not None
    assert after.source_by_name.keys() == before.source_by_name.keys()
    assert (before.unread_repository_count, after.unread_repository_count) == (0, 1)
