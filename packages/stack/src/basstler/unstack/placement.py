"""
A stacked pull request put on the default branch with some of those below it, and the
smallest set of those it needs.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.commit import GitCommit
from basstler.unstack.own_change import AppliedChange
from basstler.unstack.python_uses import Use
from basstler.unstack.stacked_change import StackedChange
from basstler.unstack.used_names import CommitUses, FileUsesReader

# %% what is in the way


@dataclass(frozen=True, kw_only=True)
class ConflictingChange:
    """
    A change git cannot put where it was tried, and the files it conflicts in.
    """

    change: StackedChange
    """
    The change, the pull request asked about or one below it.
    """

    paths: tuple[PurePosixPath, ...]
    """
    The files it conflicts in, by path.
    """


@dataclass(frozen=True, kw_only=True)
class MissingUse:
    """
    Something used that only a pull request below brings.
    """

    use: Use
    """
    What is used.
    """

    paths: tuple[PurePosixPath, ...]
    """
    The files using it.
    """


# %% one try


@dataclass(frozen=True, kw_only=True)
class Placement:
    """
    A pull request's own change on the default branch, behind the own changes of some of
    those below it.
    """

    change: StackedChange
    """
    The pull request asked about.
    """

    kept: tuple[StackedChange, ...]
    """
    Those of the pull requests below that are kept, the bottom one first.
    """

    target: GitCommit
    """
    The commit of the default branch they are put on.
    """

    reader: FileUsesReader
    """
    Reads what files use.
    """

    @cached_property
    def applied(self) -> tuple[AppliedChange, ...]:
        """
        Each change put on the one before it, up to the first that conflicts.
        """
        applied: list[AppliedChange] = []
        commit = self.target
        for change in (*self.kept, self.change):
            applied.append(
                change.own_change.apply_to(
                    target=commit, message=change.pull_request.title
                )
            )
            if applied[-1].conflicting_paths:
                break
            commit = applied[-1].commit
        return tuple(applied)

    @property
    def commit(self) -> GitCommit:
        """
        The commit holding the result, with conflict markers when there is a conflict.
        """
        return self.applied[-1].commit

    @cached_property
    def conflict(self) -> ConflictingChange | None:
        """
        The first change that conflicts, ``None`` when all apply cleanly.
        """
        last = self.applied[-1]
        if not last.conflicting_paths:
            return None
        return ConflictingChange(
            change=(*self.kept, self.change)[len(self.applied) - 1],
            paths=last.conflicting_paths,
        )

    @cached_property
    def missing(self) -> tuple[MissingUse, ...]:
        """
        What the result uses, declares nowhere, and is declared on the default branch or
        in the pull request's own branch; what the default branch lacks already is left
        out.
        """
        result = self.uses_of(commit=self.commit)
        default_branch = self.uses_of(commit=self.target)
        branch = self.uses_of(commit=self.change.own_change.head_commit)
        lacking = result.undeclared_among(known=branch) | result.undeclared_among(
            known=default_branch
        )
        lacked_already = default_branch.undeclared_among(known=branch)
        return tuple(
            MissingUse(use=use, paths=lacking[use])
            for use in sorted(lacking.keys() - lacked_already.keys(), key=str)
        )

    @cached_property
    def stands(self) -> bool:
        """
        Whether everything applies cleanly and nothing is missing.
        """
        return self.conflict is None and not self.missing

    def uses_of(self, *, commit: GitCommit) -> CommitUses:
        """
        :param commit: A commit.
        :return: What its files declare and use.
        """
        return self.reader.uses_of(commit=commit)

    def keeping(self, *, kept: tuple[StackedChange, ...]) -> Placement:
        """
        :param kept: Other pull requests below to keep.
        :return: The same try with those.
        """
        return replace(self, kept=kept)


# %% the smallest set


@dataclass(frozen=True, kw_only=True)
class NeededSet:
    """
    The pull requests below that a pull request needs, none of which can be left out.
    """

    placement: Placement
    """
    The pull request with them.
    """

    alone: Placement
    """
    The pull request without any, which says why it needs them.
    """

    @property
    def stands_alone(self) -> bool:
        """
        Whether it needs none.
        """
        return self.alone.stands

    @property
    def collides(self) -> bool:
        """
        Whether something conflicts or is missing even with those kept, so that the
        default branch itself moved away from it.
        """
        return not self.placement.stands


@dataclass(frozen=True, kw_only=True)
class NeededSetSearch:
    """
    Finds which pull requests below a stacked one it needs on the default branch.
    """

    target: GitCommit
    """
    The commit of the default branch.
    """

    reader: FileUsesReader
    """
    Reads what files use.
    """

    def search(self, *, change: StackedChange) -> NeededSet:
        """
        :param change: A stacked pull request.
        :return: What it needs: those that bring what is missing or touch a file in
            conflict are added until it stands or none is left, then each that changes
            nothing is dropped again.
        """
        alone = Placement(change=change, kept=(), target=self.target, reader=self.reader)
        placement = alone
        while not placement.stands and (added := self.helpers_of(placement=placement)):
            kept = {one.number for one in (*placement.kept, *added)}
            placement = placement.keeping(
                kept=tuple(one for one in change.below if one.number in kept)
            )
        if placement.stands:
            for candidate in reversed(placement.kept):
                smaller = placement.keeping(
                    kept=tuple(one for one in placement.kept if one is not candidate)
                )
                placement = smaller if smaller.stands else placement
        return NeededSet(placement=placement, alone=alone)

    def helpers_of(self, *, placement: Placement) -> tuple[StackedChange, ...]:
        """
        :param placement: A try that does not stand.
        :return: Those below, not kept yet, that touch a file in conflict or, without a
            conflict, bring something missing.
        """
        conflict = placement.conflict
        conflicting = conflict.change if conflict else placement.change
        candidates = [
            one for one in conflicting.below if one not in placement.kept
        ]
        if conflict:
            return tuple(
                one
                for one in candidates
                if not one.own_change.paths.isdisjoint(conflict.paths)
            )
        return tuple(
            one
            for one in candidates
            if any(self.brings(change=one, use=lack.use) for lack in placement.missing)
        )

    def brings(self, *, change: StackedChange, use: Use) -> bool:
        """
        :param change: A pull request.
        :param use: Something used.
        :return: Whether its own change declares it.
        """
        own_change = change.own_change
        return self.reader.uses_of(commit=own_change.head_commit).declares(
            use=use
        ) and not self.reader.uses_of(commit=own_change.base_commit).declares(use=use)
