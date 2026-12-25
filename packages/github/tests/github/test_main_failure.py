"""
The one issue that stays open while the tests on the default branch fail.
"""

from __future__ import annotations

import json
import shlex
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any

import pytest
import yaml

from dataclasses import replace

from basstler.affected_tests import (
    AnnotationTitle,
    FailedSuites,
    SuiteRun,
    SuiteSelection,
    UnreadFile,
)
from basstler.github import main_failure
from basstler.github.issue import (
    ClosingReason,
    Issue,
    IssueClosing,
    IssueComment,
    NewIssue,
)
from basstler.github.main_failure import (
    CandidateEscapes,
    FinishedRun,
    MainFailureTracker,
    MainTestsRunPost,
)
from basstler.github.repository import MAXIMUM_ANNOTATIONS_PER_PAGE, Repository
from basstler.github.rest_models import AnnotationLevel, CheckRunAnnotation
from basstler.github.states import CheckOutcome
from basstler.github.tooling_labels import GitHubLabel
from basstler.github.workflow_run import RunJob, RunJobPage, WorkflowRun
from basstler.package_map import Workspace

from basstler_testing.constants.paths import DatasetLocation, RepositoryLocation
from basstler_testing.github.issue_opening_client import IssueOpeningClient
from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler.text_file import TextFile

# %% a repository whose issues are recorded

REPOSITORY = Repository(owner="owner", name="project")
RUN_ID = 42
COMMIT = "0123456789abcdef0123456789abcdef01234567"
RUN_JOBS_PATH = RunJobPage.path(repository=REPOSITORY, run=RUN_ID)


def recorded(location: DatasetLocation) -> Any:
    """
    :param location: A recorded response.
    :return: It, parsed.
    """
    return json.loads(TextFile(path=location).read())


def client_listing(*issues: DatasetLocation) -> IssueOpeningClient:
    """
    :param issues: The open issues the listing answers with.
    :return: A client whose listing of the open issue answers with them, and which
        lists the recorded failed run's jobs.
    """
    return IssueOpeningClient(
        opened_issue=recorded(DatasetLocation.MAIN_FAILURE_OPENED_ISSUE),
        responses={
            MainFailureTracker(repository=REPOSITORY).open_issues_path: [
                recorded(issue) for issue in issues
            ],
            RUN_JOBS_PATH: recorded(DatasetLocation.MAIN_FAILURE_RUN_JOBS),
        },
    )


def finished_run(outcome: CheckOutcome) -> FinishedRun:
    """
    :param outcome: How the run ended.
    :return: The run on :data:`REPOSITORY` at :data:`COMMIT`, its jobs read from
        :func:`client_listing`.
    """
    return FinishedRun.read(
        repository=REPOSITORY,
        workflow_run=WorkflowRun(id=RUN_ID, head_sha=COMMIT, conclusion=outcome),
        github=client_listing(),
    )


def open_issue() -> Issue:
    """
    :return: The issue the recorded listing holds.
    """
    return Issue.from_json(data=recorded(DatasetLocation.MAIN_FAILURE_OPEN_ISSUE))


def comment_on(issue: Issue, run: FinishedRun) -> IssueComment:
    """
    :param issue: The issue commented on.
    :param run: The run the comment describes.
    :return: The write posting the comment.
    """
    return IssueComment(repository=REPOSITORY, number=issue.number, body=run.describe())


# %% what a run concludes


@pytest.mark.parametrize(
    ("outcome", "verdict"),
    [
        (CheckOutcome.FAILURE, main_failure.TestsRunVerdict.FAILING),
        (CheckOutcome.TIMED_OUT, main_failure.TestsRunVerdict.FAILING),
        (CheckOutcome.STARTUP_FAILURE, main_failure.TestsRunVerdict.FAILING),
        (CheckOutcome.SUCCESS, main_failure.TestsRunVerdict.PASSING),
        (CheckOutcome.CANCELLED, main_failure.TestsRunVerdict.UNDECIDED),
        (CheckOutcome.SKIPPED, main_failure.TestsRunVerdict.UNDECIDED),
    ],
)
def test_an_outcome_decides_what_the_run_says_about_main(outcome, verdict):
    """
    An outcome decides what the run says about main.
    """
    assert main_failure.TestsRunVerdict.from_run_check(outcome=outcome) is verdict


