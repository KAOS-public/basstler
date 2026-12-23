"""
What git and the checks say about one open pull request.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property

from basstler.git.command_options import GitOption
from basstler.git.commands import GitOutputMarker
from basstler.github.pull_request_models import CheckStatus
from basstler.open_pull_requests.change import (
    CommitText,
    ConflictKind,
    FileConflict,
    MergedChange,
    OwnChange,
)
from basstler.open_pull_requests.model import OpenPile, OpenPullRequest

# %% files nobody writes by hand


class GitAttribute(StrEnum):
    """
    The attributes a repository's ``.gitattributes`` gives its files.
    """

    GENERATED = "linguist-generated"
    """
    A script writes the file, so a conflict in it is resolved by running that again.
    """


class AttributeValue(StrEnum):
    """
    The values git reports for an attribute a file has.
    """

    SET = "set"
    """
    The attribute is given without a value.
    """

    TRUE = "true"
    """
    The attribute is given as ``true``.
    """


# %% how alike two pull requests are


@dataclass(frozen=True, kw_only=True)
class Likeness:
    """
    How much of what one pull request adds another one adds as well.
    """

    other: OpenPullRequest
    """
    The other pull request.
    """

    share: float
    """
    The share of the lines the default branch lacks that the other one holds.
    """


# %% the examination


@dataclass(frozen=True, kw_only=True)
class ExaminedPullRequest:
    """
    One open pull request, with what is read about it when first asked for.
    """

    pull_request: OpenPullRequest
    """
    The pull request.
    """

    pile: OpenPile
    """
    The open pull requests it is one of.
    """

    @cached_property
    def change(self) -> OwnChange:
        """
        What it changes beside what it builds on.
        """
        return self.pile.own_change_of(pull_request=self.pull_request)

    @cached_property
    def landing(self) -> MergedChange:
        """
        What merging it into the default branch gives.
        """
        return self.change.merge_into(commit=self.pile.default_branch.commit)

    @cached_property
    def check_status(self) -> CheckStatus | None:
        """
        The checks reported on its head, ``None`` when there are none.
        """
        return self.pile.checks.check_status(commit=self.pull_request.head.commit)

    @property
    def has_landed(self) -> bool:
        """
        Whether the default branch holds its commits, or everything they change.
        """
        if not self.pile.unlanded_commits[self.pull_request.number]:
            return True
        return bool(self.change.changed_files) and self.change.is_already_in(
            commit=self.pile.default_branch.commit
        )

    # %% the conflicts

    @cached_property
    def generated_paths(self) -> frozenset[str]:
        """
        The files it conflicts in that a script writes.
        """
        paths = [conflict.path.as_posix() for conflict in self.landing.conflicts]
        if not paths:
            return frozenset()
        fields = self.pile.git.run(
            "check-attr",
            GitOption.SOURCE.join_value(value=self.pile.default_branch.commit),
            GitOption.NUL_TERMINATED,
            GitAttribute.GENERATED,
            GitOption.END_OF_OPTIONS,
            *paths,
        ).split(GitOutputMarker.PATH_TERMINATOR)
        return frozenset(
            path
            for path, value in zip(fields[::3], fields[2::3], strict=False)
            if value in set(AttributeValue)
        )

    @cached_property
    def conflicts_to_think_about(self) -> tuple[FileConflict, ...]:
        """
        The conflicts neither a script nor keeping what both sides add resolves.
        """
        return tuple(
            conflict
            for conflict in self.landing.conflicts
            if conflict.kind is ConflictKind.BOTH_CHANGE
            and conflict.path.as_posix() not in self.generated_paths
        )

    @property
    def conflicting_line_count(self) -> int:
        """
        How many of its lines are part of :attr:`conflicts_to_think_about`.
        """
        return min(
            self.change.line_count,
            sum(conflict.line_count for conflict in self.conflicts_to_think_about),
        )

    @property
    def conflicting_share(self) -> float:
        """
        The share of its lines that are part of :attr:`conflicts_to_think_about`.
        """
        return self.conflicting_line_count / max(1, self.change.line_count)

    # %% the same work elsewhere

    @cached_property
    def unrelated(self) -> tuple[OpenPullRequest, ...]:
        """
        The open pull requests that neither wait for it nor are waited for by it.
        """
        ancestors = self.pile.ancestors_of(pull_request=self.pull_request)
        return tuple(
            other
            for other in self.pile.pull_requests
            if other is not self.pull_request
            and other not in ancestors
            and self.pull_request not in self.pile.ancestors_of(pull_request=other)
        )

    @cached_property
    def holder(self) -> OpenPullRequest | None:
        """
        An open pull request that is to land, merges cleanly and holds everything this
        one changes, though neither waits for the other; the earlier of two alike.
        """
        if not self.change.changed_files:
            return None
        paths = set(self.change.changed_lines_by_path)
        for other in self.unrelated:
            examined = ExaminedPullRequest(pull_request=other, pile=self.pile)
            whole = self.pile.whole_change_of(pull_request=other)
            if (
                other.refusal_to_merge is None
                and paths <= set(whole.changed_lines_by_path)
                and self.change.is_already_in(commit=other.head.commit)
                and not (
                    other.number > self.pull_request.number
                    and examined.change.is_already_in(
                        commit=self.pull_request.head.commit
                    )
                )
                and not whole.merge_into(
                    commit=self.pile.default_branch.commit
                ).conflicts
            ):
                return other
        return None

    @cached_property
    def lines_only_here(self) -> frozenset[str]:
        """
        The lines it adds that no file of the default branch holds.
        """
        return self.change.new_lines - self.pile.default_branch_lines

    @cached_property
    def most_alike(self) -> Likeness | None:
        """
        The unrelated open pull request holding most of :attr:`lines_only_here`, if any
        holds one.
        """
        if not self.lines_only_here:
            return None
        paths = frozenset(self.change.changed_lines_by_path)
        likenesses = [
            Likeness(
                other=other,
                share=len(
                    self.lines_only_here
                    & CommitText(git=self.pile.git, commit=other.head.commit).lines(
                        paths=paths
                    )
                )
                / len(self.lines_only_here),
            )
            for other in self.unrelated
        ]
        best = max(likenesses, key=lambda one: one.share, default=None)
        return best if best is not None and best.share > 0 else None
