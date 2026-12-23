"""
What GitHub said about this repository's pull requests on 23 December 2026, 09:08 UTC,
read back from ``data/``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import IntEnum
from functools import cached_property
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field

from basstler.git.commands import GitCommandRunner
from basstler.github.pull_request_models import CheckStatus
from basstler.github.repository_access import CommitCheckReader
from basstler.github.rest_models import PullRequestEnd, RestCheckRun
from basstler.json_model import ValidatedJSONModel
from basstler.open_pull_requests.model import OpenPile, OpenPullRequest
from basstler.text_file import TextFile

# %% the halves


class Half(IntEnum):
    """
    The two halves of the pull requests, by what is left of their number divided by two.
    """

    EVEN = 0
    """
    The half the rules were settled on.
    """

    ODD = 1
    """
    The half they are tested on.
    """


# %% the recorded files


@dataclass(frozen=True, kw_only=True)
class RecordedFile:
    """
    One file of ``data/``, holding a JSON object on every line.
    """

    file_name: str
    """
    Its name in ``data/``.
    """

    @property
    def path(self) -> Path:
        """
        Where it is.
        """
        return Path(__file__).parent / "data" / self.file_name

    @property
    def entries(self) -> list[dict[str, Any]]:
        """
        Its objects.
        """
        text = TextFile(path=self.path).read()
        return [json.loads(line) for line in text.splitlines()]


# %% checks


class RecordedCheckRun(RestCheckRun):
    """
    A check run with the times it ran at.
    """

    started_at: datetime
    """
    When it started.
    """

    completed_at: datetime | None = None
    """
    When it ended, ``None`` while it runs.
    """


class RecordedCommitChecks(ValidatedJSONModel):
    """
    Every check run of one commit.
    """

    commit: str
    """
    The commit.
    """

    check_runs: list[RecordedCheckRun]
    """
    Its check runs.
    """


@dataclass(frozen=True, kw_only=True)
class RecordedChecks(CommitCheckReader):
    """
    The recorded checks, as they stood at one moment.
    """

    moment: datetime
    """
    The moment; a check that ended later counts as not finished.
    """

    file: RecordedFile = field(default=RecordedFile(file_name="checks.jsonl"))
    """
    Where the checks are recorded.
    """

    @cached_property
    def by_commit(self) -> dict[str, RecordedCommitChecks]:
        """
        The recorded checks of each commit.
        """
        recorded = map(self._parsed, self.file.entries)
        return {checks.commit: checks for checks in recorded}

    @staticmethod
    def _parsed(entry: dict[str, Any]) -> RecordedCommitChecks:
        """
        :param entry: A line of the file.
        :return: It, parsed.
        """
        return RecordedCommitChecks.from_json(data=entry)

    def check_status(self, *, commit: str) -> CheckStatus | None:
        runs = [
            run
            for run in self.by_commit[commit].check_runs
            if run.started_at <= self.moment
        ]
        return CheckStatus.over(
            results=[
                run
                if run.completed_at is not None and run.completed_at <= self.moment
                else self._unfinished(run=run)
                for run in runs
            ]
        )

    @staticmethod
    def _unfinished(*, run: RecordedCheckRun) -> RestCheckRun:
        """
        :param run: A check run.
        :return: It as GitHub described it before it ended.
        """
        return RestCheckRun.from_json(
            data={"name": run.name, "conclusion": None, "details_url": run.target_url}
        )


# %% branches


class RecordedBranchMove(ValidatedJSONModel):
    """
    A branch pointing at a new commit, as the repository's activity lists it.
    """

    branch_name: str
    """
    The branch.
    """

    moved_at: datetime
    """
    When it moved.
    """

    commit: str
    """
    The commit it was at from then on.
    """


# %% pull requests


class RecordedPullRequest(OpenPullRequest):
    """
    A pull request, open or ended, as it was recorded.
    """

    is_draft: Annotated[bool, Field(alias="draft")]
    """
    Whether it was marked as not ready.
    """

    closed_at: datetime | None
    """
    When it was merged or closed, ``None`` while it is open.
    """

    label_names: list[str]
    """
    The names of its labels.
    """

    def was_open_at(self, *, moment: datetime) -> bool:
        """
        :param moment: A moment before the recording.
        :return: Whether it was open then.
        """
        return self.created_at <= moment and (
            self.closed_at is None or self.closed_at > moment
        )


@dataclass(frozen=True, kw_only=True)
class Recording:
    """
    Everything recorded, with a clone holding the commits.
    """

    clone: GitCommandRunner
    """
    A clone holding the head of every pull request.
    """

    taken_at: datetime = datetime.fromisoformat("2026-12-23T09:08:09+00:00")
    """
    When GitHub was read.
    """

    default_branch_commit: str = "30a3c5dada5dbb01c1ec653d36956c5e8a8eb5a0"
    """
    The commit the default branch was at then.
    """

    @cached_property
    def pull_requests(self) -> tuple[RecordedPullRequest, ...]:
        """
        Every pull request the repository ever had.
        """
        file = RecordedFile(file_name="pull_requests.jsonl")
        return tuple(
            RecordedPullRequest.from_json(data=entry) for entry in file.entries
        )

    @cached_property
    def moves_by_branch_name(self) -> dict[str, list[RecordedBranchMove]]:
        """
        The moves of each branch, the first one first.
        """
        moves: dict[str, list[RecordedBranchMove]] = {}
        for entry in RecordedFile(file_name="branch_moves.jsonl").entries:
            move = RecordedBranchMove.from_json(data=entry)
            moves.setdefault(move.branch_name, []).append(move)
        return moves

    def commit_at(self, *, branch_name: str, moment: datetime) -> str | None:
        """
        :param branch_name: A branch.
        :param moment: A moment before the recording.
        :return: The commit it was at then, ``None`` before its first recorded move.
        """
        return next(
            (
                move.commit
                for move in reversed(self.moves_by_branch_name.get(branch_name, []))
                if move.moved_at <= moment
            ),
            None,
        )

    def pile_at(self, *, moment: datetime) -> OpenPile:
        """
        :param moment: A moment before the recording.
        :return: The pull requests open then, each end at the commit it was at.
        """
        return self.pile_of(
            pull_requests=tuple(
                replace(
                    pull_request,
                    head=self._end_at(end=pull_request.head, moment=moment),
                    base=self._end_at(end=pull_request.base, moment=moment),
                )
                for pull_request in self.pull_requests
                if pull_request.was_open_at(moment=moment)
            ),
            default_branch_commit=self.commit_at(branch_name="main", moment=moment),
            moment=moment,
        )

    def _end_at(self, *, end: PullRequestEnd, moment: datetime) -> PullRequestEnd:
        """
        :param end: An end of a pull request, as recorded.
        :param moment: An earlier moment.
        :return: It at the commit it was at then, unchanged when no move is recorded.
        """
        commit = self.commit_at(branch_name=end.name, moment=moment)
        return end if commit is None else replace(end, commit=commit)

    @property
    def pile(self) -> OpenPile:
        """
        The pull requests open when GitHub was read.
        """
        return self.pile_of(
            pull_requests=tuple(
                pull_request
                for pull_request in self.pull_requests
                if pull_request.was_open_at(moment=self.taken_at)
            ),
            default_branch_commit=self.default_branch_commit,
            moment=self.taken_at,
        )

    def pile_of(
        self,
        *,
        pull_requests: tuple[RecordedPullRequest, ...],
        default_branch_commit: str,
        moment: datetime,
    ) -> OpenPile:
        """
        :param pull_requests: The pull requests open at a moment, each at the commit its
            branch was at.
        :param default_branch_commit: The commit the default branch was at.
        :param moment: The moment.
        :return: The pile then.
        """
        return OpenPile(
            git=self.clone,
            pull_requests=pull_requests,
            default_branch=PullRequestEnd(
                repository=pull_requests[0].base.repository,
                name="main",
                commit=default_branch_commit,
            ),
            checks=RecordedChecks(moment=moment),
        )