def test_a_failed_run_names_the_jobs_that_failed_or_timed_out():
    """
    A failed run names the jobs that failed or timed out.
    """
    jobs = RunJobPage.from_json(
        data=recorded(DatasetLocation.MAIN_FAILURE_RUN_JOBS)
    ).jobs

    run = finished_run(CheckOutcome.FAILURE)

    assert run.failed_jobs == (jobs[1].name, jobs[2].name)


def test_a_passed_run_reads_no_jobs():
    """
    A passed run reads no jobs.
    """
    run = FinishedRun.read(
        repository=REPOSITORY,
        workflow_run=WorkflowRun(
            id=RUN_ID, head_sha=COMMIT, conclusion=CheckOutcome.SUCCESS
        ),
        github=RecordedGitHubClient(),
    )

    assert run.failed_jobs == ()


# %% recording a run


def test_the_first_failure_opens_the_issue():
    """
    With no issue open, a failed run opens one labelled as a red main branch.
    """
    client = client_listing()
    run = finished_run(CheckOutcome.FAILURE)
    issue = MainFailureTracker(repository=REPOSITORY)

    recorded_issue = issue.record(run=run, github=client)

    assert recorded_issue == Issue.from_json(
        data=recorded(DatasetLocation.MAIN_FAILURE_OPENED_ISSUE)
    )
    assert client.writes == [
        NewIssue(
            repository=REPOSITORY,
            title=issue.title,
            body=run.describe(),
            labels=[GitHubLabel.BUG, GitHubLabel.MAIN_RED],
        )
    ]


def test_a_later_failure_comments_on_the_open_issue():
    """
    A later failure comments on the open issue.
    """
    client = client_listing(DatasetLocation.MAIN_FAILURE_OPEN_ISSUE)
    run = finished_run(CheckOutcome.FAILURE)

    recorded_issue = MainFailureTracker(repository=REPOSITORY).record(
        run=run, github=client
    )

    assert recorded_issue == open_issue()
    assert client.writes == [comment_on(open_issue(), run)]


def test_a_pass_closes_the_open_issue():
    """
    A passing run closes the open issue as completed.
    """
    client = client_listing(DatasetLocation.MAIN_FAILURE_OPEN_ISSUE)

    MainFailureTracker(repository=REPOSITORY).record(
        run=finished_run(CheckOutcome.SUCCESS), github=client
    )

    assert client.writes[-1] == IssueClosing(
        repository=REPOSITORY,
        number=open_issue().number,
        state_reason=ClosingReason.COMPLETED,
    )


def test_a_pass_with_no_open_issue_writes_nothing():
    """
    A pass with no open issue writes nothing.
    """
    client = client_listing()

    recorded_issue = MainFailureTracker(repository=REPOSITORY).record(
        run=finished_run(CheckOutcome.SUCCESS), github=client
    )

    assert recorded_issue is None
    assert client.writes == []


@pytest.mark.parametrize("conclusion", [CheckOutcome.CANCELLED, CheckOutcome.SKIPPED])
def test_an_undecided_run_leaves_the_open_issue_alone(conclusion):
    """
    An undecided run leaves the open issue alone.
    """
    client = client_listing(DatasetLocation.MAIN_FAILURE_OPEN_ISSUE)

    recorded_issue = MainFailureTracker(repository=REPOSITORY).record(
        run=finished_run(conclusion), github=client
    )

    assert recorded_issue is None
    assert client.writes == []


# %% showing the open issue


