"""
What became of the work so far: when each planned piece was written down, began and
ended, and what each merged pull request took.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from functools import cached_property
from itertools import pairwise

from basstler.github.issue import DatedIssue
from basstler.github.repository import HasRepository, Repository
from basstler.plan.dependencies import ItemReference
from basstler.recommender.owner_identity import (
    MergeCredit,
    OwnerIdentity,
    RepositoryOfArea,
)
from basstler.recommender.priority_policy import PriorityPolicy, WorkMatcher

# %% what work is for


class WorkGroup(StrEnum):
    """
    What a piece of work is for, as far as the repository or the plan holding it says.
    """

    TOOLS = "own tools"
    """
    The owner's own tools.
    """

    RESEARCH = "research code"
    """
    Everything else the plans' repositories hold.
    """

    OTHER = "other work"
    """
    The work of a repository the owner names with another area than the tools.
    """


@dataclass(frozen=True, kw_only=True)
class WorkGrouping:
    """
    What tells work on the owner's own tools from the rest: the topics the policy
    declares in its one area with a most share.
    """

    tools_area_name: str | None
    """
    The area of the owner's own tools, ``None`` when the policy leaves it open.
    """

    tool_matchers: tuple[WorkMatcher, ...]
    """
    What marks work as about them.
    """

    other_repositories: tuple[RepositoryOfArea, ...] = ()
    """
    The repositories the owner names with the area their work serves.
    """

    @classmethod
    def from_policy(
        cls, *, policy: PriorityPolicy, owner: OwnerIdentity
    ) -> WorkGrouping:
        """
        :param policy: The owner's policy.
        :param owner: Whose repositories they are.
        :return: The grouping its topics give.
        """
        target = policy.capped_target
        area_name = None if target is None else target.focus_area_name
        return cls(
            tools_area_name=area_name,
            tool_matchers=tuple(
                topic.work_matcher
                for topic in policy.topics
                if topic.focus_area_name == area_name
            ),
            other_repositories=owner.other_repositories,
        )

    @property
    def tool_path_patterns(self) -> tuple[str, ...]:
        """
        Where the owner's tools are in a repository that holds other code too.
        """
        return tuple(
            pattern
            for matcher in self.tool_matchers
            for pattern in matcher.path_patterns
        )

    def group_of_repository(self, *, repository: Repository | None) -> WorkGroup | None:
        """
        :param repository: A repository, ``None`` for an unknown one.
        :return: What all work in it is for, ``None`` when nothing says it of all.
        """
        if any(repository in matcher.repositories for matcher in self.tool_matchers):
            return WorkGroup.TOOLS
        area_name = self._area_name_by_repository.get(repository)
        if area_name is None:
            return None
        return self.group_of_area(focus_area_name=area_name)

    def group_of_area(self, *, focus_area_name: str) -> WorkGroup:
        """
        :param focus_area_name: The area a repository the owner names serves.
        :return: What the work in it is for.
        """
        is_for_tools = focus_area_name == self.tools_area_name
        return WorkGroup.TOOLS if is_for_tools else WorkGroup.OTHER

    @cached_property
    def _area_name_by_repository(self) -> dict[Repository, str]:
        """
        The area of each repository the owner names with one.
        """
        return {
            other.repository: other.focus_area_name for other in self.other_repositories
        }

    def group_of_item(
        self, *, repository: Repository | None, plan_id: str, focus: tuple[str, ...]
    ) -> WorkGroup:
        """
        :param repository: Where an item's work is done, ``None`` when no plan says.
        :param plan_id: Its plan.
        :param focus: The areas its plan serves.
        :return: What the item is for: tools when its plan is about them or a keyword is
            its plan's name, otherwise what its repository is for.
        """
        is_for_tools = self.tools_area_name in focus or any(
            plan_id in matcher.keywords for matcher in self.tool_matchers
        )
        if is_for_tools:
            return WorkGroup.TOOLS
        return self.group_of_repository(repository=repository) or WorkGroup.RESEARCH


# %% a merged pull request


@dataclass(frozen=True, kw_only=True)
class MergedPullRequest(HasRepository):
    """
    A merged pull request with its size and what it is for.
    """

    pull_request_number: int
    """
    Its number in the repository it was merged in.
    """

    landed_at: datetime
    """
    When it was merged.
    """

    hand_written_line_count: int
    """
    The lines it adds and removes, without generated files, data and moved lines.
    """

    merge_credit: MergeCredit
    """
    Whose work it is.
    """

    group: WorkGroup
    """
    What it is for.
    """


@dataclass(frozen=True, kw_only=True)
class LandedChange(MergedPullRequest):
    """
    A pull request merged into the default branch, with what its commits say of it.
    """

    branch_name: str | None
    """
    The branch it came from, ``None`` when the merge does not say.
    """

    began_at: datetime
    """
    When its first commit was written.
    """

    last_written_at: datetime
    """
    When its last commit was written.
    """

    commit_day_count: int
    """
    The number of days its commits were written on.
    """

    is_merged_by_author: bool
    """
    Whether somebody who wrote it merged it, so that it needed nobody else.
    """

    @property
    def identity(self) -> tuple[int, datetime, datetime]:
        """
        What stays the same when the same commits are merged once more, or are read
        under another name of the repository.
        """
        return (self.pull_request_number, self.began_at, self.last_written_at)

    @property
    def wait_after_last_commit(self) -> timedelta:
        """
        How long it was left as it is until it was merged.
        """
        return self.landed_at - self.last_written_at


# %% an issue or a pull request


@dataclass(frozen=True, kw_only=True)
class OpenedWork(HasRepository):
    """
    An issue or a pull request the owner opened that no plan names.
    """

    number: int
    """
    Its number in the repository, which counts both alike.
    """

    opened_at: datetime
    """
    When it was opened.
    """


# %% a planned piece


class WorkEnd(StrEnum):
    """
    How a piece of work was over.
    """

    FINISHED = "finished"
    """
    Its result landed.
    """

    LEFT = "left"
    """
    It is over without a result of its own: given up, or put into another piece.
    """


@dataclass(frozen=True, kw_only=True)
class PlannedPiece:
    """
    One item of a plan, followed from the day it was written down.
    """

    reference: ItemReference
    """
    The item, by the last plan that held it.
    """

    written_at: datetime
    """
    When it came into a plan.
    """

    started_at: datetime | None
    """
    When its work was first seen underway, ``None`` when it never began.
    """

    ended_at: datetime | None
    """
    When it was over, ``None`` while it is not.
    """

    end: WorkEnd | None
    """
    How it ended, ``None`` while it is not over.
    """

    group: WorkGroup
    """
    What it is for.
    """

    planned_size: str | None
    """
    The size bucket its plan named before its work began, ``None`` when it named none.
    """

    latest_size: str | None
    """
    The size bucket its plan named last, ``None`` when it names none.
    """

    is_waited_for: bool
    """
    Whether another piece depended on it before its work began.
    """

    change: LandedChange | None
    """
    Its merged pull request, ``None`` when none is known.
    """

    change_days: tuple[date, ...]
    """
    The days it was worked on or its text was changed by hand, the earliest first.
    """

    pull_request: DatedIssue | None = None
    """
    The pull request its plan names, as GitHub lists it, ``None`` without one that can
    be read.
    """

    depends_on_another: bool = False
    """
    Whether its plan names a piece that comes before it.
    """

    is_set_aside: bool = False
    """
    Whether it is put off or handed over, so that nobody expects the owner to end it.
    """

    is_from_before_record: bool = False
    """
    Whether it was there when the record begins, so that when it was written is unknown.
    """

    is_start_known: bool = True
    """
    Whether its start was seen; not when it had begun as it was written down and no
    commit says since when.
    """

    @property
    def open_pull_request(self) -> DatedIssue | None:
        """
        Its pull request while it is neither merged nor closed, ``None`` otherwise.
        """
        if self.pull_request is None or not self.pull_request.is_open_pull_request:
            return None
        return self.pull_request

    @property
    def was_over_when_written(self) -> bool:
        """
        Whether it was only written down once it was finished.
        """
        return self.ended_at is not None and self.ended_at <= self.written_at

    def is_half_finished_at(self, *, moment: datetime) -> bool:
        """
        :param moment: A moment.
        :return: Whether its work had begun and not ended by then.
        """
        return (
            self.started_at is not None
            and self.started_at <= moment
            and not self.is_set_aside
            and (self.ended_at is None or self.ended_at > moment)
        )

    def ended_within(self, *, limit: timedelta, end: WorkEnd) -> bool:
        """
        :param limit: A time after the start.
        :param end: A way to end.
        :return: Whether it ended that way no later than that.
        """
        return (
            self.end is end
            and self.started_at is not None
            and self.ended_at is not None
            and self.ended_at - self.started_at <= limit
        )

    def went_quiet_on(self, *, pause: timedelta, looked_at: datetime) -> date | None:
        """
        :param pause: How long nobody has to touch a piece for it to count as quiet.
        :param looked_at: When it is looked at.
        :return: The last day it was worked on before the first such pause, ``None``
            when it had none before it ended.
        """
        last_day = (self.ended_at or looked_at).date()
        return next(
            (
                day
                for day, next_day in pairwise((*self.change_days, last_day))
                if next_day - day >= pause
            ),
            None,
        )


# %% the whole past


@dataclass(frozen=True, kw_only=True)
class Outcome:
    """
    What became of some pieces within a time after their start.
    """

    case_count: int
    """
    How many pieces are old enough to know.
    """

    finished_count: int
    """
    How many of them were finished in time.
    """

    left_count: int
    """
    How many of them left the plans in time without a result of their own.
    """

    @property
    def finished_share(self) -> float:
        """
        The part of them finished in time, 0 without a case.
        """
        return self.finished_count / self.case_count if self.case_count else 0


@dataclass(frozen=True, kw_only=True)
class WorkPast:
    """
    Everything known of the work up to the moment it is looked at.
    """

    looked_at: datetime
    """
    When it is looked at.
    """

    pieces: tuple[PlannedPiece, ...]
    """
    Every piece any plan ever held.
    """

    changes: tuple[LandedChange, ...]
    """
    Every merged pull request the owner wrote a commit of, planned or not, the gathering
    ones left out.
    """

    merged_elsewhere: tuple[MergedPullRequest, ...] = ()
    """
    What the owner merged into the repositories no plan covers.
    """

    opened_works: tuple[OpenedWork, ...] = ()
    """
    What the owner opened outside the plans, in the repositories that can be listed.
    """

    @cached_property
    def record_start(self) -> datetime:
        """
        When the first piece came into a plan.
        """
        return min(piece.written_at for piece in self.pieces)

    @cached_property
    def started_pieces(self) -> tuple[PlannedPiece, ...]:
        """
        The pieces whose work began and that are not set aside, the first one leading.
        """
        return tuple(
            sorted(
                (
                    piece
                    for piece in self.pieces
                    if piece.started_at is not None and not piece.is_set_aside
                ),
                key=lambda piece: piece.started_at,
            )
        )

    @cached_property
    def followed_pieces(self) -> tuple[PlannedPiece, ...]:
        """
        The started pieces seen from their start on, which alone say how long work
        takes.
        """
        return tuple(
            piece
            for piece in self.started_pieces
            if piece.is_start_known and not piece.was_over_when_written
        )

    def half_finished_at(self, *, moment: datetime) -> tuple[PlannedPiece, ...]:
        """
        :param moment: A moment.
        :return: The pieces begun and not ended by then.
        """
        return tuple(
            piece
            for piece in self.started_pieces
            if piece.is_half_finished_at(moment=moment)
        )

    def outcome_within(
        self, *, limit: timedelta, pieces: tuple[PlannedPiece, ...] | None = None
    ) -> Outcome:
        """
        :param limit: A time after the start.
        :param pieces: The pieces to look at, every one of :attr:`followed_pieces` when
            ``None``.
        :return: What became of those that began at least that long ago.
        """
        known = [
            piece
            for piece in (self.followed_pieces if pieces is None else pieces)
            if piece.started_at <= self.looked_at - limit
        ]
        return Outcome(
            case_count=len(known),
            finished_count=sum(
                piece.ended_within(limit=limit, end=WorkEnd.FINISHED) for piece in known
            ),
            left_count=sum(
                piece.ended_within(limit=limit, end=WorkEnd.LEFT) for piece in known
            ),
        )
