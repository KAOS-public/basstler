"""
Whether the work of a branch is in the repository it ends up in.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from functools import cached_property

from basstler.git.commit import GitCommit
from basstler.github.repository import HasRepository, Repository
from basstler.plan_site.work_observation.commit_history import (
    BranchOwnership,
    CommitHistory,
    ListedCommit,
)
from basstler.recommender.observations import ObservationCertainty, ObservedEnd
from basstler.recommender.private_inputs import SetAsideReason
from basstler.recommender.wording import CountedNoun

# %% where work ends up


@dataclass(frozen=True, kw_only=True)
class Landing(HasRepository):
    """
    A repository whose default branch finished work ends up on.
    """

    history: CommitHistory
    """
    Its commits.
    """

    @cached_property
    def commits_by_title(self) -> dict[str, ListedCommit]:
        """
        The latest commit of the default branch that landed each title and was not
        reverted, by the title in lower case.
        """
        earliest_first = reversed(self.history.default_line.values())
        return {
            commit.landed_title.casefold(): commit
            for commit in earliest_first
            if commit.object_hash not in self.history.reverted_hashes
        }


# %% the work of one repository


@dataclass(frozen=True, kw_only=True)
class BranchWork(HasRepository):
    """
    The branches of one repository, held against where their work ends up.
    """

    history: CommitHistory
    """
    The repository's commits.
    """

    landings: tuple[Landing, ...]
    """
    Where its work ends up, the repository itself unless it is a fork.
    """

    @cached_property
    def ownership(self) -> BranchOwnership:
        """
        Which commits are the work of which branch.
        """
        return BranchOwnership(
            history=self.history,
            landing_line=frozenset(self.history.default_line).union(
                *(landing.history.default_line for landing in self.landings)
            ),
        )

    @property
    def lands_in_itself(self) -> bool:
        """
        Whether a pull request merged in the repository is all its work needs.
        """
        return any(landing.repository == self.repository for landing in self.landings)

    def days_worked_on(self, *, branch_name: str) -> tuple[date, ...]:
        """
        :param branch_name: A branch.
        :return: The day of each commit of it a person wrote, the earliest first.
        """
        return tuple(
            sorted(
                commit.change.authored_at.date()
                for commit in self.ownership.commits_of(branch_name=branch_name)
                if not commit.is_by_bot
            )
        )

    def ends_seen(
        self, *, branch_name: str | None, title: str, first_written: date, day: date
    ) -> Iterator[ObservedEnd]:
        """
        :param branch_name: The branch of a piece of work, ``None`` without one.
        :param title: Its title.
        :param first_written: The day the work was first planned.
        :param day: The day it is looked at.
        :return: The signs that it is where it ends up, the certain one first.
        """
        if branch_name is not None:
            yield from self._landed_changes(branch_name=branch_name, day=day)
        for landing in self.landings:
            commit = landing.commits_by_title.get(title.casefold())
            if commit is not None and commit.committed_at.date() >= first_written:
                yield ObservedEnd(
                    state=SetAsideReason.DONE_ELSEWHERE,
                    certainty=ObservationCertainty.LIKELY,
                    proof_text=(
                        f"{landing.repository} merged a change of the same title on "
                        f"{commit.committed_at.date()}."
                    ),
                    proof_url=landing.repository.commit_url(commit=commit),
                    seen_at=day,
                    is_landing=True,
                )

    def _landed_changes(self, *, branch_name: str, day: date) -> Iterator[ObservedEnd]:
        """
        :param branch_name: A branch.
        :param day: The day it is looked at.
        :return: For each landing holding commits made on the branch, that it does: for
            certain when it holds them all and reverted none; nothing for a branch
            without commits of its own.
        """
        commits = self.ownership.commits_of(branch_name=branch_name)
        if not commits or not self.ownership.is_only_branch_at_tip(
            branch_name=branch_name
        ):
            return
        for landing in self.landings:
            landed = landing.history.landed_hash_by_change
            held = [commit for commit in commits if commit.change in landed]
            if not held:
                continue
            reverted_count = sum(
                landed[commit.change] in landing.history.reverted_hashes
                for commit in held
            )
            latest = held[0]
            commit_count = CountedNoun(count=len(commits), singular="commit").text
            if reverted_count:
                extent = f"merged its branch, {commit_count}, and reverted some of it"
            elif len(held) < len(commits):
                extent = f"holds {len(held)} of its branch's {commit_count}"
            else:
                extent = f"holds all of its branch, {commit_count}"
            is_whole = len(held) == len(commits) and not reverted_count
            yield ObservedEnd(
                state=SetAsideReason.DONE_ELSEWHERE,
                certainty=(
                    ObservationCertainty.CERTAIN
                    if is_whole
                    else ObservationCertainty.LIKELY
                ),
                proof_text=(
                    f"{landing.repository} {extent}, "
                    f"the last one of {latest.change.authored_at.date()}: "
                    f"{latest.change.subject}"
                ),
                proof_url=landing.repository.commit_url(
                    commit=GitCommit(object_hash=landed[latest.change])
                ),
                seen_at=day,
                is_landing=is_whole,
            )


# %% where each repository's work ends up


@dataclass(frozen=True, kw_only=True)
class LandingMap:
    """
    Where the work of each repository ends up.
    """

    landings: tuple[Landing, ...]
    """
    The repositories named as the end of other repositories' work.
    """

    def branch_work_of(
        self, *, repository: Repository, history: CommitHistory
    ) -> BranchWork:
        """
        :param repository: A repository.
        :param history: Its commits.
        :return: Its branches, held against every landing it began with the same commit
            as, and against itself when there is none.
        """
        related = tuple(
            landing
            for landing in self.landings
            if landing.history.shares_start_with(other=history)
        )
        return BranchWork(
            repository=repository,
            history=history,
            landings=related or (Landing(repository=repository, history=history),),
        )