def test_the_open_issue_is_read_from_the_listing():
    """
    The open issue is read from the listing.
    """
    client = client_listing(DatasetLocation.MAIN_FAILURE_OPEN_ISSUE)

    assert (
        MainFailureTracker(repository=REPOSITORY).open_issue(github=client)
        == open_issue()
    )


def test_no_open_issue_while_the_tests_pass():
    """
    No open issue while the tests pass.
    """
    assert (
        MainFailureTracker(repository=REPOSITORY).open_issue(github=client_listing())
        is None
    )


# %% the workflow recording each run


def test_the_issue_follows_the_same_runs_of_the_tests_as_the_release():
    """
    The release follows every finished run of the tests on main, so the issue reports
    exactly the runs the release reads.
    """
    recording, release = (
        yaml.safe_load(TextFile(path=location).read())[True]
        for location in (
            RepositoryLocation.MAIN_FAILURE_WORKFLOW,
            RepositoryLocation.RELEASE_WORKFLOW,
        )
    )

    assert recording == release


class RecordOption(StrEnum):
    """
    The options through which the workflow's two steps hand each other the escapes.
    """

    WORKSPACE = "--workspace"
    OUTPUT = "--output"
    ESCAPES = "--escapes"


class StepKey(StrEnum):
    """
    The keys of a workflow step these tests read.
    """

    RUN = "run"
    CONTINUE_ON_ERROR = "continue-on-error"
    USES = "uses"
    WITH = "with"


def option_value(command: str, option: RecordOption) -> str:
    """
    :return: The word following *option* in *command*.
    """
    words = shlex.split(command)
    return words[words.index(option) + 1]


def test_the_escapes_are_written_from_the_tested_commit_by_a_step_that_cannot_stop_the_record():
    """
    The checkout holds the tested commit and its parent; the escape step reads it and
    may fail without stopping the step filing the issue, which reads what it wrote.
    """
    workflow = yaml.safe_load(
        TextFile(path=RepositoryLocation.MAIN_FAILURE_WORKFLOW.value).read()
    )
    (steps,) = (job["steps"] for job in workflow["jobs"].values())
    (checkout,) = (
        step
        for step in steps
        if step.get(StepKey.USES, "").startswith("actions/checkout")
    )
    (escape_step,) = (
        step
        for step in steps
        if f"{main_failure.__name__} escapes" in step.get(StepKey.RUN, "")
    )
    (record_step,) = (
        step
        for step in steps
        if f"{main_failure.__name__} record" in step.get(StepKey.RUN, "")
    )

    assert (
        checkout[StepKey.WITH]["ref"],
        checkout[StepKey.WITH]["fetch-depth"],
        option_value(escape_step[StepKey.RUN], RecordOption.WORKSPACE),
        escape_step[StepKey.CONTINUE_ON_ERROR],
        option_value(escape_step[StepKey.RUN], RecordOption.OUTPUT),
        steps.index(escape_step) < steps.index(record_step),
    ) == (
        "${{ github.event.workflow_run.head_sha }}",
        2,
        checkout[StepKey.WITH]["path"],
        True,
        option_value(record_step[StepKey.RUN], RecordOption.ESCAPES),
        True,
    )


# %% what the issue and its comments say


def test_a_failed_run_is_described_with_its_failed_jobs():
    """
    A failed run's post names the run, its commit and the jobs that failed.
    """
    run = finished_run(CheckOutcome.FAILURE)

    assert run.describe() == MainTestsRunPost(
        run=f"[This run]({run.url}) on {run.workflow_run.commit} failed.",
        failed_jobs="\n".join(f"- `{job}`" for job in run.failed_jobs),
    )


def test_a_passed_run_is_described_without_failed_jobs():
    """
    A passed run's post leaves the failed jobs out.
    """
    run = finished_run(CheckOutcome.SUCCESS)

    assert run.describe() == MainTestsRunPost(
        run=f"[This run]({run.url}) on {run.workflow_run.commit} passed."
    )


# %% the failed suites a pull request's selection would have skipped


