"""
The two branches a pull request joins: the one it merges into and the one it proposes.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.git.base_and_head import BaseAndHead
from basstler.git.branch import Branch
from basstler.github.repository import Repository

# %% the ends


@dataclass(frozen=True, kw_only=True)
class PullRequestEnds:
    """
    The branch a pull request merges into and the branch it proposes.
    """

    branches: BaseAndHead[Branch[Repository]]
    """
    The branch it merges into, on the repository the pull request is opened on, and the
    branch it proposes, on that repository or on a fork of it.
    """

    @property
    def compare_url(self) -> str:
        """
        The page comparing the head of :attr:`branches` with their base, from which the
        pull request is opened.
        """
        return self.branches.base.repository.compare_url(branches=self.branches)


# %% what a pull request is opened with


@dataclass(frozen=True, kw_only=True)
class PullRequestText:
    """
    What a pull request says about itself: its title and its description.
    """

    title: str
    """
    The pull request's title.
    """

    body: str = ""
    """
    The pull request's description, in Markdown.
    """


@dataclass(frozen=True, kw_only=True)
class PullRequestOpening(PullRequestText, PullRequestEnds):
    """
    What a pull request is opened with: the branches it joins, its title and its
    description.
    """
