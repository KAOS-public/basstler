"""
The errors the stack commands end with, each carrying the status it exits with.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from krrood.exceptions import DataclassException

from basstler.git.base_and_head import BaseAndHead
from basstler.class_property import classproperty
from basstler.exit_codes import CommandFailure, StackExitCode
from basstler.github.repository import Repository
from basstler.github.stack_configuration import StackSetting

if TYPE_CHECKING:
    from basstler.stack.settings import Remote

# %% base


@dataclass(kw_only=True)
class StackError(CommandFailure, DataclassException, ABC):
    """
    Base for every refusal the stack commands report, each carrying its own exit status.
    """


# %% remotes


@dataclass(kw_only=True)
class ForkRemoteNotFoundError(StackError, LookupError):
    """
    Raised when no remote points at a repository other than the upstream.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.REMOTES_UNRESOLVED

    upstream_repository: Repository
    """
    The upstream every candidate turned out to be.
    """

    def error_message(self) -> str:
        return f"no remote points at a fork: every remote is {self.upstream_repository}"

    def suggest_correction(self) -> str:
        return (
            f"Add a remote for your fork, or set {StackSetting.FORK_REPOSITORY} in "
            f"stack.toml."
        )


@dataclass(kw_only=True)
class OwnRemoteNotFoundError(StackError, LookupError):
    """
    Raised when a project naming no upstream has no remote of the name its base is
    followed on.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.REMOTES_UNRESOLVED

    remote_name: str
    """
    The remote the settings name as the clone's own.
    """

    def error_message(self) -> str:
        return (
            f"no upstream is named and the clone has no remote '{self.remote_name}' "
            f"to follow instead"
        )

    def suggest_correction(self) -> str:
        return (
            f"Add the remote '{self.remote_name}', set {StackSetting.FORK_REMOTE} in "
            f"stack.toml to the clone's own remote, or name the upstream with "
            f"{StackSetting.UPSTREAM_REPOSITORY}."
        )


@dataclass(kw_only=True)
class AmbiguousForkRemoteError(StackError, LookupError):
    """
    Raised when several remotes could each be the fork.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.REMOTES_UNRESOLVED

    candidates: tuple[Remote, ...]
    """
    The remotes that are not the upstream, in the order git reported them.
    """

    def error_message(self) -> str:
        listed = ", ".join(
            f"{remote.name} -> {remote.repository}" for remote in self.candidates
        )
        return f"several remotes could be the fork ({listed})"

    def suggest_correction(self) -> str:
        return f"Set {StackSetting.FORK_REPOSITORY} in stack.toml to say which."


# %% the history


@dataclass(kw_only=True)
class SharedHistoryIncomplete(StackError, RuntimeError):
    """
    Raised when neither the clone nor the remote is known to hold the last commit two
    branches share, without which a merge of them would start from the wrong one.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.HISTORY_INCOMPLETE

    branch_names: BaseAndHead[str]
    """
    The branch merged into and the branch merged.
    """

    def error_message(self) -> str:
        return (
            f"whether '{self.branch_names.head}' merges into "
            f"'{self.branch_names.base}' is not known: the last commit they share may be missing here and on the remote"
        )

    def suggest_correction(self) -> str:
        return "Fetch both branches from a repository that holds their whole history."


@dataclass(kw_only=True)
class HistoryCutOff(StackError, RuntimeError):
    """
    Raised when a shallow clone lacks the history that would tell what a reference
    contains.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.HISTORY_INCOMPLETE

    references: tuple[str, ...]
    """
    The references whose history is cut off.
    """

    def error_message(self) -> str:
        return (
            "this clone holds only the latest part of the history of "
            f"{', '.join(self.references)}, so whether it contains another branch is not known"
        )

    def suggest_correction(self) -> str:
        return (
            "Get the rest with 'git fetch --unshallow <remote> <branch>' from a "
            "repository that holds the whole history."
        )


# %% the board


@dataclass(kw_only=True)
class BoardUnavailable(StackError, RuntimeError):
    """
    Raised when ``board.json`` is missing.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.BOARD_UNAVAILABLE

    board: Path
    """
    Where the board export was looked for.
    """

    def error_message(self) -> str:
        return f"{self.board.name} not found"

    def suggest_correction(self) -> str:
        return 'Export it with `"${BASSTLER_PYTHON}" -m basstler.maintenance board --write`.'


# %% label writes


@dataclass(kw_only=True)
class ContradictoryLabelWriteError(StackError, ValueError):
    """
    Raised when one write is asked both to carry a label and to drop it.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.USAGE

    labels: tuple[str, ...]
    """
    The labels asked for in both directions.
    """

    def error_message(self) -> str:
        return (
            f"cannot both add and remove {', '.join(self.labels)}: "
            f"either outcome would be a guess at what was meant"
        )

    def suggest_correction(self) -> str:
        return "Ask for each label to be either added or removed, not both."


# %% promotion links


@dataclass(kw_only=True)
class PromotionLinkTooLongError(StackError, ValueError):
    """
    Raised when a link cannot fit even with its whole description dropped.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.USAGE

    branch: str
    """
    The branch whose link was being built.
    """
    length_without_a_description: int
    """
    How long the URL already is before any description is added.
    """
    url_character_limit: int
    """
    The longest URL the link may be.
    """

    def error_message(self) -> str:
        return (
            f"the compare link for {self.branch} is {self.length_without_a_description} "
            f"characters before its description, over the "
            f"{self.url_character_limit}-character limit"
        )

    def suggest_correction(self) -> str:
        return "Shorten the title."


# %% scoping


@dataclass(kw_only=True)
class BaseBranchScopeError(StackError, ValueError):
    """
    Raised when a stack is scoped to the upstream base, which every branch is stacked
    on.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.USAGE

    upstream_base: str
    """
    The upstream base the scope named.
    """

    def error_message(self) -> str:
        return f"'{self.upstream_base}' is the upstream base: every branch is stacked on it"

    def suggest_correction(self) -> str:
        return (
            "Name a branch of the stack, or leave --stacked-on out to pass over every "
            "branch."
        )