HUB_SUITE = PurePosixPath("packages/hub/tests")
"""
A suite that does not read the documentation.
"""

NOTES_SUITE = PurePosixPath("packages/notes/tests")
"""
Another suite that does not read the documentation.
"""

SHARED_SUITE = PurePosixPath("test_support")
"""
A suite that declares reading the documentation.
"""

DOCUMENTATION_CHANGE = (PurePosixPath("docs/index.md"),)
"""
A change to a page of the documentation, which the shared helpers' suite declares
reading.
"""


def annotation(title: str | None, message: str) -> dict[str, Any]:
    """
    :return: An annotation of a job, as the REST listing returns it.
    """
    return CheckRunAnnotation(
        path=Path(".github"),
        start_line=1,
        annotation_level=AnnotationLevel.FAILURE,
        message=message,
        title=title,
    ).to_json()


def failed_suites_annotation(*suites: PurePosixPath) -> dict[str, Any]:
    """
    :return: The annotation a run of the suites leaves naming *suites* as failed.
    """
    return annotation(
        AnnotationTitle.FAILED_SUITES, FailedSuites(suite_directories=suites).message
    )


def unrelated_annotation() -> dict[str, Any]:
    """
    :return: An annotation of something else than the failed suites.
    """
    return annotation(None, "Process completed with exit code 1.")


def failed_jobs() -> list[RunJob]:
    """
    :return: The recorded run's jobs that failed: ``ruff`` and ``pytest on Python
        3.12``.
    """
    jobs = RunJobPage.from_json(
        data=recorded(DatasetLocation.MAIN_FAILURE_RUN_JOBS)
    ).jobs
    return [jobs[1], jobs[2]]


def client_annotating(
    *pages_of_the_tests_job: list[dict[str, Any]],
) -> IssueOpeningClient:
    """
    :return: A client listing no open issue and the recorded failed run's jobs:
        ``ruff`` with no annotation, and ``pytest on Python 3.12`` with
        *pages_of_the_tests_job*, page by page; with no page, its listing is refused.
    """
    ruff, tests = failed_jobs()
    annotation_pages = {
        REPOSITORY.check_run_annotations_path(
            check_run=tests.identifier, page=page
        ): entries
        for page, entries in enumerate(pages_of_the_tests_job, start=1)
    }
    return IssueOpeningClient(
        opened_issue=recorded(DatasetLocation.MAIN_FAILURE_OPENED_ISSUE),
        responses={
            MainFailureTracker(repository=REPOSITORY).open_issues_path: [],
            RUN_JOBS_PATH: recorded(DatasetLocation.MAIN_FAILURE_RUN_JOBS),
            REPOSITORY.check_run_annotations_path(
                check_run=ruff.identifier, page=1
            ): [],
            **annotation_pages,
        },
    )


def documentation_selection() -> SuiteSelection:
    """
    :return: What a pull request's selection chooses for :data:`DOCUMENTATION_CHANGE`:
        the shared helpers' suite runs, the hub's and the notes' are skipped.
    """
    return SuiteSelection(
        run=SuiteRun(workspace=Workspace(root=RepositoryLocation.ROOT.value)),
        changed_files=DOCUMENTATION_CHANGE,
        unread_file=UnreadFile.RUNS_NO_SUITE,
    )


def test_the_failed_suites_are_read_from_the_annotations_of_the_failed_jobs():
    """
    ``pytest on Python 3.12`` named the hub's and the shared helpers' suites as failed,
    beside an annotation of something else.
    """
    client = client_annotating(
        [unrelated_annotation(), failed_suites_annotation(HUB_SUITE, SHARED_SUITE)]
    )

    assert finished_run(CheckOutcome.FAILURE).failed_suites(github=client) == (
        HUB_SUITE,
        SHARED_SUITE,
    )


