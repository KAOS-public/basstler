"""
What was known about each pull request on the day it was opened, for hypothesis H4.

Usage: ``python record_starts.py CLONE``, where ``CLONE`` holds ``refs/pull/*/head``.
Writes ``data/starts.jsonl``.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cached_property
from pathlib import Path

from recorded import RecordedFile, RecordedPullRequest, Recording

from basstler.git.commands import GitCommandRunner
from basstler.json_model import ValidatedJSONModel
from basstler.open_pull_requests.change import OwnChange
from basstler.text_file import TextFile

FIRST_OPENED = datetime.fromisoformat("2026-11-08T00:00:00+00:00")
"""
The day from which pull requests are counted, as in the hypothesis.
"""

STUCK_AFTER = timedelta(days=7)
"""
How long a pull request is open before it counts as stuck.
"""

QUICK_WITHIN = timedelta(days=1)
"""
How soon a pull request merges to count as quick.
"""

FIX_LABELS = {"bug", "bug-fix"}
"""
The labels of a pull request that fixes something.
"""

# %% one start


class PullRequestStart(ValidatedJSONModel):
    """
    One pull request on the day it was opened, and what became of it.
    """

    number: int
    """
    Its number.
    """

    opened_at: datetime
    """
    When it was opened.
    """

    open_below: int
    """
    How many pull requests that were open then had all their commits in its branch.
    """

    first_day_line_count: int
    """
    How many lines it changed beside those a day after it was opened, or at its end if
    that came sooner.
    """

    open_count: int
    """
    How many other pull requests were open.
    """

    in_plan: bool
    """
    Whether a plan ever recorded it for one of its items.
    """

    is_fix: bool
    """
    Whether it is labelled as fixing a bug.
    """

    stuck: bool
    """
    Whether it was still open a week later.
    """

    quick: bool
    """
    Whether it merged within a day.
    """


# %% reading them


@dataclass(frozen=True, kw_only=True)
class StartReader:
    """
    Works out what was known at each start from the recorded branch moves.
    """

    recording: Recording
    """
    The recorded pull requests.
    """

    @cached_property
    def planned_numbers(self) -> frozenset[int]:
        """
        The pull requests a plan ever recorded.
        """
        (entry,) = RecordedFile(file_name="planned_pull_requests.json").entries
        return frozenset(entry["recorded_in_a_plan"])

    def starts(self) -> list[PullRequestStart]:
        """
        :return: Every pull request opened early enough to be seen for a week.
        """
        return [
            self._start_of(pull_request=pull_request)
            for pull_request in self.recording.pull_requests
            if FIRST_OPENED
            <= pull_request.created_at
            <= self.recording.taken_at - STUCK_AFTER
        ]

    def _start_of(self, *, pull_request: RecordedPullRequest) -> PullRequestStart:
        """
        :param pull_request: A pull request.
        :return: It as it was when opened.
        """
        opened_at = pull_request.created_at
        ended_at = pull_request.closed_at or self.recording.taken_at
        return PullRequestStart(
            number=pull_request.number,
            opened_at=opened_at,
            open_below=len(self._below(pull_request=pull_request, moment=opened_at)),
            first_day_line_count=self._line_count(
                pull_request=pull_request,
                moment=min(ended_at, opened_at + QUICK_WITHIN),
            ),
            open_count=sum(
                other.was_open_at(moment=opened_at)
                for other in self.recording.pull_requests
                if other is not pull_request
            ),
            in_plan=pull_request.number in self.planned_numbers,
            is_fix=not FIX_LABELS.isdisjoint(pull_request.label_names),
            stuck=ended_at - opened_at > STUCK_AFTER,
            quick=pull_request.merged and ended_at - opened_at <= QUICK_WITHIN,
        )

    def _head(self, *, pull_request: RecordedPullRequest, moment: datetime) -> str:
        """
        :param pull_request: A pull request.
        :param moment: A moment.
        :return: The commit its branch was at.
        """
        return self.recording.commit_at(
            branch_name=pull_request.head.name, moment=moment
        )

    def _below(
        self, *, pull_request: RecordedPullRequest, moment: datetime
    ) -> list[str]:
        """
        :param pull_request: A pull request.
        :param moment: A moment.
        :return: The heads, then, of the older open pull requests its branch held.
        """
        default_branch = self.recording.commit_at(branch_name="main", moment=moment)
        commits = set(
            self.recording.clone.run(
                "rev-list",
                self._head(pull_request=pull_request, moment=moment),
                f"^{default_branch}",
            ).splitlines()
        )
        heads = [
            self._head(pull_request=other, moment=moment)
            for other in self.recording.pull_requests
            if other.number < pull_request.number
            and other.created_at < moment
            and (other.closed_at is None or other.closed_at >= moment)
        ]
        return [head for head in heads if head in commits]

    def _line_count(
        self, *, pull_request: RecordedPullRequest, moment: datetime
    ) -> int:
        """
        :param pull_request: A pull request.
        :param moment: A moment.
        :return: The fewest lines it changed since the default branch or one of the pull
            requests below it.
        """
        clone = self.recording.clone
        head = self._head(pull_request=pull_request, moment=moment)
        starts = [
            self.recording.commit_at(branch_name="main", moment=moment),
            *self._below(pull_request=pull_request, moment=moment),
        ]
        return min(
            OwnChange(
                git=clone,
                base_commit=clone.merge_base(first=start, second=head),
                head_commit=head,
            ).line_count
            for start in starts
        )


def main() -> None:
    """
    Write what was known at each start.
    """
    starts = StartReader(
        recording=Recording(clone=GitCommandRunner(working_directory=Path(sys.argv[1])))
    ).starts()
    TextFile(path=RecordedFile(file_name="starts.jsonl").path).write(
        text="".join(f"{json.dumps(start.to_json())}\n" for start in starts)
    )
    print(len(starts))


if __name__ == "__main__":
    main()
