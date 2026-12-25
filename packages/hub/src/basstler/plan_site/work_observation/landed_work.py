"""
Whether the work of a branch is in the repository it ends up in.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from functools import cached_property

from basstler.git.commit import GitCommit
from basstler.github.repository import Repository
from basstler.plan_site.work_observation.commit_history import (
    BranchOwnership,
    CommitHistory,
    ListedCommit,
)
from basstler.plan_site.work_observation.fetched_repository import FetchedRepository
from basstler.recommender.observations import ObservationCertainty, ObservedEnd
from basstler.recommender.private_inputs import SetAsideReason
from basstler.recommender.wording import CountedNoun

# %% where work ends up


@dataclass(frozen=True, kw_only=True)
class HasFetchedRepository:
    """
    Something said from the copy of one repository.
    """

    copy: FetchedRepository
    """
    The copy.
    """

    @property
    def repository(self) -> Repository:
        """
        The repository.
        """
        return self.copy.repository

    @property
    def history(self) -> CommitHistory:
        """
        Its commits.
        """
        return self.copy.commit_history


@dataclass(frozen=True, kw_only=True)
class Landing(HasFetchedRepository):
    """
    A repository whose default branch finished work ends up on.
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
class BranchWork(HasFetchedRepository):
    """
    The branches of one repository, held against where their work ends up.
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
        self,
        *,
        branch_name: str | None,
        base_name: str | None,
        title: str,
        first_written: date,
        day: date,
    ) -> Iterator[ObservedEnd]:
        """
        :param branch_name: The branch of a piece of work, ``None`` without one.
        :param base_name: The branch its pull request merges into, ``None`` for the
            default branch or where nothing says.
        :param title: Its title.
        :param first_written: The day the work was first planned.
        :param day: The day it is looked at.
        :return: The signs that it is where it ends up, the certain one first.
        """
        if branch_name is not None:
            yield from self._landed_changes(
                branch_name=branch_name, base_name=base_name, day=day
            )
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

    def _commits_added(
        self, *, branch_name: str, base_name: str | None
    ) -> tuple[ListedCommit, ...]:
        """
        :param branch_name: A branch.
        :param base_name: The branch it is merged into, ``None`` for the default one.
        :return: The commits made on it that its base does not hold, not even as copies.
        """
        commits = self.ownership.commits_of(branch_name=branch_name)
        if base_name is None:
            return commits
        held_by_base = self.history.changes_reached_from(branch_name=base_name)
        return tuple(commit for commit in commits if commit.change not in held_by_base)

    def _are_files_landed(
        self, *, landing: Landing, branch_name: str, base_name: str | None
    ) -> bool:
        """
        :param landing: Where the work ends up.
        :param branch_name: A branch.
        :param base_name: The branch it is merged into, ``None`` for the default one.
        :return: Whether every file it changes was once there as the branch has it.
        """
        versions = self.copy.versions_changed_by(
            branch_name=branch_name,
            base_name=(
                base_name if base_name in self.history.tip_by_branch_name else None
            ),
        )
        return bool(versions) and versions <= landing.copy.versions_landed

    def _landed_changes(
        self, *, branch_name: str, base_name: str | None, day: date
    ) -> Iterator[ObservedEnd]:
        """
        :param branch_name: A branch.
        :param base_name: The branch it is merged into, ``None`` for the default one.
        :param day: The day it is looked at.
        :return: For each landing holding all the branch adds, that it does: for certain
            when it holds every commit and reverted none.
        """
        commits = self._commits_added(branch_name=branch_name, base_name=base_name)
        if not commits or not self.ownership.is_only_branch_at_tip(
            branch_name=branch_name
        ):
            return
        for landing in self.landings:
            landed = landing.history.landed_hash_by_change
            held = [commit for commit in commits if commit.change in landed]
            if not held or (
                len(held) < len(commits)
                and not self._are_files_landed(
                    landing=landing, branch_name=branch_name, base_name=base_name
                )
            ):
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
                extent = (
                    f"holds {len(held)} of the {commit_count} its branch adds, and "
                    "every file as the branch has it"
                )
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

    def branch_work_of(self, *, copy: FetchedRepository) -> BranchWork:
        """
        :param copy: The copy of a repository.
        :return: Its branches, held against every landing it began with the same commit
            as, and against itself when there is none.
        """
        related = tuple(
            landing
            for landing in self.landings
            if landing.history.shares_start_with(other=copy.commit_history)
        )
        return BranchWork(copy=copy, landings=related or (Landing(copy=copy),))
