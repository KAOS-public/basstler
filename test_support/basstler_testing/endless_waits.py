"""
The plans whose items wait on one end of every kind, read as they stood at one moment.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from basstler.github.pull_request_state import LivePullRequests, PullRequestRecord
from basstler.github.repository import Repository
from basstler.github.stack_configuration import (
    CommittedStackConfiguration,
    StackSetting,
)
from basstler.github.states import CombinedCheckState, RestPullRequestState
from basstler.plan.dependencies import PlanDirectory
from basstler.plan.item_live_state import ConflictSource
from basstler.recommender.waits import Waits
from basstler.recommender.work_activity import WorkActivity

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
    A draft without a recent commit that merges cleanly, though its label says it
    conflicts.
    """

    DRAFTED_AND_FAILING = "kinds/drafted-and-failing"
    """
    A draft without a recent commit, whose checks fail.
    """

    DRAFTED_AND_CONFLICTING = "kinds/drafted-and-conflicting"
    """
    A draft without a recent commit that conflicts with its base, though no label says
    so.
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

    BUILDABLE = "kinds/buildable"
    """
    Waits on :attr:`DRAFTED_LONG_AGO` and :attr:`OPEN_FOR_REVIEW`, both clean.
    """

    BUILDABLE_AFTER_MERGING = "kinds/buildable-after-merging"
    """
    Waits on :attr:`DRAFTED_AND_CONFLICTING` alone.
    """

    BEGUN = "kinds/begun"
    """
    Waits on :attr:`OPEN_FOR_REVIEW`, with an open pull request of its own.
    """

    STACKED = "kinds/stacked"
    """
    A quiet draft that merges into the branch it is stacked on, :attr:`OPEN_FOR_REVIEW`,
    and not into the default branch.
    """

    BUILDABLE_ON_THE_STACK = "kinds/buildable-on-the-stack"
    """
    Waits on :attr:`STACKED` alone.
    """

    UNDECIDED_AND_HELD = "kinds/undecided-and-held"
    """
    Waits on :attr:`OPEN_FOR_REVIEW`, and on the answer to a written question.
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


@dataclass(frozen=True, kw_only=True)
class ConflictingBranches(ConflictSource):
    """
    Conflicts of the pairs of branches named, and of no other.
    """

    kept_apart: frozenset[tuple[str, str]]
    """
    Each branch and the base it does not merge into.
    """

    def probes(self, *, repository: Repository) -> bool:
        return repository == REPOSITORY

    def conflicting_paths(self, *, base: str, head: str) -> tuple[str, ...]:
        return ("module.py",) if (head, base) in self.kept_apart else ()


def pull_request_records() -> dict[int, PullRequestRecord]:
    """
    :return: The state of the dataset's pull requests, by number.
    """
    needs_resolution_label = CommittedStackConfiguration().values()[
        StackSetting.NEEDS_RESOLUTION_LABEL
    ]
    open_draft = PullRequestRecord(
        state=RestPullRequestState.OPEN,
        draft=True,
        base="main",
        merges_into_default_branch=True,
    )
    return {
        1: open_draft,
        2: replace(open_draft, labels=[needs_resolution_label]),
        3: replace(open_draft, check_state=CombinedCheckState.FAILURE),
        4: replace(open_draft, draft=False),
        5: PullRequestRecord(state=RestPullRequestState.CLOSED),
        6: PullRequestRecord(state=RestPullRequestState.CLOSED, merged_at=READ_AT),
        7: replace(open_draft, check_state=CombinedCheckState.SUCCESS),
        8: open_draft,
        9: open_draft,
        10: replace(
            open_draft, base="open-for-review", merges_into_default_branch=False
        ),
    }


def read_activity() -> WorkActivity:
    """
    :return: The state of the dataset's pull requests and branches.
    """
    return WorkActivity(
        followed_repository=REPOSITORY,
        conflict_source=ConflictingBranches(
            kept_apart=frozenset(
                {("drafted-and-conflicting", "main"), ("stacked", "main")}
            )
        ),
        read_at=READ_AT,
        last_commit_times={
            "main": READ_AT,
            "open-for-review": READ_AT,
            "drafted-lately": READ_AT - timedelta(hours=3),
            "drafted-and-passing": READ_AT - timedelta(hours=3),
            "drafted-long-ago": READ_AT - timedelta(days=20),
            "drafted-and-failing": READ_AT - timedelta(days=20),
            "drafted-and-conflicting": READ_AT - timedelta(days=20),
            "begun": READ_AT - timedelta(hours=3),
            "stacked": READ_AT - timedelta(days=20),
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


def read_waits(*, activity: WorkActivity | None = None) -> Waits:
    """
    :param activity: What was read of GitHub and git, :func:`read_activity` by default.
    :return: The waits of the dataset's plans.
    """
    return Waits.read(
        plan_directory=PlanDirectory(directory=DatasetLocation.ENDLESS_WAITS_PLANS),
        activity=activity or read_activity(),
    )