def test_an_annotation_on_a_later_page_is_read():
    """
    A full first page of other annotations pushes the failed suites onto the second.
    """
    full_page = [unrelated_annotation()] * MAXIMUM_ANNOTATIONS_PER_PAGE
    client = client_annotating(full_page, [failed_suites_annotation(HUB_SUITE)])

    assert finished_run(CheckOutcome.FAILURE).failed_suites(github=client) == (
        HUB_SUITE,
    )


def test_a_failed_suite_the_selection_would_have_skipped_is_a_candidate_escape():
    """
    For a change to the documentation, the selection runs the shared helpers' suite and
    skips the hub's: only the hub's failure escaped.
    """
    client = client_annotating([failed_suites_annotation(HUB_SUITE, SHARED_SUITE)])

    run = finished_run(CheckOutcome.FAILURE).record_candidate_escapes(
        selection=documentation_selection(), github=client
    )

    assert run.candidate_escapes == (HUB_SUITE,)


@pytest.mark.parametrize(
    "pages",
    [(), ([unrelated_annotation()],)],
    ids=["annotations refused", "no failed suite named"],
)
def test_a_run_whose_failed_suites_cannot_be_read_names_no_escape(pages):
    """
    The issue is still filed, without the escapes it cannot tell.
    """
    run = finished_run(CheckOutcome.FAILURE).record_candidate_escapes(
        selection=documentation_selection(), github=client_annotating(*pages)
    )

    assert (run.candidate_escapes, run.describe().candidate_escapes) == ((), None)


def test_each_candidate_escape_is_listed_in_the_post():
    """
    The post lists each failed suite the selection would have skipped, after saying that
    it is only a candidate.
    """
    run = replace(
        finished_run(CheckOutcome.FAILURE), candidate_escapes=(HUB_SUITE, NOTES_SUITE)
    )

    assert run.describe().candidate_escapes.splitlines()[1:] == [
        f"- `{HUB_SUITE}`",
        f"- `{NOTES_SUITE}`",
    ]


# %% the commands


def recording_command_arguments() -> dict[str, Any]:
    """
    :return: The run both commands are told about: the recorded failed one.
    """
    return {
        "repository": REPOSITORY.full_name,
        "run": RUN_ID,
        "commit": COMMIT,
        "conclusion": CheckOutcome.FAILURE,
    }


def test_the_escape_step_writes_each_failed_suite_the_selection_skips(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """
    For a change to the documentation, the failed hub suite is written; the failed
    shared helpers' suite, which ran, is not.
    """
    client = client_annotating([failed_suites_annotation(HUB_SUITE, SHARED_SUITE)])
    monkeypatch.setattr(main_failure, "GitHubRestClient", lambda: client)
    monkeypatch.setattr(
        SuiteSelection,
        "changed_files_since",
        staticmethod(lambda revision, root: DOCUMENTATION_CHANGE),
    )
    output = tmp_path / "escapes.txt"

    main_failure.escapes(
        **recording_command_arguments(),
        workspace=RepositoryLocation.ROOT.value,
        output=output,
    )

    assert CandidateEscapes.read(path=output) == CandidateEscapes(
        suite_directories=(HUB_SUITE,)
    )


@pytest.mark.parametrize("written", [True, False], ids=["written", "not written"])
def test_the_record_files_the_issue_with_the_escapes_the_escape_step_wrote(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, written
):
    """
    A missing file, from an escape step that failed, files the issue without escapes.
    """
    client = client_annotating()
    monkeypatch.setattr(main_failure, "GitHubRestClient", lambda: client)
    escapes = tmp_path / "escapes.txt"
    if written:
        CandidateEscapes(suite_directories=(HUB_SUITE,)).write(path=escapes)

    main_failure.record(**recording_command_arguments(), escapes=escapes)

    (opening,) = client.writes
    assert opening.body.candidate_escapes == (
        replace(finished_run(CheckOutcome.FAILURE), candidate_escapes=(HUB_SUITE,))
        .describe()
        .candidate_escapes
        if written
        else None
    )
