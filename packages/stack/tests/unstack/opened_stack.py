"""
Stacked pull requests of a scratch repository, whose branches hold sample files.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field, replace
from enum import StrEnum

from basstler.git.commit import GitCommit
from basstler.github.rest_models import PullRequestEnd, RestPullRequestSummary
from basstler.github.states import RestPullRequestState
from basstler.unstack.answer import UnstackSearch
from basstler.unstack.placement import NeededSet, NeededSetSearch
from basstler.unstack.stacked_change import OpenStacks, StackedChange
from basstler.unstack.used_names import FileUsesReader

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.fork_checkout import UPSTREAM_BASE, ForkCheckout

from ..pull_request_stack.listed_pull_requests import STACK_REPOSITORY


class SampleBranch(StrEnum):
    """
    The branches whose files the samples hold.
    """

    MAIN = UPSTREAM_BASE
    """
    A library with a shelf and a lamp.
    """

    CATALOGUE = "catalogue"
    """
    Adds a catalogue and a test fixture of one.
    """

    DIMMED_LAMP = "dimmed-lamp"
    """
    Changes the lamp alone.
    """

    BRIGHTENED_LAMP = "brightened-lamp"
    """
    Changes the lamp where the dimmed lamp changed it, using nothing of it.
    """

    BRIGHTENED_LAMP_AND_WINDOW = "brightened-lamp-and-window"
    """
    The same change of the lamp, small beside the window it adds.
    """

    LAMP_ON_THE_SHELF = "lamp-on-the-shelf"
    """
    Has the lamp use the shelf.
    """

    RENAMING_THE_SHELF = "renaming-the-shelf"
    """
    Renames the shelf, brightens the lamp without it and adds a window.
    """

    READING_THE_CATALOGUE = "reading-the-catalogue"
    """
    Adds a desk using the catalogue, in a file of its own.
    """

    TAKING_THE_FIXTURE = "taking-the-fixture"
    """
    Adds a test taking the fixture.
    """

    CHANGING_THE_CATALOGUE = "changing-the-catalogue"
    """
    Changes the catalogue's file.
    """

    NEEDING_NOTHING = "needing-nothing"
    """
    Adds a door using the shelf.
    """


@dataclass(kw_only=True)
class OpenedStack:
    """
    A scratch repository in which each branch is opened on the one before it.
    """

    checkout: ForkCheckout
    """
    The clone holding the branches.
    """

    pull_requests: list[RestPullRequestSummary] = field(default_factory=list)
    """
    The pull requests opened so far.
    """

    def write(self, *, branch: SampleBranch) -> GitCommit:
        """
        Commit a sample's files on the checked out branch.

        :param branch: The branch whose files they are.
        :return: The new commit.
        """
        shutil.copytree(
            DatasetLocation.STACKED_CHANGES / branch,
            self.checkout.project_root,
            dirs_exist_ok=True,
        )
        self.checkout.run_git("add", "--all")
        self.checkout.run_git("commit", "--quiet", "--message", f"write {branch}")
        return GitCommit(object_hash=self.checkout.run_git("rev-parse", "HEAD"))

    def open(
        self, *branches: SampleBranch, base: SampleBranch = SampleBranch.MAIN
    ) -> StackedChange:
        """
        :param branches: The branches of one stack, the bottom one first.
        :param base: The branch the bottom one is opened on.
        :return: The pull request of the last one.
        """
        for branch in branches:
            self.checkout.run_git("checkout", "--quiet", "-b", branch, base)
            self.write(branch=branch)
            self.pull_requests.append(
                RestPullRequestSummary(
                    number=len(self.pull_requests) + 1,
                    web_url="",
                    head=self.end_at(branch=branch),
                    base=self.end_at(branch=base),
                    title=f"Work on {branch}",
                    state=RestPullRequestState.OPEN,
                    merged_at=None,
                )
            )
            base = branch
        return self.stacks.change_of(pull_request=self.pull_requests[-1])

    def merge_default_branch(self, *, gaining: SampleBranch) -> StackedChange:
        """
        Commit files on the default branch, and merge it into the last branch opened.

        :param gaining: The branch whose files the default one gains.
        :return: The pull request of the last branch.
        """
        last = self.pull_requests.pop()
        self.checkout.run_git("checkout", "--quiet", SampleBranch.MAIN)
        self.write(branch=gaining)
        self.checkout.run_git("checkout", "--quiet", last.head.name)
        self.checkout.run_git("merge", "--quiet", "--no-edit", SampleBranch.MAIN)
        merged = self.end_at(branch=SampleBranch(last.head.name))
        self.pull_requests.append(replace(last, head=merged))
        return self.stacks.change_of(pull_request=self.pull_requests[-1])

    def end_at(self, *, branch: SampleBranch) -> PullRequestEnd:
        """
        :param branch: A branch.
        :return: It at the commit it is at.
        """
        return PullRequestEnd(
            repository=STACK_REPOSITORY,
            name=branch,
            commit=self.checkout.run_git("rev-parse", branch),
        )

    @property
    def stacks(self) -> OpenStacks:
        """
        The pull requests opened so far.
        """
        return OpenStacks(
            git=self.checkout.git,
            pull_requests=tuple(self.pull_requests),
            default_branch=self.end_at(branch=SampleBranch.MAIN),
        )

    @property
    def search(self) -> UnstackSearch:
        """
        Answers for the pull requests opened so far.
        """
        return UnstackSearch(
            stacks=self.stacks, reader=FileUsesReader(git=self.checkout.git)
        )

    def needed_by(self, *, change: StackedChange) -> NeededSet:
        """
        :param change: One of the pull requests.
        :return: Which of those below it needs on the default branch.
        """
        return NeededSetSearch(
            target=self.stacks.default_branch_commit,
            reader=FileUsesReader(git=self.checkout.git),
        ).search(change=change)
