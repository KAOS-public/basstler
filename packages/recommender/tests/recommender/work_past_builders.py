"""
Finished and open pieces of an invented past, dated by days after its first one.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from basstler.github.account import GitHubAccount
from basstler.github.issue import DatedIssue, ListedPullRequest
from basstler.github.repository import Repository
from basstler.plan.dependencies import ItemReference
from basstler.recommender.owner_identity import MergeCredit
from basstler.recommender.work_past import (
    LandedChange,
    OpenedWork,
    PlannedPiece,
    WorkEnd,
    WorkGroup,
    WorkPast,
)

TOOLBOX = Repository(owner="someone", name="toolbox")
"""
The repository of the invented person's own tools.
"""

ROBOT = Repository(owner="team", name="robot")
"""
The repository of the invented person's research.
"""

FIRST_MOMENT = datetime(2030, 1, 7, 12, tzinfo=UTC)
"""
The Monday the invented past begins.
"""


def moment(days: float) -> datetime:
    """
    :param days: How long after the first moment.
    :return: The moment.
    """
    return FIRST_MOMENT + timedelta(days=days)


def landed_change(
    *,
    landed: float,
    began: float | None = None,
    lines: int = 100,
    number: int = 1,
    group: WorkGroup = WorkGroup.TOOLS,
    last_written: float | None = None,
    is_merged_by_author: bool = True,
) -> LandedChange:
    """
    :param landed: The day it came into the default branch.
    :param began: The day of its first commit, by default the one it landed on.
    :param lines: Its lines written by hand.
    :param number: Its pull request's number.
    :param group: What it is for.
    :param last_written: The day of its last commit, by default the first one's.
    :param is_merged_by_author: Whether nobody else was needed.
    :return: The change.
    """
    first_day = landed if began is None else began
    return LandedChange(
        repository=TOOLBOX if group is WorkGroup.TOOLS else ROBOT,
        pull_request_number=number,
        branch_name=f"work-{number}",
        began_at=moment(first_day),
        last_written_at=moment(first_day if last_written is None else last_written),
        landed_at=moment(landed),
        hand_written_line_count=lines,
        commit_day_count=1,
        is_merged_by_author=is_merged_by_author,
        merge_credit=MergeCredit.OWN_COMMIT,
        group=group,
    )


def open_pull_request(
    *, number: int = 1, is_draft: bool = False, updated: float = 1
) -> DatedIssue:
    """
    :param number: Its number in the toolbox.
    :param is_draft: Whether it is a draft.
    :param updated: The day anything happened on it last.
    :return: A pull request neither merged nor closed.
    """
    return DatedIssue(
        number=number,
        url=TOOLBOX.pull_request_url(number=number),
        title=f"Change {number}",
        author=GitHubAccount(login=TOOLBOX.owner),
        assignees=(),
        listed_pull_request=ListedPullRequest(),
        opened_at=moment(1),
        updated_at=moment(updated),
        is_draft=is_draft,
    )


def piece(
    *,
    name: str = "piece",
    plan: str = "plan",
    written: float = 0,
    started: float | None = None,
    ended: float | None = None,
    end: WorkEnd | None = None,
    group: WorkGroup = WorkGroup.TOOLS,
    planned_size: str | None = None,
    is_waited_for: bool = False,
    change: LandedChange | None = None,
    last_changed: float | None = None,
    days: tuple[float, ...] | None = None,
    is_set_aside: bool = False,
    is_from_before_record: bool = False,
    is_start_known: bool = True,
    pull_request: DatedIssue | None = None,
    depends_on_another: bool = False,
) -> PlannedPiece:
    """
    :param name: Its id in its plan.
    :param plan: Its plan.
    :param written: The day it was written down.
    :param started: The day its work began.
    :param ended: The day it was over.
    :param end: How it ended, by default finished when it is over.
    :param group: What it is for.
    :param planned_size: The size its plan named before the work began.
    :param is_waited_for: Whether another piece depends on it.
    :param change: Its merged pull request.
    :param last_changed: The last day it was worked on, by default the day it started.
    :param days: Every day it was worked on, by default the last one alone.
    :param is_set_aside: Whether it is deferred or handed over.
    :param is_from_before_record: Whether nobody knows when it was written down.
    :param is_start_known: Whether its start was seen.
    :param pull_request: Its pull request, as GitHub lists it.
    :param depends_on_another: Whether its plan names a piece that comes before it.
    :return: The piece.
    """
    default_end = None if ended is None else WorkEnd.FINISHED
    last_day = started if last_changed is None else last_changed
    last_day_alone = () if last_day is None else (last_day,)
    return PlannedPiece(
        reference=ItemReference(
            notes_repository=TOOLBOX, plan_id=plan, item_identifier=name
        ),
        written_at=moment(written),
        started_at=None if started is None else moment(started),
        ended_at=None if ended is None else moment(ended),
        end=end or default_end,
        group=group,
        planned_size=planned_size,
        latest_size=planned_size,
        is_waited_for=is_waited_for,
        change=change,
        change_days=tuple(
            moment(day).date() for day in (last_day_alone if days is None else days)
        ),
        is_set_aside=is_set_aside,
        is_from_before_record=is_from_before_record,
        is_start_known=is_start_known,
        pull_request=pull_request,
        depends_on_another=depends_on_another,
    )


def past(
    *pieces: PlannedPiece,
    changes: tuple[LandedChange, ...] = (),
    opened_works: tuple[OpenedWork, ...] = (),
    looked: float = 100,
) -> WorkPast:
    """
    :param pieces: The planned pieces.
    :param changes: Merged changes no plan holds.
    :param opened_works: Issues and pull requests no plan holds.
    :param looked: The day it is looked at.
    :return: The past.
    """
    return WorkPast(
        looked_at=moment(looked),
        pieces=pieces,
        changes=(
            *changes,
            *(known.change for known in pieces if known.change is not None),
        ),
        opened_works=opened_works,
    )
