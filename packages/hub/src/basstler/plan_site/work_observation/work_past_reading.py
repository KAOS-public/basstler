"""
Everything known of the work so far, read from the plans' history, the branches and the
merged pull requests together.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, time
from functools import cached_property

from basstler.plan_site.work_observation.item_lives import ItemLife, ItemLives
from basstler.plan_site.work_observation.landed_changes import LandedChangeReading
from basstler.plan_site.work_observation.landed_work import Landing
from basstler.plan_site.work_observation.state_gathering import StateGathering
from basstler.recommender.observations import ObservedEnd
from basstler.recommender.private_inputs import SetAsideReason
from basstler.recommender.work_reference import WorkReferenceText
from basstler.recommender.work_past import (
    LandedChange,
    PlannedPiece,
    WorkEnd,
    WorkGrouping,
    WorkPast,
)

END_BY_REASON = {
    SetAsideReason.FINISHED: WorkEnd.FINISHED,
    SetAsideReason.DONE_ELSEWHERE: WorkEnd.FINISHED,
    SetAsideReason.SUPERSEDED: WorkEnd.LEFT,
}
"""
How work is over that is set aside for good, by the reason; for any other reason it only
waits.
"""


@dataclass(frozen=True, kw_only=True)
class WorkPastReading:
    """
    Reads the past of the work of one plan hub.
    """

    gathering: StateGathering
    """
    The plans and the repositories, and what the last look observed.
    """

    grouping: WorkGrouping
    """
    What tells the owner's tools from the rest.
    """

    def work_past(self) -> WorkPast:
        """
        :raises RegistryUnreadableError: If the registry was never read.
        :raises RegistryFileMissing: If its notes hold no hub file.
        :return: What became of the work so far.
        """
        lives = ItemLives.from_histories(histories=self.gathering.notes_histories)
        return WorkPast(
            looked_at=self.gathering.look.made_at,
            pieces=tuple(self._piece(life=life) for life in lives.every_life),
            changes=self.changes,
        )

    @cached_property
    def changes(self) -> tuple[LandedChange, ...]:
        """
        Every pull request of the owner merged where the plans' work ends up, once: a
        repository a plan still names by a former owner holds the same ones.
        """
        listed = self.gathering.hub.listed_repositories
        owner_names = frozenset(repository.owner.casefold() for repository in listed)
        listed_last = sorted(
            self._landings, key=lambda landing: landing.repository in listed
        )
        changes = (
            change
            for landing in listed_last
            for change in LandedChangeReading(
                repository=landing.repository,
                git=self.gathering.look.copy_of(repository=landing.repository).git,
                history=landing.history,
                grouping=self.grouping,
                branch_owner_names=(
                    None if landing.repository in listed else owner_names
                ),
            ).changes()
        )
        return tuple({change.identity: change for change in changes}.values())

    @property
    def _landings(self) -> tuple[Landing, ...]:
        """
        Each repository the plans' work ends up in, once.
        """
        branch_works = self.gathering.branch_work_by_repository.values()
        return tuple(
            {
                landing.repository: landing
                for branch_work in branch_works
                for landing in branch_work.landings
            }.values()
        )

    @cached_property
    def _change_by_branch(self) -> dict[tuple[str, str], LandedChange]:
        """
        The first merge of each branch, by the name of its repository, which a fork and
        its upstream share, and its own.
        """
        latest_first = sorted(
            self.changes, key=lambda change: change.landed_at, reverse=True
        )
        return {
            (change.repository.name.casefold(), change.branch_name): change
            for change in latest_first
            if change.branch_name is not None
        }

    def _change_of(self, *, life: ItemLife) -> LandedChange | None:
        """
        :param life: An item.
        :return: Its merged pull request, ``None`` when none of its branches was merged.
        """
        if life.repository is None:
            return None
        repository_name = life.repository.name.casefold()
        merged = (
            self._change_by_branch.get((repository_name, branch_name))
            for branch_name in sorted(life.branch_names)
        )
        return next((change for change in merged if change is not None), None)

    def _moments_worked_on(self, *, life: ItemLife) -> Iterator[datetime]:
        """
        :param life: An item.
        :return: When a person wrote a commit of its branches; those from before it was
            written down are left out, since a branch may be older than its work.
        """
        change = self._change_of(life=life)
        if change is not None:
            for moment in (change.began_at, change.last_written_at):
                if moment >= life.written_at:
                    yield moment
        branch_work = self.gathering.branch_work_by_repository.get(life.repository)
        if branch_work is None:
            return
        for branch_name in life.branch_names:
            for commit in branch_work.ownership.commits_of(branch_name=branch_name):
                moment = commit.change.authored_at
                if moment >= life.written_at and not commit.is_by_bot:
                    yield moment

    def _observed_end_of(self, *, life: ItemLife) -> ObservedEnd | None:
        """
        :param life: An item.
        :return: What the last look saw for certain of its end, ``None`` for nothing.
        """
        observed = self.gathering.look.previous.work_by_name.get(
            WorkReferenceText().caseless_name_of(reference=life.reference)
        )
        return None if observed is None else observed.certain_end

    def _piece(self, *, life: ItemLife) -> PlannedPiece:
        """
        :param life: An item as its plans tell it.
        :return: The item with what its branches, its pull request and the last look
            say.
        """
        change = self._change_of(life=life)
        moments = set(self._moments_worked_on(life=life))
        observed_end = self._observed_end_of(life=life)
        end, ended_at = life.end, life.ended_at
        if change is not None and end is not WorkEnd.FINISHED:
            end, ended_at = WorkEnd.FINISHED, change.landed_at
        elif observed_end is not None and end is None:
            end = END_BY_REASON.get(observed_end.state)
            seen_at = datetime.combine(observed_end.seen_at, time(), tzinfo=UTC)
            ended_at = None if end is None else seen_at
        if change is not None:
            ended_at = min(ended_at, change.landed_at)
        started_at = min(filter(None, (life.started_at, *moments)), default=None)
        days = life.change_days | {moment.date() for moment in moments}
        return PlannedPiece(
            reference=life.reference,
            written_at=life.written_at,
            started_at=started_at,
            ended_at=ended_at,
            end=end,
            group=self.grouping.group_of_item(
                repository=life.repository,
                plan_id=life.reference.plan_id,
                focus=life.focus,
            ),
            planned_size=life.size_before_start,
            latest_size=life.latest_size,
            is_waited_for=life.is_waited_for,
            change=change,
            change_days=tuple(
                sorted(
                    {day for day in days if day >= started_at.date()}
                    | {started_at.date()}
                )
                if started_at is not None
                else ()
            ),
            is_set_aside=end is None and observed_end is not None,
            is_from_before_record=life.is_from_before_record,
            is_start_known=started_at is not None and started_at > life.written_at,
        )
