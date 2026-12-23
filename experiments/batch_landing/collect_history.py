"""
Read from GitHub what the replay needs of the pull requests merged in the window, and
keep it in :data:`experiments.batch_landing.history.HISTORY_FILE`. It only reads.

Usage, from the repository's root::

    python -m experiments.batch_landing.collect_history --clone <a clone holding refs/pull/*/head>
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from cyclopts import App
from pydantic import Field

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.github.client import GitHubReader, GitHubRestClient
from basstler.github.repository import Repository
from basstler.github.run_listing import ListedRun
from basstler.github.workflow_run import RunJobPage
from basstler.json_model import ValidatedJSONModel
from experiments.batch_landing.history import (
    MergedPullRequest,
    RecordedAttempt,
    RecordedHistory,
    TimeSpan,
)

WINDOW = TimeSpan(
    start=datetime.fromisoformat("2026-12-20T00:00:00+01:00"),
    end=datetime.fromisoformat("2026-12-24T00:00:00+01:00"),
)
"""
The days the hypothesis is about.
"""

app = App(help=__doc__)
"""
The command.
"""

# %% GitHub's answers


class RunEvent(StrEnum):
    """
    What starts the runs of the tests.
    """

    MAIN_MOVED = "push"
    PULL_REQUEST_CHANGED = "pull_request"


class TimelineEvent(StrEnum):
    """
    The entry of a pull request's history the replay reads.
    """

    READY_FOR_REVIEW = "ready_for_review"


class TimelineEntry(ValidatedJSONModel):
    """
    One entry of a pull request's history.
    """

    event: str
    """
    What happened.
    """

    created_at: datetime | None = None
    """
    When it happened, where the entry says.
    """


class RunAttempt(ListedRun):
    """
    One attempt at a run.
    """

    attempt_number: Annotated[int, Field(alias="run_attempt")]
    """
    Which attempt it is, counting from one.
    """

    started_at: Annotated[datetime, Field(alias="run_started_at")]
    """
    When the attempt was started.
    """

    updated_at: datetime
    """
    When the attempt last changed, which is when it ended once it is finished.
    """


# %% the collection


@dataclass(frozen=True, kw_only=True)
class HistoryCollector:
    """
    Reads the merges of a window from a clone, and their test runs from GitHub.
    """

    git: GitCommandRunner
    """
    A clone holding ``main`` and every pull request's head.
    """

    github: GitHubReader
    """
    What reads GitHub.
    """

    repository: Repository
    """
    The repository the pull requests were merged into.
    """

    test_workflows: frozenset[str] = frozenset(
        {"tests.yml", "windows-pull-request-tests.yml"}
    )
    """
    The file names of the workflows whose pass makes a pull request landable.
    """

    def collect(self, *, since: datetime, until: datetime) -> RecordedHistory:
        """
        :return: The pull requests merged into ``main`` between the two moments.
        """
        merges = self.git.run(
            "log",
            GitOption.FIRST_PARENT,
            GitOption.REVERSE,
            f"--since={since.isoformat()}",
            f"--until={until.isoformat()}",
            GitOption.FORMAT.join_value(value="%H %s"),
            "main",
        ).splitlines()
        with ThreadPoolExecutor(max_workers=8) as pool:
            return RecordedHistory(
                pull_requests=tuple(
                    pool.map(lambda listed: self.read_merge(listed=listed), merges)
                )
            )

    def read_merge(self, *, listed: str) -> MergedPullRequest:
        """
        :param listed: A merge commit's hash and subject.
        :return: The pull request it merged, with its recorded test runs.
        """
        merge_commit, _, subject = listed.partition(" ")
        number = int(subject.partition("#")[2].partition(" ")[0])
        merged_at = datetime.fromisoformat(
            self.git.run(
                "log",
                GitOption.ONE_COMMIT,
                GitOption.COMMITTER_DATE_FORMAT,
                merge_commit,
            )
        )
        marks = [
            entry.created_at
            for data in self.github.get_entries(
                path=f"{self.repository.issue_path(number=number)}/timeline?per_page=100"
            )
            if data["event"] == TimelineEvent.READY_FOR_REVIEW
            for entry in (TimelineEntry.from_json(data=data),)
        ]
        own_commits = self.git.run(
            "rev-list",
            GitOption.FIRST_PARENT,
            GitOption.REVERSE,
            f"{merge_commit}^1..{merge_commit}^2",
        ).splitlines()
        return MergedPullRequest(
            pull_request_number=number,
            merge_commit=merge_commit,
            merged_at=merged_at,
            ready_marked_at=max(marks, default=None),
            head_attempts=tuple(
                attempt
                for commit in own_commits
                for attempt in self.attempts_on(
                    commit=commit, event=RunEvent.PULL_REQUEST_CHANGED
                )
            ),
            main_attempts=self.attempts_on(
                commit=merge_commit, event=RunEvent.MAIN_MOVED
            ),
        )

    def attempts_on(
        self, *, commit: str, event: RunEvent
    ) -> tuple[RecordedAttempt, ...]:
        """
        :return: Every attempt at a test run *event* started on *commit*, oldest first.
        """
        listing = self.github.get(
            path=f"{self.repository.api_path}/actions/runs"
            f"?head_sha={commit}&event={event}&per_page=100"
        )
        attempts = [
            RunAttempt.from_json(
                data=self.github.get(
                    path=f"{self.repository.workflow_run_path(run=run['id'])}"
                    f"/attempts/{number}"
                )
            )
            for run in listing["workflow_runs"]
            if Path(run["path"]).name in self.test_workflows
            for number in range(1, run["run_attempt"] + 1)
        ]
        return tuple(
            RecordedAttempt(
                workflow_file_path=attempt.workflow_file_path,
                commit=attempt.commit,
                outcome=attempt.outcome,
                started_at=attempt.started_at,
                ended_at=attempt.updated_at,
                failed_jobs=self.failed_jobs_of(attempt=attempt),
            )
            for attempt in sorted(attempts, key=lambda attempt: attempt.started_at)
        )

    def failed_jobs_of(self, *, attempt: RunAttempt) -> tuple[str, ...]:
        """
        :return: The names of the attempt's jobs that failed; none when it did not.
        """
        if not attempt.failed:
            return ()
        jobs = RunJobPage.from_json(
            data=self.github.get(
                path=f"{self.repository.workflow_run_path(run=attempt.identifier)}"
                f"/attempts/{attempt.attempt_number}/jobs?per_page=100"
            )
        ).jobs
        return tuple(sorted(job.name for job in jobs if job.outcome == "failure"))


# %% the command


@app.default
def collect(
    *,
    clone: Path,
    repository: str = "KAOS-public/basstler",
    since: datetime = WINDOW.start,
    until: datetime = WINDOW.end,
) -> None:
    """
    Read the window's merges and write them beside this module.

    :param clone: A clone holding ``main`` and ``refs/pull/*/head``.
    :param repository: The repository, as ``owner/name``.
    :param since: The window's start.
    :param until: The window's end.
    """
    HistoryCollector(
        git=GitCommandRunner(working_directory=clone),
        github=GitHubRestClient(),
        repository=Repository.parse(text=repository),
    ).collect(since=since, until=until).write()


if __name__ == "__main__":
    app()
