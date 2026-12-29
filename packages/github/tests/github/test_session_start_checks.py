"""
Tests for :mod:`basstler.github.session_start_checks`: the rows a session start reports
of the repository's Actions usage and of the default branch's tests.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from basstler.environment import GitHubCredentialVariable
from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteAction
from basstler.github.actions_budget import ActionsBudget, WorkflowLimits
from basstler.github.actions_usage import UsageReport
from basstler.github.contribution import GitHubContribution
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.issue import Issue
from basstler.github.main_failure import MainFailureTracker
from basstler.github.repository import Repository
from basstler.github.session_start_checks import (
    ActionsUsageCheck,
    ActionsUsageLine,
    MainTestsCheck,
    MainTestsLine,
)
from basstler.playbook.contribution import PackageContribution
from basstler.playbook.playbook import Playbook
from basstler.playbook.session_start import (
    NOT_CHECKED_PREFIX,
    SessionStart,
    SessionStartStep,
    StepReport,
    SummaryRow,
)
from basstler.text_file import TextFile
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import RemoteName
from basstler_testing.github.recorded_client import RecordedGitHubClient

from .test_actions_usage import CannedResponseClient

REPOSITORY = Repository(owner="owner", name="project")
"""
The repository the checked clone points at.
"""

TOKEN = "a-token-of-no-known-shape"
"""
The credential of the clone's remote.
"""

DEADLINE_SECONDS = 20.0
"""
How long a run of the checks is waited for, more than any of them needs.
"""


@pytest.fixture
def clone(tmp_path: Path) -> GitCommandRunner:
    """
    :return: A clone with no remote.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    return git


@pytest.fixture
def clone_of_repository(clone: GitCommandRunner) -> GitCommandRunner:
    """
    :return: A clone whose origin is :data:`REPOSITORY`.
    """
    clone.run(GitSubcommand.REMOTE, RemoteAction.ADD, RemoteName.ORIGIN, REPOSITORY.url)
    return clone


# %% the Actions usage row


def test_no_workflow_is_near_a_ceiling_where_the_budget_sets_none(
    clone_of_repository: GitCommandRunner, monkeypatch: pytest.MonkeyPatch
):
    """
    A budget without daily ceilings has nothing to compare the runs with, so no run is
    read and nothing is flagged.
    """
    monkeypatch.setattr(ActionsBudget, "load", ActionsBudget)
    github = RecordedGitHubClient()

    report = ActionsUsageCheck(github=github).run(
        project_root=clone_of_repository.working_directory
    )

    assert (report, github.reads) == (
        StepReport(line=ActionsUsageLine.WITHIN_BUDGET),
        [],
    )


@pytest.mark.parametrize(
    ("runs", "flagged"), [(1, False), (8, True), (10, True)], ids=str
)
def test_each_workflow_near_a_ceiling_has_a_line_of_its_own(
    clone_of_repository: GitCommandRunner,
    monkeypatch: pytest.MonkeyPatch,
    runs: int,
    flagged: bool,
):
    """
    The row lists what the usage report says of every flagged workflow, and only those.
    """
    budget = ActionsBudget(defaults=WorkflowLimits(runs_per_day=10))
    monkeypatch.setattr(ActionsBudget, "load", lambda: budget)
    github = CannedResponseClient(runs_by_workflow={"tests.yml": runs, "docs.yml": 1})

    report = ActionsUsageCheck(github=github).run(
        project_root=clone_of_repository.working_directory
    )

    usage = UsageReport.measure(
        client=github, repository=REPOSITORY, budget=budget, now=datetime.now(UTC)
    ).usages[0]
    assert report == (
        StepReport(line=ActionsUsageLine.FLAGGED, details=(usage.summary(),))
        if flagged
        else StepReport(line=ActionsUsageLine.WITHIN_BUDGET)
    )


# %% the main tests row


