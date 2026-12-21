"""
The one issue that stays open while the tests on the default branch fail.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.github.main_failure record --repository <owner/name>
        --run <run id> --commit <sha> --conclusion <conclusion>
    "${BASSTLER_PYTHON}" -m basstler.github.main_failure show --repository <owner/name>
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated

from cyclopts import App

from basstler.github.client import (
    GitHubClient,
    GitHubReader,
    GitHubRestClient,
)
from basstler.github.issue import (
    ClosingReason,
    Issue,
    IssueClosing,
    IssueComment,
    IssueListing,
    IssueState,
    NewIssue,
)
from basstler.github.post import GitHubPost, PostSection
from basstler.github.repository import HasRepository, Repository
from basstler.github.states import CheckOutcome
from basstler.github.tooling_labels import GitHubLabel
from basstler.github.workflow_run import RunJobPage, WorkflowRun
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% what one run of the tests says about the default branch


class TestsRunVerdict(StrEnum):
    """
    What a finished run of the tests says about the default branch.
    """

    FAILING = "failing"
    """
    The run failed, so the tests on the default branch fail.
    """

    PASSING = "passing"
    """
    The run succeeded, so the tests on the default branch pass.
    """

    UNDECIDED = "undecided"
    """
    The run was cancelled, skipped or otherwise proves nothing.
    """

    @classmethod
    def from_run_check(cls, *, outcome: CheckOutcome) -> TestsRunVerdict:
        """
        :param outcome: How a run or one of its jobs ended.
        :return: What that says about the default branch.
        """
        if outcome in {
            CheckOutcome.FAILURE,
            CheckOutcome.TIMED_OUT,
            CheckOutcome.STARTUP_FAILURE,
        }:
            return cls.FAILING
        if outcome is CheckOutcome.SUCCESS:
            return cls.PASSING
        return cls.UNDECIDED


@dataclass(frozen=True, kw_only=True)
class FinishedRun(HasRepository):
    """
    One finished run of the tests on the default branch, with the jobs that failed.
    """

    workflow_run: WorkflowRun
    """
    The run.
    """

    failed_jobs: tuple[str, ...] = ()
    """
    The names of the jobs that failed, as the run lists them.
    """

    @classmethod
    def read(
        cls, *, repository: Repository, workflow_run: WorkflowRun, github: GitHubReader
    ) -> FinishedRun:
        """
        :param repository: The repository the run tested.
        :param workflow_run: The finished run.
        :param github: What reads a failed run's jobs.
        :return: The run, with its failed jobs when it failed.
        """
        if (
            TestsRunVerdict.from_run_check(outcome=workflow_run.outcome)
            is not TestsRunVerdict.FAILING
        ):
            return cls(repository=repository, workflow_run=workflow_run)
        page = RunJobPage.from_json(
            data=github.get(
                path=RunJobPage.path(repository=repository, run=workflow_run.identifier)
            )
        )
        failed = tuple(
            job.name
            for job in page.jobs
            if TestsRunVerdict.from_run_check(outcome=job.outcome)
            is TestsRunVerdict.FAILING
        )
        return cls(repository=repository, workflow_run=workflow_run, failed_jobs=failed)

    @property
    def verdict(self) -> TestsRunVerdict:
        """
        What the run says about the default branch.
        """
        return TestsRunVerdict.from_run_check(outcome=self.workflow_run.outcome)

    @property
    def url(self) -> str:
        """
        The run's page on GitHub.
        """
        return self.repository.workflow_run_url(run=self.workflow_run.identifier)

    def describe(self) -> MainTestsRunPost:
        """
        :return: The run, its commit and, when it failed, its failed jobs.
        """
        run = f"[This run]({self.url}) on {self.workflow_run.commit}"
        if self.verdict is not TestsRunVerdict.FAILING:
            return MainTestsRunPost(run=f"{run} passed.")
        return MainTestsRunPost(
            run=f"{run} failed.",
            failed_jobs="\n".join(f"- `{job}`" for job in self.failed_jobs),
        )


class MainTestsRunPost(GitHubPost):
    """
    The issue, or the comment on it, telling how a run of the tests on the default
    branch ended.
    """

    run: Annotated[str, PostSection(label="Run")]
    """
    The run's link and commit, and whether it passed.
    """

    failed_jobs: Annotated[str | None, PostSection(label="Failed jobs")] = None
    """
    The jobs that failed, as a list; ``None`` for a run that passed.
    """


# %% the issue


@dataclass(frozen=True, kw_only=True)
class MainFailureTracker(HasRepository):
    """
    Keeps exactly one issue open, labelled :attr:`GitHubLabel.MAIN_RED`, while the
    default branch's tests fail.
    """

    title: str = "The tests on main are failing"
    """
    The title the issue is opened with.
    """

    @property
    def open_issues_path(self) -> str:
        """
        The listing of the open issue, if there is one.
        """
        listing = IssueListing(
            labels=GitHubLabel.MAIN_RED, state=IssueState.OPEN, per_page=1
        )
        return self.repository.issue_listing_path(query=listing.query)

    def open_issue(self, *, github: GitHubReader) -> Issue | None:
        """
        :param github: What reads the issues.
        :return: The open issue, or ``None`` while the tests pass.
        """
        listed = github.get(path=self.open_issues_path)
        if not listed:
            return None
        return Issue.from_json(data=listed[0])

    def record(self, *, run: FinishedRun, github: GitHubClient) -> Issue | None:
        """
        :param run: The run of the tests that just finished.
        :param github: What reads and writes the issues.
        :return: The issue the run opened, commented on or closed, or ``None`` when it
            changed nothing.
        """
        if run.verdict is TestsRunVerdict.UNDECIDED:
            return None
        issue = self.open_issue(github=github)
        if run.verdict is TestsRunVerdict.FAILING:
            return self.report_failure(run=run, issue=issue, github=github)
        if issue is None:
            return None
        self.report_pass(run=run, issue=issue, github=github)
        return issue

    def report_failure(
        self, *, run: FinishedRun, issue: Issue | None, github: GitHubClient
    ) -> Issue:
        """
        Comment on the open issue, or open one when none is.

        :param run: The failed run.
        :param issue: The issue already open, if there is one.
        :param github: What writes the issues.
        :return: The issue now reporting the failure.
        """
        if issue is not None:
            self.comment(issue=issue, run=run, github=github)
            return issue
        opened = github.send(
            write=NewIssue(
                repository=self.repository,
                title=self.title,
                body=run.describe(),
                labels=[GitHubLabel.BUG, GitHubLabel.MAIN_RED],
            )
        )
        return Issue.from_json(data=opened)

    def report_pass(
        self, *, run: FinishedRun, issue: Issue, github: GitHubClient
    ) -> None:
        """
        Comment the passing run on the open issue and close it as completed.

        :param run: The run that passed.
        :param issue: The open issue.
        :param github: What writes the issues.
        """
        self.comment(issue=issue, run=run, github=github)
        github.send(
            write=IssueClosing(
                repository=self.repository,
                number=issue.number,
                state_reason=ClosingReason.COMPLETED,
            )
        )

    def comment(self, *, issue: Issue, run: FinishedRun, github: GitHubClient) -> None:
        """
        Post the run's description on the issue.

        :param issue: The issue to comment on.
        :param run: The run the comment describes.
        :param github: What writes the comment.
        """
        github.send(
            write=IssueComment(
                repository=self.repository, number=issue.number, body=run.describe()
            )
        )


# %% the command line

app = App(help=__doc__)
"""
The commands recording a run and showing the open issue.
"""


@app.command
def record(repository: str, run: int, commit: str, conclusion: str) -> None:
    """
    Open, comment on or close the issue after a run of the tests on the default branch.

    :param repository: The tested repository, as ``owner/name``.
    :param run: The Actions run's own number.
    :param commit: The commit the run tested.
    :param conclusion: How the run ended, as Actions spells it.
    """
    tested = Repository.parse(text=repository)
    github = GitHubRestClient()
    workflow_run = WorkflowRun(
        id=run, head_sha=commit, conclusion=CheckOutcome.from_conclusion(conclusion)
    )
    issue = MainFailureTracker(repository=tested).record(
        run=FinishedRun.read(
            repository=tested, workflow_run=workflow_run, github=github
        ),
        github=github,
    )
    if issue is not None:
        logger.info(issue.url)


@app.command
def show(repository: str) -> None:
    """
    Print the open issue's page, or nothing while the tests pass.

    :param repository: The repository, as ``owner/name``.
    """
    issue = MainFailureTracker(repository=Repository.parse(text=repository)).open_issue(
        github=GitHubRestClient()
    )
    if issue is not None:
        logger.info(issue.url)


if __name__ == "__main__":
    app()
