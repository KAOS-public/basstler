"""
What the replay reads of the real merges: GitHub's recorded test runs and ready marks,
kept as one JSON file beside this module.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from basstler.github.states import CheckOutcome, ConclusionOutcome
from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

HISTORY_FILE = Path(__file__).parent / "data" / "history.json"
"""
Where the recorded history is kept.
"""

# %% what GitHub recorded


@dataclass(frozen=True, kw_only=True)
class TimeSpan:
    """
    The time between two moments.
    """

    start: datetime
    """
    When it begins.
    """

    end: datetime
    """
    When it ends.
    """

    @property
    def hours(self) -> float:
        """
        How long it lasts, in hours.
        """
        return (self.end - self.start).total_seconds() / 3600


class RecordedAttempt(ValidatedJSONModel):
    """
    One attempt at a workflow run, with the time it took on GitHub.
    """

    workflow_file_path: Path
    """
    The workflow it ran.
    """

    commit: str
    """
    The commit it ran on.
    """

    outcome: ConclusionOutcome
    """
    How it ended.
    """

    started_at: datetime
    """
    When it was started, its wait for a machine included.
    """

    ended_at: datetime
    """
    When it ended or was cancelled.
    """

    failed_jobs: tuple[str, ...] = ()
    """
    The names of its jobs that failed.
    """

    @property
    def span(self) -> TimeSpan:
        """
        The time it took.
        """
        return TimeSpan(start=self.started_at, end=self.ended_at)

    @property
    def passed(self) -> bool:
        """
        Whether it succeeded.
        """
        return self.outcome is CheckOutcome.SUCCESS


class MergedPullRequest(ValidatedJSONModel):
    """
    One pull request merged into ``main`` in the window.
    """

    pull_request_number: int
    """
    The pull request's number.
    """

    merge_commit: str
    """
    The commit of ``main`` that merged it.
    """

    merged_at: datetime
    """
    When it was merged.
    """

    ready_marked_at: datetime | None
    """
    When it was last marked ready for review before the merge; none when it never was a
    draft.
    """

    head_attempts: tuple[RecordedAttempt, ...]
    """
    Every recorded test run on one of its own commits, oldest first.
    """

    main_attempts: tuple[RecordedAttempt, ...]
    """
    Every recorded run of ``main``'s tests on its merge commit, oldest first.
    """


class RecordedHistory(ValidatedJSONModel):
    """
    The pull requests merged in the window, in the order they were merged.
    """

    pull_requests: tuple[MergedPullRequest, ...]
    """
    The pull requests.
    """

    @classmethod
    def read(cls, *, path: Path = HISTORY_FILE) -> RecordedHistory:
        """
        :return: The history kept at *path*.
        """
        return cls.from_json(data=json.loads(TextFile(path=path).read()))

    def write(self, *, path: Path = HISTORY_FILE) -> None:
        """
        Keep the history at *path*.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=path).write(text=json.dumps(self.to_json(), indent=1) + "\n")
