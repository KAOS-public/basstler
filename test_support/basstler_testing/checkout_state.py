"""
What a checkout holds, compared before and after a command.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from basstler.git.commit import GitCommit

from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler_testing.started_by_git import read_from_git

# %% the state


@dataclass(frozen=True, kw_only=True)
class CheckoutState:
    """
    What a command that works elsewhere leaves as it is in the user's checkout.
    """

    branch: str
    """
    The branch checked out, ``HEAD`` when there is none.
    """

    commit: GitCommit
    """
    The commit checked out.
    """

    index: str
    """
    Every file git has staged, with its content's hash.
    """

    changes: str
    """
    What differs from the commit.
    """

    configuration: str
    """
    The repository's own settings, its remotes among them.
    """

    @classmethod
    def read(cls, *, checkout: Path) -> CheckoutState:
        """
        :param checkout: The checkout's root.
        :return: Its state now.
        """
        return cls(
            branch=read_from_git(
                *(
                    GitSubcommand.REVISION_PARSE,
                    GitOption.FULL_REFERENCE_NAME,
                    SymbolicReference.HEAD,
                ),
                checkout=checkout,
            ),
            commit=GitCommit(
                object_hash=read_from_git(
                    GitSubcommand.REVISION_PARSE,
                    SymbolicReference.HEAD,
                    checkout=checkout,
                )
            ),
            index=read_from_git(
                GitSubcommand.LIST_FILES, GitOption.SHOW_STAGED, checkout=checkout
            ),
            changes=read_from_git(
                GitSubcommand.STATUS, GitOption.PORCELAIN, checkout=checkout
            ),
            configuration=read_from_git(
                GitSubcommand.CONFIGURATION,
                GitOption.LOCAL,
                GitOption.LIST,
                checkout=checkout,
            ),
        )
