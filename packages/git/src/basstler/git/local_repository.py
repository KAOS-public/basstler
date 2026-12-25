"""
The repository of a checkout itself, which its local branches belong to.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from basstler.git.branch import Branch
from basstler.git.command_options import GitOption
from basstler.git.commands import HasGitCommandRunner
from basstler.git.repository import GitRepository

# %% the default branch


class UsualDefaultBranchName(StrEnum):
    """
    The names a default branch usually has, the likeliest first.
    """

    MAIN = "main"
    """
    The name GitHub gives one.
    """

    MASTER = "master"
    """
    The name git gives one unless told otherwise.
    """


# %% the repository


@dataclass(frozen=True, kw_only=True)
class LocalRepository(HasGitCommandRunner, GitRepository):
    """
    The repository :attr:`git` runs in, as opposed to any remote of it.
    """

    @property
    def url(self) -> str:
        return self.git.working_directory.as_uri()

    @property
    def default_branch(self) -> Branch[LocalRepository]:
        """
        The branch origin had checked out when it was cloned, otherwise the first of
        :class:`UsualDefaultBranchName` there is, read without asking origin.
        """
        origin_head = self.git.attempt(
            "symbolic-ref", GitOption.QUIET, "refs/remotes/origin/HEAD"
        )
        if origin_head.succeeded:
            name = origin_head.output.removeprefix("refs/remotes/origin/")
            return Branch(repository=self, name=name)
        existing = (
            name
            for name in UsualDefaultBranchName
            for namespace in (Branch.namespace, "refs/remotes/origin")
            if self.git.commit_or_none(reference=f"{namespace}/{name}") is not None
        )
        return Branch(
            repository=self, name=next(existing, UsualDefaultBranchName.MAIN).value
        )