def test_an_open_issue_says_main_s_tests_are_failing(
    clone_of_repository: GitCommandRunner,
):
    """
    The row links the issue to fix first.
    """
    recorded_issue = json.loads(
        TextFile(path=DatasetLocation.MAIN_FAILURE_OPEN_ISSUE).read()
    )
    github = RecordedGitHubClient(
        responses={
            MainFailureTracker(repository=REPOSITORY).open_issues_path: [recorded_issue]
        }
    )

    report = MainTestsCheck(github=github).run(
        project_root=clone_of_repository.working_directory
    )

    assert report == StepReport(
        line=MainTestsLine.FAILING.format(
            issue_url=Issue.from_json(data=recorded_issue).url
        )
    )


def test_no_open_issue_says_none_reports_main_s_tests_failing(
    clone_of_repository: GitCommandRunner,
):
    """
    An empty listing is an answer, told apart from one that could not be read.
    """
    github = RecordedGitHubClient(
        responses={MainFailureTracker(repository=REPOSITORY).open_issues_path: []}
    )

    report = MainTestsCheck(github=github).run(
        project_root=clone_of_repository.working_directory
    )

    assert report == StepReport(line=MainTestsLine.PASSING)


# %% what cannot be checked

CHECKS = (
    ActionsUsageCheck(github=RecordedGitHubClient()),
    MainTestsCheck(github=RecordedGitHubClient()),
)
"""
Both checks, reading a GitHub that refuses every read.
"""


@pytest.mark.parametrize("check", CHECKS, ids=lambda check: check.summary_label)
def test_a_repository_that_is_unknown_is_never_reported_as_passing(
    clone: GitCommandRunner, check: SessionStartStep
):
    """
    A clone with no origin names no repository to ask about.
    """
    (row,) = SessionStart(playbook=Playbook(components=(check,))).run(
        project_root=clone.working_directory, deadline_seconds=DEADLINE_SECONDS
    )

    with pytest.raises(GitCommandFailed) as unnamed:
        Repository.from_configured_remote(git=clone)
    assert row == SummaryRow.from_failure(
        summary_label=check.summary_label, error=unnamed.value
    )


@pytest.mark.parametrize("check", CHECKS, ids=lambda check: check.summary_label)
def test_a_refused_read_is_raised(
    clone_of_repository: GitCommandRunner,
    monkeypatch: pytest.MonkeyPatch,
    check: SessionStartStep,
):
    """
    GitHub's refusal reaches the runner, which words the row from it.
    """
    budget = ActionsBudget(defaults=WorkflowLimits(runs_per_day=10))
    monkeypatch.setattr(ActionsBudget, "load", lambda: budget)

    with pytest.raises(GitHubRequestFailed):
        check.run(project_root=clone_of_repository.working_directory)


@pytest.mark.parametrize("check", CHECKS, ids=lambda check: check.summary_label)
def test_a_remote_s_credential_never_reaches_the_row(
    clone: GitCommandRunner, monkeypatch: pytest.MonkeyPatch, check: SessionStartStep
):
    """
    The error names the remote's whole URL, and the row shows it without its token.
    """
    for variable in GitHubCredentialVariable:
        monkeypatch.delenv(variable, raising=False)
    clone.run(
        GitSubcommand.REMOTE,
        RemoteAction.ADD,
        RemoteName.ORIGIN,
        f"https://user:{TOKEN}@github.com/project",
    )

    (row,) = SessionStart(playbook=Playbook(components=(check,))).run(
        project_root=clone.working_directory, deadline_seconds=DEADLINE_SECONDS
    )

    assert row.line.startswith(NOT_CHECKED_PREFIX)
    assert "github.com/project" in row.rendered
    assert TOKEN not in row.rendered


# %% the default playbook


def test_the_checks_are_in_the_default_playbook_in_the_order_of_their_rows():
    """
    A session start reports the Actions usage, then the default branch's tests.
    """
    assert GitHubContribution in PackageContribution.installed_package_contributions()
    assert GitHubContribution.playbook_components == (
        ActionsUsageCheck(),
        MainTestsCheck(),
    )
