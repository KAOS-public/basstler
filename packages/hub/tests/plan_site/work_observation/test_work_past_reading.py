"""
Tests for basstler.plan_site.work_observation.work_past_reading: what the plans, the
branches and the merges say together of each piece of work.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pytest

from basstler.github.account import GitHubAccount
from basstler.github.issue import DatedIssue, ListedPullRequest
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.rest_models import CommitAuthor
from basstler.plan.model import ItemStatus
from basstler.plan_site.work_observation.state_gathering import StateGathering
from basstler.plan_site.work_observation.work_past_reading import WorkPastReading
from basstler.recommender.owner_identity import (
    MergeCredit,
    OwnerIdentity,
    RepositoryOfArea,
)
from basstler.recommender.work_past import (
    MergedPullRequest,
    OpenedWork,
    PlannedPiece,
    WorkEnd,
    WorkGroup,
    WorkGrouping,
    WorkPast,
)
from basstler_testing.manifest_builders import manifest_item, minimal_plan
from basstler_testing.recorded_pull_requests import MERGED

from .conftest import FIRST_DAY, FORK, LOOK, ObservedWorld

BRANCH = "paint-door"
"""
The branch of the item the tests follow.
"""

OWNER = OwnerIdentity(commit_names=("Someone",))
"""
Who writes every commit a test does not say more of.
"""


def day_after(*, count: int) -> date:
    """
    :param count: How many days after the repositories begin.
    :return: The day.
    """
    return FIRST_DAY + timedelta(days=count)


def save_door(
    world: ObservedWorld,
    *,
    day: int,
    status: ItemStatus,
    pull_request_number: int | None = None,
) -> None:
    """
    Save the one plan with its one item.

    :param world: The world.
    :param day: How many days after the first one.
    :param status: What the plan says of the item.
    :param pull_request_number: Its pull request, ``None`` before it has one.
    """
    world.notes.save_plans(
        minimal_plan(
            default_repository=str(FORK),
            focus=["tooling"],
            items=[
                manifest_item(
                    "door",
                    title="Paint",
                    branch=BRANCH,
                    status=status.value,
                    pull_request_number=pull_request_number,
                )
            ],
        ),
        day=day_after(count=day),
    )


def opened(
    *,
    number: int,
    opened_on: int = 2,
    closed_on: int | None = None,
    author_name: str = FORK.owner,
    is_pull_request: bool = True,
) -> DatedIssue:
    """
    :param number: Its number in the fork.
    :param opened_on: How many days after the first one it was opened.
    :param closed_on: How many days after it was closed, ``None`` while it is open.
    :param author_name: Who opened it.
    :param is_pull_request: Whether it is a pull request, which is never merged.
    :return: An issue or pull request of the fork.
    """
    opened_at, closed_at = (
        None
        if count is None
        else datetime.combine(day_after(count=count), time(9), tzinfo=UTC)
        for count in (opened_on, closed_on)
    )
    return DatedIssue(
        number=number,
        url=FORK.issue_url(number=number),
        title="Paint",
        author=GitHubAccount(login=author_name),
        assignees=(),
        listed_pull_request=ListedPullRequest() if is_pull_request else None,
        opened_at=opened_at,
        updated_at=opened_at if closed_at is None else closed_at,
        closed_at=closed_at,
    )


def past_of(
    world: ObservedWorld,
    *,
    owner: OwnerIdentity = OWNER,
) -> WorkPast:
    """
    :param world: The world.
    :param owner: Whose work it is.
    :return: What is known of its past, after a look at its present.
    """
    world.owner = owner
    observations = world.look()
    return WorkPastReading(
        gathering=StateGathering.open_in(
            private_folder=world.private_folder,
            made_at=LOOK,
            remote_root=world.remote_root.as_posix(),
            registry=world.notes.dated_repository.repository,
            landing_repositories=world.landing_repositories,
            pull_requests=world.pull_requests,
            owner=owner,
            previous=observations,
        ),
        grouping=WorkGrouping(
            tools_area_name="tooling",
            tool_matchers=(),
            other_repositories=owner.other_repositories,
        ),
    ).work_past()


def only_piece(world: ObservedWorld) -> PlannedPiece:
    """
    :param world: The world.
    :return: Its one piece of work.
    """
    (piece,) = past_of(world).pieces
    return piece


def test_the_commits_of_its_branch_say_when_a_piece_was_worked_on(
    observed_world: ObservedWorld,
):
    """
    A commit from before the piece was written down is not its work.
    """
    observed_world.fork.start_branch(branch_name=BRANCH)
    observed_world.fork.commit(subject="Older", day=day_after(count=1))
    save_door(observed_world, day=2, status=ItemStatus.NOT_STARTED)
    for day in (5, 8):
        observed_world.fork.commit(
            subject=f"Coat {day}",
            day=day_after(count=day),
            files={Path("door.txt"): f"{day}"},
        )
    observed_world.fork.return_to_default_branch()

    piece = only_piece(observed_world)

    assert piece.started_at.date() == day_after(count=5)
    assert piece.change_days == (day_after(count=5), day_after(count=8))
    assert (piece.end, piece.is_start_known) == (None, True)
    assert piece.group is WorkGroup.TOOLS


def test_the_merge_of_its_branch_upstream_finishes_a_piece(
    observed_world: ObservedWorld,
):
    """
    The plan took it out without a word, and the upstream merged the branch before.
    """
    upstream = observed_world.upstream
    save_door(observed_world, day=1, status=ItemStatus.IN_PROGRESS)
    upstream.start_branch(branch_name=BRANCH)
    upstream.commit(
        subject="Coat", day=day_after(count=3), files={Path("door.py"): "green\n"}
    )
    upstream.merge_pull_request(
        number=7, branch_name=BRANCH, day=day_after(count=4), merger_name="Reviewer"
    )
    observed_world.notes.save_plans(
        minimal_plan(default_repository=str(FORK), items=[manifest_item("other")]),
        day=day_after(count=9),
    )

    past = past_of(observed_world)

    door = next(
        piece for piece in past.pieces if piece.reference.item_identifier == "door"
    )
    assert (door.end, door.ended_at.date()) == (WorkEnd.FINISHED, day_after(count=4))
    assert door.change in past.changes
    assert door.is_start_known is False


def test_a_merge_nobody_but_others_wrote_is_no_work_of_the_owner(
    observed_world: ObservedWorld,
):
    """
    It finishes the piece all the same, since its result is there.
    """
    upstream = observed_world.upstream
    save_door(observed_world, day=1, status=ItemStatus.IN_PROGRESS)
    upstream.start_branch(branch_name=BRANCH)
    upstream.commit(subject="Coat", day=day_after(count=3), author_name="Colleague")
    upstream.merge_pull_request(number=7, branch_name=BRANCH, day=day_after(count=4))

    past = past_of(observed_world)

    (door,) = past.pieces
    assert (door.end, door.change.merge_credit) == (
        WorkEnd.FINISHED,
        MergeCredit.SOMEBODY_ELSE,
    )
    assert past.changes == ()


@pytest.mark.parametrize(
    ("focus_area_name", "group"),
    [("tooling", WorkGroup.TOOLS), ("company", WorkGroup.OTHER)],
)
def test_work_merged_where_no_plan_looks_is_for_what_its_repository_serves(
    observed_world: ObservedWorld, focus_area_name: str, group: WorkGroup
):
    """
    The owner names such a repository with its area, and the last look saw the merge.
    """
    shop = Repository(owner="someone", name="shop")
    reference = PullRequestReference(repository=shop, number=4)
    merged_at = LOOK - timedelta(days=3)
    source = observed_world.pull_requests
    source.records[reference] = replace(
        MERGED, merged_at=merged_at, title="Count the stock", changed_line_count=40
    )
    source.commit_authors_by_reference[reference] = frozenset(
        {CommitAuthor(name="Someone", email="someone@example.com")}
    )

    past = past_of(
        observed_world,
        owner=replace(
            OWNER,
            other_repositories=(
                RepositoryOfArea(repository=shop, focus_area_name=focus_area_name),
            ),
        ),
    )

    assert past.merged_elsewhere == (
        MergedPullRequest(
            repository=shop,
            pull_request_number=4,
            landed_at=datetime.combine(merged_at.date(), time(), tzinfo=UTC),
            hand_written_line_count=40,
            merge_credit=MergeCredit.OWN_COMMIT,
            group=group,
        ),
    )


def test_a_merge_seen_in_a_named_repository_of_a_plan_counts_once_for_its_area(
    observed_world: ObservedWorld,
):
    """
    The commits show it and the last look lists it too.
    """
    upstream = observed_world.upstream
    save_door(observed_world, day=1, status=ItemStatus.IN_PROGRESS)
    upstream.start_branch(branch_name=BRANCH)
    upstream.commit(subject="Coat", day=day_after(count=3))
    upstream.merge_pull_request(number=7, branch_name=BRANCH, day=day_after(count=4))
    reference = PullRequestReference(repository=upstream.repository, number=7)
    source = observed_world.pull_requests
    source.records[reference] = replace(
        MERGED, merged_at=LOOK - timedelta(days=3), changed_line_count=40
    )
    source.commit_authors_by_reference[reference] = frozenset(
        {CommitAuthor(name="Someone", email="someone@example.com")}
    )

    past = past_of(
        observed_world,
        owner=replace(
            OWNER,
            other_repositories=(
                RepositoryOfArea(
                    repository=upstream.repository, focus_area_name="company"
                ),
            ),
        ),
    )

    assert [
        (change.repository, change.pull_request_number, change.group)
        for change in (*past.changes, *past.merged_elsewhere)
    ] == [(upstream.repository, 7, WorkGroup.OTHER)]


@pytest.mark.parametrize(
    ("closed_on", "expected_end", "is_open"),
    [(9, WorkEnd.LEFT, False), (None, None, True)],
)
def test_a_pull_request_closed_without_merging_ends_a_piece(
    observed_world: ObservedWorld,
    closed_on: int | None,
    expected_end: WorkEnd | None,
    is_open: bool,
):
    """
    The plan still says that the work goes on.
    """
    save_door(
        observed_world, day=1, status=ItemStatus.IN_PROGRESS, pull_request_number=5
    )
    pull_request = opened(number=5, closed_on=closed_on)
    observed_world.pull_requests.dated_issues[FORK] = [pull_request]

    door = only_piece(observed_world)

    assert (door.end, door.pull_request) == (expected_end, pull_request)
    assert door.open_pull_request == (pull_request if is_open else None)
    assert door.ended_at == (
        None
        if closed_on is None
        else datetime.combine(day_after(count=closed_on), time(9), tzinfo=UTC)
    )


def test_what_the_owner_opened_outside_the_plans_is_kept(observed_world: ObservedWorld):
    """
    The pull request of the piece and what somebody else opened are not among it.
    """
    save_door(
        observed_world, day=1, status=ItemStatus.IN_PROGRESS, pull_request_number=5
    )
    note = opened(number=7, is_pull_request=False)
    observed_world.pull_requests.dated_issues[FORK] = [
        opened(number=5),
        opened(number=6, author_name="Reviewer"),
        note,
    ]

    assert past_of(observed_world).opened_works == (
        OpenedWork(repository=FORK, number=7, opened_at=note.opened_at),
    )


def test_a_commit_a_program_wrote_is_no_work_on_a_piece(observed_world: ObservedWorld):
    """
    Only the bot committed to the branch.
    """
    save_door(observed_world, day=1, status=ItemStatus.NOT_STARTED)
    observed_world.fork.start_branch(branch_name=BRANCH)
    observed_world.fork.commit(
        subject="Update the locks",
        day=day_after(count=4),
        files={Path("lock.txt"): "2"},
        author_name="helper[bot]",
    )
    observed_world.fork.return_to_default_branch()

    assert only_piece(observed_world).started_at is None


def test_a_piece_written_down_as_begun_has_no_known_start(
    observed_world: ObservedWorld,
):
    """
    No commit says since when.
    """
    save_door(observed_world, day=1, status=ItemStatus.IN_PROGRESS)
    door = only_piece(observed_world)
    assert door.started_at == door.written_at
    assert door.is_start_known is False


@pytest.mark.parametrize(
    ("status", "expected"), [(ItemStatus.DEFERRED, True), (ItemStatus.BLOCKED, False)]
)
def test_a_deferred_piece_is_set_aside(observed_world: ObservedWorld, status, expected):
    """
    A blocked piece is still expected of the owner.
    """
    save_door(observed_world, day=1, status=status)
    assert only_piece(observed_world).is_set_aside is expected
