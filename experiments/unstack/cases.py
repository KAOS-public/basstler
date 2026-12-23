"""
The recorded pull requests of this experiment, each ready to be put on a commit.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from typing import Any

from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.github.rest_models import PullRequestEnd, RestPullRequestSummary
from basstler.text_file import TextFile
from basstler.unstack.own_change import OwnChange
from basstler.unstack.placement import NeededSetSearch, Placement
from basstler.unstack.stacked_change import OpenStacks, StackedChange
from basstler.unstack.used_names import FileUsesReader

# %% the questions


class Question(StrEnum):
    """
    Where a change is put.
    """

    MAIN = "main"
    """
    An open one on today's default branch.
    """

    START = "start"
    """
    An open one on the commit its stack starts from.
    """

    PAST = "past"
    """
    A merged one on the default branch before the one below it landed.
    """


class Half(StrEnum):
    """
    The halves of the cases: open ones by the number of the bottom one of their stack,
    past ones by their own.
    """

    EVEN = "even"
    """
    The half the rules are settled on.
    """

    ODD = "odd"
    """
    The half they are tested on.
    """


@dataclass(frozen=True, kw_only=True)
class Case:
    """
    One change and the commit it is put on.
    """

    change: StackedChange
    """
    The change, with those below it.
    """

    target: GitCommit
    """
    The commit.
    """

    @property
    def half(self) -> Half:
        """
        The half it belongs to.
        """
        bottom = (*self.change.below, self.change)[0]
        return Half.ODD if bottom.number % 2 else Half.EVEN


# %% the recorded data


@dataclass(frozen=True, kw_only=True)
class RecordedCases:
    """
    Reads the cases of each question from ``data/``.
    """

    clone: GitCommandRunner
    """
    A clone holding the default branch and the head of every pull request.
    """

    data: Path = Path(__file__).parent / "data"
    """
    Where the recording is.
    """

    @cached_property
    def reader(self) -> FileUsesReader:
        """
        Reads what files use, each version once for all cases.
        """
        return FileUsesReader(git=self.clone)

    @cached_property
    def open_stacks(self) -> OpenStacks:
        """
        The open pull requests, as they were recorded.
        """
        recorded = self._read(name="open_pull_requests.json")
        pull_requests = tuple(
            RestPullRequestSummary.from_json(data=entry)
            for entry in recorded["pull_requests"]
        )
        return OpenStacks(
            git=self.clone,
            pull_requests=pull_requests,
            default_branch=PullRequestEnd(
                repository=pull_requests[0].base.repository,
                name="main",
                commit=recorded["main"],
            ),
        )

    def of_question(self, *, question: Question) -> tuple[Case, ...]:
        """
        :param question: Where the changes are put.
        :return: Its cases, by number.
        """
        if question is Question.PAST:
            return tuple(self._past())
        stacks = self.open_stacks
        if question is Question.MAIN:
            return tuple(
                Case(change=change, target=stacks.default_branch_commit)
                for change in stacks.stacked
            )
        held = (
            stacks.held_change_of(
                pull_request=change.pull_request,
                head_commit=change.pull_request.head.commit,
            )
            for change in stacks.stacked
        )
        return tuple(Case(change=change, target=change.start) for change in held)

    def alone(self, *, case: Case) -> Placement:
        """
        :param case: A case.
        :return: Its change on its commit, without any of those below it.
        """
        return Placement(
            change=case.change, kept=(), target=case.target, reader=self.reader
        )

    def search(self, *, case: Case) -> NeededSetSearch:
        """
        :param case: A case.
        :return: The search for what it needs.
        """
        return NeededSetSearch(target=case.target, reader=self.reader)

    def _past(self) -> Iterator[Case]:
        """
        :return: The merged pull requests that once held another open one.
        """
        for stack in self._read(name="past_stacks.json"):
            merged = GitCommit(object_hash=stack["landed_as"])
            first_landing = stack["landed_since_parent"][0]["landed_as"]
            yield Case(
                change=StackedChange(
                    pull_request=RestPullRequestSummary.from_json(
                        data=stack["pull_request"]
                    ),
                    own_change=OwnChange(
                        git=self.clone,
                        base_commit=GitCommit(
                            object_hash=self.clone.commit_at(
                                reference=f"{merged.object_hash}^1"
                            )
                        ),
                        head_commit=merged,
                    ),
                    below=(),
                ),
                target=GitCommit(
                    object_hash=self.clone.commit_at(reference=f"{first_landing}^1")
                ),
            )

    def _read(self, *, name: str) -> Any:
        """
        :param name: A file of :attr:`data`.
        :return: What it holds.
        """
        return json.loads(TextFile(path=self.data / name).read())
