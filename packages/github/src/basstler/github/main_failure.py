"""
The one issue that stays open while the tests on the default branch fail.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.github.main_failure record --repository <owner/name>
        --run <run id> --commit <sha> --conclusion <conclusion>
    "${BASSTLER_PYTHON}" -m basstler.github.main_failure show --repository <owner/name>
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Annotated

from cyclopts import App

from basstler.affected_tests import (
    PULL_REQUEST_UNREAD_FILE,
    AnnotationTitle,
    FailedSuites,
    SuiteRun,
    SuiteSelection,
)

from basstler.github.client import (
    GitHubAttemptReader,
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
from basstler.github.repository import (
    MAXIMUM_ANNOTATIONS_PER_PAGE,
    HasRepository,
    Repository,
)
from basstler.github.states import CheckOutcome
from basstler.github.tooling_labels import GitHubLabel
from basstler.github.rest_models import CheckRunAnnotation
from basstler.github.workflow_run import RunJobPage, WorkflowRun
from basstler.package_map import Workspace
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(__name__)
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
    def from_run_check(cls, outcome: CheckOutcome) -> TestsRunVerdict:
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


@dataclass(frozen=True)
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

    candidate_escapes: tuple[PurePosixPath, ...] = ()
    """
    The directory of each failed suite a pull request's selection would have skipped
    for the run's commit.
    """

    @classmethod
    def read(
        cls, repository: Repository, workflow_run: WorkflowRun, github: GitHubReader
    ) -> FinishedRun:
        """
        :param repository: The repository the run tested.
        :param workflow_run: The finished run.
        :param github: What reads a failed run's jobs.
        :return: The run, with its failed jobs when it failed.
        """
        if (
            TestsRunVerdict.from_run_check(workflow_run.outcome)
            is not TestsRunVerdict.FAILING
        ):
            return cls(repository, workflow_run)
        page = RunJobPage.from_json(
            github.get(RunJobPage.path(repository, workflow_run.identifier))
        )
        failed = tuple(
            job.name
            for job in page.jobs
            if TestsRunVerdict.from_run_check(job.outcome) is TestsRunVerdict.FAILING
        )
        return cls(repository, workflow_run, failed)

    def failed_suites(
        self, github: GitHubAttemptReader
    ) -> tuple[PurePosixPath, ...] | None:
        """
        :param github: What reads the run's jobs and their annotations.
        :return: The directory of each suite its failed jobs name as failed; none when
            GitHub refused a read.
        """
        listed = github.attempt_get(
            RunJobPage.path(self.repository, self.workflow_run.identifier)
        )
        if listed.failure is not None:
            return None
        suites: list[PurePosixPath] = []
        for job in RunJobPage.from_json(listed.body).jobs:
            if (
                TestsRunVerdict.from_run_check(job.outcome)
                is not TestsRunVerdict.FAILING
            ):
                continue
            annotations = self.annotations_of(job.identifier, github)
            if annotations is None:
                return None
            suites.extend(
                suite
                for annotation in annotations
                if annotation.title == AnnotationTitle.FAILED_SUITES
                for suite in FailedSuites.from_annotation_message(
                    annotation.message
                ).suite_directories
            )
        return tuple(suites)

    def annotations_of(
        self, job: int, github: GitHubAttemptReader
    ) -> list[CheckRunAnnotation] | None:
        """
        :param job: A job of the run, by its own number.
        :param github: What reads its annotations.
        :return: Every annotation of the job, page by page; none when GitHub refused a
            page.
        """
        annotations: list[CheckRunAnnotation] = []
        for page in itertools.count(1):
            listed = github.attempt_get(
                self.repository.check_run_annotations_path(job, page)
            )
            if listed.failure is not None:
                return None
            annotations.extend(map(CheckRunAnnotation.from_json, listed.body))
            if len(listed.body) < MAXIMUM_ANNOTATIONS_PER_PAGE:
                return annotations

    def with_candidate_escapes(
        self, selection: SuiteSelection, github: GitHubAttemptReader
    ) -> FinishedRun:
        """
        :param selection: What a pull request's selection chooses for the run's commit.
        :param github: What reads which suites failed.
        :return: The run, naming each failed suite *selection* skips; none when the
            failed suites cannot be read.
        """
        skipped = set(selection.skipped_suite_directories)
        failed = self.failed_suites(github) or ()
        return replace(
            self,
            candidate_escapes=tuple(suite for suite in failed if suite in skipped),
        )

    @property
    def verdict(self) -> TestsRunVerdict:
        """
        What the run says about the default branch.
        """
        return TestsRunVerdict.from_run_check(self.workflow_run.outcome)

    @property
    def url(self) -> str:
        """
        The run's page on GitHub.
        """
        return self.repository.workflow_run_url(self.workflow_run.identifier)

    def describe(self) -> MainTestsRunPost:
        """
        :return: The run, its commit and, when it failed, its failed jobs.
        """
        run = f"[This run]({self.url}) on {self.workflow_run.commit}"
        if self.verdict is not TestsRunVerdict.FAILING:
            return MainTestsRunPost(run=f"{run} passed.")
        escapes = (
            "A pull request's selection would have skipped these failed suites for this "
            "commit's changes, so a change may have merged without running them. A "
            "flaky test, or two changes that only fail together, look the same.\n"
            + "\n".join(f"- `{suite}`" for suite in self.candidate_escapes)
            if self.candidate_escapes
            else None
        )
        return MainTestsRunPost(
            run=f"{run} failed.",
            failed_jobs="\n".join(f"- `{job}`" for job in self.failed_jobs),
            candidate_escapes=escapes,
        )


class MainTestsRunPost(GitHubPost):
    """
    The issue, or the comment on it, telling how a run of the tests on the default
    branch ended.
    """

    run: Annotated[str, PostSection("Run")]
    """
    The run's link and commit, and whether it passed.
    """

    failed_jobs: Annotated[str | None, PostSection("Failed jobs")] = None
    """
    The jobs that failed, as a list; ``None`` for a run that passed.
    """

    candidate_escapes: Annotated[str | None, PostSection("Candidate escapes")] = None
    """
    The failed suites a pull request's selection would have skipped, as a list;
    ``None`` when there are none.
    """


# %% the escapes, as the escape step hands them to the record


ESCAPE_SEPARATOR = "\n"
"""
What ends each suite in the file of the escapes.
"""


@dataclass(frozen=True)
class CandidateEscapes:
    """
    The failed suites a pull request's selection would have skipped, as one step of
    the workflow writes them for the next.
    """

    suite_directories: tuple[PurePosixPath, ...]
    """
    The directory of each, relative to the workspace's root.
    """

    @classmethod
    def read(cls, path: Path) -> CandidateEscapes:
        """
        :return: The escapes written at *path*; none when nothing was written, as
            after an escape step that failed.
        """
        if not path.exists():
            return cls(())
        return cls(tuple(map(PurePosixPath, TextFile(path).read().split())))

    def write(self, path: Path) -> None:
        """
        Write the escapes at *path*, one suite per line.
        """
        TextFile(path).write(
            "".join(f"{suite}{ESCAPE_SEPARATOR}" for suite in self.suite_directories)
        )


# %% the issue


@dataclass(frozen=True)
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
        listing = IssueListing(GitHubLabel.MAIN_RED, IssueState.OPEN, per_page=1)
        return self.repository.issue_listing_path(listing.query)

    def open_issue(self, github: GitHubReader) -> Issue | None:
        """
        :param github: What reads the issues.
        :return: The open issue, or ``None`` while the tests pass.
        """
        listed = github.get(self.open_issues_path)
        if not listed:
            return None
        return Issue.from_json(listed[0])

    def record(self, run: FinishedRun, github: GitHubClient) -> Issue | None:
        """
        :param run: The run of the tests that just finished.
        :param github: What reads and writes the issues.
        :return: The issue the run opened, commented on or closed, or ``None`` when it
            changed nothing.
        """
        if run.verdict is TestsRunVerdict.UNDECIDED:
            return None
        issue = self.open_issue(github)
        if run.verdict is TestsRunVerdict.FAILING:
            return self.report_failure(run, issue, github)
        if issue is None:
            return None
        self.report_pass(run, issue, github)
        return issue

    def report_failure(
        self, run: FinishedRun, issue: Issue | None, github: GitHubClient
    ) -> Issue:
        """
        Comment on the open issue, or open one when none is.

        :param run: The failed run.
        :param issue: The issue already open, if there is one.
        :param github: What writes the issues.
        :return: The issue now reporting the failure.
        """
        if issue is not None:
            self.comment(issue, run, github)
            return issue
        opened = github.send(
            NewIssue(
                self.repository,
                self.title,
                run.describe(),
                [GitHubLabel.BUG, GitHubLabel.MAIN_RED],
            )
        )
        return Issue.from_json(opened)

    def report_pass(self, run: FinishedRun, issue: Issue, github: GitHubClient) -> None:
        """
        Comment the passing run on the open issue and close it as completed.

        :param run: The run that passed.
        :param issue: The open issue.
        :param github: What writes the issues.
        """
        self.comment(issue, run, github)
        github.send(
            IssueClosing(self.repository, issue.number, ClosingReason.COMPLETED)
        )

    def comment(self, issue: Issue, run: FinishedRun, github: GitHubClient) -> None:
        """
        Post the run's description on the issue.

        :param issue: The issue to comment on.
        :param run: The run the comment describes.
        :param github: What writes the comment.
        """
        github.send(IssueComment(self.repository, issue.number, run.describe()))


# %% the command line

PARENT_COMMIT = "HEAD^1"
"""
The commit a push to the default branch changed, its tested commit's first parent.
"""

app = App(help=__doc__)
"""
The commands recording a run and showing the open issue.
"""


@app.command
def escapes(
    repository: str,
    run: int,
    commit: str,
    conclusion: str,
    workspace: Path,
    output: Path,
) -> None:
    """
    Write each failed suite a pull request's selection would have skipped for the
    changes of a run's commit.

    :param repository: The tested repository, as ``owner/name``.
    :param run: The Actions run's own number.
    :param commit: The commit the run tested.
    :param conclusion: How the run ended, as Actions spells it.
    :param workspace: A checkout of *commit* with its parent.
    :param output: The file the suites are written to, one per line.
    """
    tested = Repository.parse(repository)
    github = GitHubRestClient()
    workflow_run = WorkflowRun(run, commit, CheckOutcome.from_conclusion(conclusion))
    finished = FinishedRun.read(tested, workflow_run, github)
    suite_run = SuiteRun(Workspace(workspace.resolve()))
    selection = SuiteSelection(
        suite_run,
        SuiteSelection.changed_files_since(PARENT_COMMIT, suite_run.workspace.root),
        PULL_REQUEST_UNREAD_FILE,
    )
    escaped = finished.with_candidate_escapes(selection, github)
    CandidateEscapes(escaped.candidate_escapes).write(output)


@app.command
def record(
    repository: str,
    run: int,
    commit: str,
    conclusion: str,
    escapes: Path | None = None,
) -> None:
    """
    Open, comment on or close the issue after a run of the tests on the default branch.

    :param repository: The tested repository, as ``owner/name``.
    :param run: The Actions run's own number.
    :param commit: The commit the run tested.
    :param conclusion: How the run ended, as Actions spells it.
    :param escapes: The file :func:`escapes` wrote the run's candidate escapes to,
        which may be missing.
    """
    tested = Repository.parse(repository)
    github = GitHubRestClient()
    workflow_run = WorkflowRun(run, commit, CheckOutcome.from_conclusion(conclusion))
    finished = FinishedRun.read(tested, workflow_run, github)
    if escapes is not None:
        finished = replace(
            finished,
            candidate_escapes=CandidateEscapes.read(escapes).suite_directories,
        )
    issue = MainFailureTracker(tested).record(finished, github)
    if issue is not None:
        logger.info(issue.url)


@app.command
def show(repository: str) -> None:
    """
    Print the open issue's page, or nothing while the tests pass.

    :param repository: The repository, as ``owner/name``.
    """
    issue = MainFailureTracker(Repository.parse(repository)).open_issue(
        GitHubRestClient()
    )
    if issue is not None:
        logger.info(issue.url)


if __name__ == "__main__":
    app()
