"""
Everything known of the work so far, read from the plans' history, the branches and the
merged pull requests together.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, time
from functools import cached_property

from basstler.github.account import GitHubAccount
from basstler.github.issue import DatedIssue
from basstler.github.repository import PullRequestReference, Repository
from basstler.plan_site.work_observation.item_lives import ItemLife, ItemLives
from basstler.plan_site.work_observation.landed_changes import LandedChangeReading
from basstler.plan_site.work_observation.landed_work import Landing
from basstler.plan_site.work_observation.state_gathering import StateGathering
from basstler.recommender.observations import ObservedEnd
from basstler.recommender.private_inputs import SetAsideReason
from basstler.recommender.work_reference import WorkReferenceText
from basstler.recommender.work_past import (
    LandedChange,
    MergedPullRequest,
    OpenedWork,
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
class PieceEnd:
    """
    How and when a piece was over.
    """

    end: WorkEnd
    """
    How.
    """

    ended_at: datetime
    """
    When.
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
        return WorkPast(
            looked_at=self.gathering.look.made_at,
            pieces=tuple(self._piece(life=life) for life in self.lives),
            changes=tuple(
                change for change in self.changes if change.merge_credit.is_counted
            ),
            opened_works=self.opened_works,
            merged_elsewhere=tuple(self._merged_elsewhere()),
        )

    @cached_property
    def lives(self) -> tuple[ItemLife, ...]:
        """
        Every item any plan ever held.
        """
        return ItemLives.from_histories(
            histories=self.gathering.notes_histories
        ).every_life

    # %% issues and pull requests

    @cached_property
    def _issue_by_reference(self) -> dict[PullRequestReference, DatedIssue]:
        """
        Every issue and pull request of the repositories the plans name that can be
        listed; one that cannot be read is recorded as a source with a problem.
        """
        repositories = dict.fromkeys(
            (
                *self.gathering.hub.listed_repositories,
                *(life.repository for life in self.lives if life.repository),
            )
        )
        pull_requests = self.gathering.pull_requests
        issues = {
            PullRequestReference(repository=repository, number=issue.number): issue
            for repository in repositories
            for issue in pull_requests.every_issue(repository=repository)
        }
        for repository in repositories:
            failure = pull_requests.read_failure_of(repository=repository)
            self.gathering.look.record(
                name=f"issues of {repository}",
                problem=None if failure is None else failure.error_message(),
            )
        return issues

    def _pull_request_of(self, *, life: ItemLife) -> DatedIssue | None:
        """
        :param life: An item.
        :return: The pull request its plan names, ``None`` without one that can be read.
        """
        if life.repository is None or life.pull_request_number is None:
            return None
        return self._issue_by_reference.get(
            PullRequestReference(
                repository=life.repository, number=life.pull_request_number
            )
        )

    @property
    def opened_works(self) -> tuple[OpenedWork, ...]:
        """
        Every issue and pull request the owner opened that belongs to no item, once even
        where a repository goes by two names.
        """
        owner_names = {
            repository.owner.casefold()
            for repository in self.gathering.hub.listed_repositories
        }
        changes = (self._change_of(life=life) for life in self.lives)
        planned = (
            *(self._pull_request_of(life=life) for life in self.lives),
            *(
                self._issue_by_reference.get(
                    PullRequestReference(
                        repository=change.repository, number=change.pull_request_number
                    )
                )
                for change in changes
                if change is not None
            ),
        )
        planned_urls = {issue.url for issue in planned if issue is not None}
        work_by_url = {
            issue.url: OpenedWork(
                repository=reference.repository,
                number=issue.number,
                opened_at=issue.opened_at,
            )
            for reference, issue in self._issue_by_reference.items()
            if issue.url not in planned_urls
            and issue.author.login.casefold() in owner_names
        }
        return tuple(work_by_url.values())

    # %% merged pull requests

    @cached_property
    def changes(self) -> tuple[LandedChange, ...]:
        """
        Every pull request merged from a branch that may be the owner's where the plans'
        work ends up, once: a repository a plan still names by a former owner holds the
        same ones.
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
                owner=self.gathering.owner,
                opener_by_number=self._opener_by_number_in(
                    repository=landing.repository
                ),
            ).changes()
        )
        return tuple({change.identity: change for change in changes}.values())

    def _opener_by_number_in(
        self, *, repository: Repository
    ) -> dict[int, GitHubAccount]:
        """
        :param repository: A repository work ends up in.
        :return: Who opened each of its pull requests that can be listed, by its number.
        """
        return {
            reference.number: issue.author
            for reference, issue in self._issue_by_reference.items()
            if reference.repository == repository
        }

    def _merged_elsewhere(self) -> Iterator[MergedPullRequest]:
        """
        :return: What the last look saw the owner merge into the repositories they name,
            but what the commits show already and those whose size nothing says.
        """
        area_name_by_repository = {
            other.repository: other.focus_area_name
            for other in self.gathering.owner.other_repositories
        }
        seen_in_commits = {
            (change.repository, change.pull_request_number) for change in self.changes
        }
        for work in self.gathering.look.previous.works:
            merged = work.pull_request
            if (
                merged is None
                or merged.merged_on is None
                or merged.merge_credit is None
                or not merged.merge_credit.is_counted
                or merged.repository not in area_name_by_repository
                or work.changed_line_count is None
                or (merged.repository, merged.number) in seen_in_commits
            ):
                continue
            yield MergedPullRequest(
                repository=merged.repository,
                pull_request_number=merged.number,
                landed_at=datetime.combine(merged.merged_on, time(), tzinfo=UTC),
                hand_written_line_count=work.changed_line_count,
                merge_credit=merged.merge_credit,
                group=self.grouping.group_of_area(
                    focus_area_name=area_name_by_repository[merged.repository]
                ),
            )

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

    # %% one piece of work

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

    def _end_of(
        self, *, life: ItemLife, observed_end: ObservedEnd | None
    ) -> PieceEnd | None:
        """
        :param life: An item.
        :param observed_end: What the last look saw for certain of its end.
        :return: Its end by the surest sign: its merge, its plan, the last look, and
            last its pull request closed without merging; ``None`` while it is not over.
        """
        change = self._change_of(life=life)
        if change is not None:
            earliest = min(filter(None, (life.finished_at, change.landed_at)))
            return PieceEnd(end=WorkEnd.FINISHED, ended_at=earliest)
        if life.end is not None:
            return PieceEnd(end=life.end, ended_at=life.ended_at)
        if observed_end is not None:
            end = END_BY_REASON.get(observed_end.state)
            seen_at = datetime.combine(observed_end.seen_at, time(), tzinfo=UTC)
            return None if end is None else PieceEnd(end=end, ended_at=seen_at)
        pull_request = self._pull_request_of(life=life)
        if pull_request is not None and pull_request.is_pull_request_closed_unmerged:
            return PieceEnd(end=WorkEnd.LEFT, ended_at=pull_request.closed_at)
        return None

    def _piece(self, *, life: ItemLife) -> PlannedPiece:
        """
        :param life: An item as its plans tell it.
        :return: The item with what its branches, its pull request and the last look
            say.
        """
        moments = set(self._moments_worked_on(life=life))
        observed_end = self._observed_end_of(life=life)
        piece_end = self._end_of(life=life, observed_end=observed_end)
        started_at = min(filter(None, (life.started_at, *moments)), default=None)
        days = life.change_days | {moment.date() for moment in moments}
        return PlannedPiece(
            reference=life.reference,
            written_at=life.written_at,
            started_at=started_at,
            ended_at=None if piece_end is None else piece_end.ended_at,
            end=None if piece_end is None else piece_end.end,
            group=self.grouping.group_of_item(
                repository=life.repository,
                plan_id=life.reference.plan_id,
                focus=life.focus,
            ),
            planned_size=life.size_before_start,
            latest_size=life.latest_size,
            is_waited_for=life.is_waited_for,
            change=self._change_of(life=life),
            pull_request=self._pull_request_of(life=life),
            depends_on_another=life.depends_on_another,
            change_days=tuple(
                sorted(
                    {day for day in days if day >= started_at.date()}
                    | {started_at.date()}
                )
                if started_at is not None
                else ()
            ),
            is_set_aside=piece_end is None and observed_end is not None,
            is_from_before_record=life.is_from_before_record,
            is_start_known=started_at is not None and started_at > life.written_at,
        )
