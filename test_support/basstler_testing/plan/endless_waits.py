"""
The plans whose items wait on one end of every kind, read as they stood at one moment.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum

from basstler.github.pull_request_state import LivePullRequests, PullRequestRecord
from basstler.github.repository import Repository
from basstler.github.states import CombinedCheckState, RestPullRequestState
from basstler.plan.dependencies import PlanDirectory
from basstler.plan.waits.graph import WaitGraph
from basstler.plan.waits.work_activity import WorkActivity

from basstler_testing.constants.paths import DatasetLocation

REPOSITORY = Repository.parse(text="owner/repo")
"""
The repository whose items are followed.
"""

READ_AT = datetime(2026, 12, 23, tzinfo=UTC)
"""
The moment the plans are read.
"""


class AwaitedItem(StrEnum):
    """
    The items of the dataset, each named after the state it is in.
    """

    DRAFTED_LATELY = "kinds/drafted-lately"
    """
    A draft with a commit of today, whose checks have not reported.
    """

    DRAFTED_AND_PASSING = "kinds/drafted-and-passing"
    """
    A draft with a commit of today, whose checks pass.
    """

    DRAFTED_LONG_AGO = "kinds/drafted-long-ago"
    """
    A draft without a recent commit, whose checks did not fail.
    """

    DRAFTED_AND_FAILING = "kinds/drafted-and-failing"
    """
    A draft without a recent commit, whose checks fail.
    """

    OPEN_FOR_REVIEW = "kinds/open-for-review"
    """
    A pull request out of draft.
    """

    CLOSED = "kinds/closed"
    """
    A pull request closed without merging.
    """

    MERGED = "kinds/merged"
    """
    A merged pull request.
    """

    UNDECIDED = "kinds/undecided"
    """
    Blocked by a written question.
    """

    STARTABLE = "kinds/startable"
    """
    Not started, and waiting on nothing.
    """

    PUT_OFF = "kinds/put-off"
    """
    Deferred.
    """

    ELSEWHERE = "kinds/elsewhere"
    """
    Of another repository.
    """

    ABANDONED_BRANCH = "kinds/abandoned-branch"
    """
    In progress on a branch that is gone.
    """

    GHOST = "kinds/ghost"
    """
    Named by a dependency, and by nothing else.
    """

    WAITS_ON_MERGED = "kinds/waits-on-merged"
    """
    Waits on nothing open.
    """

    WAITS_ONCE = "kinds/waits-once"
    """
    Waits on :attr:`STARTABLE` alone.
    """

    WAITS_TWICE = "kinds/waits-twice"
    """
    Waits on :attr:`WAITS_ONCE` and :attr:`OPEN_FOR_REVIEW`.
    """

    WAITS_ON_THE_REST = "kinds/waits-on-the-rest"
    """
    Waits on one end of every other kind.
    """

    CHICKEN = "circle/chicken"
    """
    Waits on :attr:`EGG`.
    """

    EGG = "circle/egg"
    """
    Waits on :attr:`CHICKEN`.
    """

    FARMER = "circle/farmer"
    """
    Waits on the circle from outside it.
    """

    READER = "circle/reader"
    """
    Waits on every item of the other plan.
    """


def pull_request_records() -> dict[int, PullRequestRecord]:
    """
    :return: The state of the dataset's pull requests, by number.
    """
    open_draft = PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
    return {
        1: open_draft,
        2: open_draft,
        3: PullRequestRecord(
            state=RestPullRequestState.OPEN,
            draft=True,
            check_state=CombinedCheckState.FAILURE,
        ),
        4: PullRequestRecord(state=RestPullRequestState.OPEN),
        5: PullRequestRecord(state=RestPullRequestState.CLOSED),
        6: PullRequestRecord(state=RestPullRequestState.CLOSED, merged_at=READ_AT),
        7: PullRequestRecord(
            state=RestPullRequestState.OPEN,
            draft=True,
            check_state=CombinedCheckState.SUCCESS,
        ),
    }


def read_activity() -> WorkActivity:
    """
    :return: The state of the dataset's pull requests and branches.
    """
    return WorkActivity(
        followed_repository=REPOSITORY,
        read_at=READ_AT,
        last_commit_times={
            "drafted-lately": READ_AT - timedelta(hours=3),
            "drafted-and-passing": READ_AT - timedelta(hours=3),
            "drafted-long-ago": READ_AT - timedelta(days=20),
            "drafted-and-failing": READ_AT - timedelta(days=20),
        },
        live_pull_requests=LivePullRequests(
            pull_requests_by_repository={
                REPOSITORY.full_name: {
                    str(number): record
                    for number, record in pull_request_records().items()
                }
            }
        ),
    )


def read_wait_graph() -> WaitGraph:
    """
    :return: The waits of the dataset's plans.
    """
    return WaitGraph.read(
        plan_directory=PlanDirectory(directory=DatasetLocation.ENDLESS_WAITS_PLANS),
        activity=read_activity(),
    )
