"""
Fixtures shared by the plan site suites: the dataset's plans built into a site.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandResult, GitCommandRunner
from basstler.git_reference import ReferenceNamespace, SymbolicReference
from basstler.git_subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.github.pull_request_state import PullRequestRecord
from basstler.github.repository import PullRequestReference
from basstler.github.states import RestPullRequestState
from basstler.github.tooling_labels import GitHubLabel
from basstler.locations import ClaudeCodeVariable
from basstler.plan_site.__main__ import RepositorySite
from basstler.plan_site.hub import NotesBranch, SiteAddress
from basstler.plan_site.phone_widget import PhoneWidgetComposer
from basstler.plan_site.recommendations import RecommendedTask
from basstler.recommender.work_task import IssueTask, OwnerStep
from basstler.shared_read import SharedRead
from basstler.shell_configuration import PersonalNotesSetting
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.site import SiteRepository, SiteSampleText
from basstler_testing.constants.stack import RemoteName
from basstler_testing.executable_stubs import ExecutableStubDirectory
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.plan_site.notes_remote import publish_notes
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .test_build_site import (
    FIRST_PLAN,
    MERGED_PULL_REQUEST,
    NOTES_REPOSITORY,
    OPEN_PULL_REQUEST,
    PLAN_REPOSITORY,
)
from basstler.text_file import TextFile

# %% reads shared in a process


@pytest.fixture(autouse=True)
def nothing_read_yet(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Leave no test the answer another one's shared read got.
    """
    monkeypatch.setattr(SharedRead, "answers", {})


# %% recorded pull request state


@pytest.fixture
def home_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    :return: A directory :meth:`Path.home` answers with on every system; setting
        ``HOME`` does not move it on Windows, which reads ``USERPROFILE``.
    """
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    return tmp_path


@pytest.fixture
def systemctl_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    :return: Where the stub ``systemctl`` first on ``PATH`` records its calls.
    """
    stubs = ExecutableStubDirectory.create(parent=tmp_path)
    stubs.install(executable_name="systemctl")
    monkeypatch.setenv("PATH", stubs.ahead_of_inherited_path())
    log = tmp_path / "systemctl.log"
    monkeypatch.setenv("STUB_SYSTEMCTL_LOG", str(log))
    return log


@pytest.fixture
def schtasks_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    :return: Where the stubs ``schtasks`` and ``powershell`` first on ``PATH`` record
        their calls, in the order they were called.
    """
    stubs = ExecutableStubDirectory.create(parent=tmp_path)
    stubs.install(executable_name="schtasks")
    stubs.install(executable_name="powershell")
    monkeypatch.setenv("PATH", stubs.ahead_of_inherited_path())
    log = tmp_path / "schtasks.log"
    monkeypatch.setenv("STUB_SCHTASKS_LOG", str(log))
    monkeypatch.setenv("STUB_POWERSHELL_LOG", str(log))
    return log


@pytest.fixture
def pull_request_source() -> RecordedPullRequestSource:
    """
    The live state of the first plan's pull requests, all but one of which exist.
    """
    return RecordedPullRequestSource(
        records={
            MERGED_PULL_REQUEST: PullRequestRecord(
                state=RestPullRequestState.CLOSED, labels=[GitHubLabel.MERGED.value]
            ),
            OPEN_PULL_REQUEST: PullRequestRecord(
                state=RestPullRequestState.OPEN, draft=True
            ),
        },
        issue_urls={
            PullRequestReference(
                repository=PLAN_REPOSITORY, number=FIRST_PLAN.tracking_issue
            ): PLAN_REPOSITORY.issue_url(number=FIRST_PLAN.tracking_issue)
        },
    )


@pytest.fixture
def dataset_remotes(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """
    A directory standing in for GitHub, where the notes repository's notes branch holds
    the dataset's plans.
    """
    remotes = tmp_path_factory.mktemp("remotes")
    publish_notes(
        remotes,
        NOTES_REPOSITORY,
        {
            path.relative_to(DatasetLocation.SITE_PLANS.value): TextFile(
                path=path
            ).read()
            for path in DatasetLocation.SITE_PLANS.value.rglob("*")
            if path.is_file()
        },
    )
    return remotes


@pytest.fixture
def dataset_notes(
    dataset_remotes: Path, tmp_path_factory: pytest.TempPathFactory
) -> NotesBranch:
    """
    The notes branch :func:`dataset_remotes` published, fetched.
    """
    return NotesBranch.fetch(
        repository=NOTES_REPOSITORY,
        branch=PersonalNotesSetting.BRANCH.default,
        remote_root=str(dataset_remotes),
        scratch=tmp_path_factory.mktemp("scratch"),
    )


@pytest.fixture
def site(
    pull_request_source: RecordedPullRequestSource, dataset_notes: NotesBranch
) -> RepositorySite:
    """
    A site over the dataset's plans directory.
    """
    return RepositorySite(
        address=SiteAddress(site_url=SiteSampleText.SITE_URL),
        pull_request_source=pull_request_source,
        notes=dataset_notes,
    )


# %% clones whose notes hold no answer


@pytest.fixture
def clone_without_origin(
    fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
) -> ForkCheckout:
    """
    Run in a clone that has no remote of the name its notes are read from by default.
    """
    monkeypatch.setenv(
        ClaudeCodeVariable.PROJECT_DIRECTORY, fork_checkout.project_root.as_posix()
    )
    fork_checkout.run_git(GitSubcommand.REMOTE, RemoteAction.REMOVE, RemoteName.ORIGIN)
    return fork_checkout


@pytest.fixture
def notes_answering_once(
    fork_checkout: ForkCheckout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> ForkCheckout:
    """
    Run in a clone whose notes remote lists its notes branch and then gives no more
    answers.
    """
    monkeypatch.setenv(
        ClaudeCodeVariable.PROJECT_DIRECTORY, fork_checkout.project_root.as_posix()
    )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        RemoteName.ORIGIN,
        f"{SymbolicReference.HEAD}:{ReferenceNamespace.BRANCHES}/{PersonalNotesSetting.BRANCH.default}",
    )
    attempt = GitCommandRunner.attempt

    def attempt_until_listed(
        runner: GitCommandRunner, *arguments: str, **options: object
    ) -> GitCommandResult:
        """
        Run the command, and move the remote away once it was listed.
        """
        result = attempt(runner, *arguments, **options)
        if RemoteSubcommand.LIST_REMOTE in arguments:
            fork_checkout.run_git(
                GitSubcommand.REMOTE,
                RemoteAction.SET_URL,
                RemoteName.ORIGIN,
                (tmp_path / "unreachable").as_uri(),
            )
        return result

    monkeypatch.setattr(GitCommandRunner, "attempt", attempt_until_listed)
    return fork_checkout


# %% published tasks


@pytest.fixture
def composer() -> PhoneWidgetComposer:
    """
    Composes the file of the site under test.
    """
    return PhoneWidgetComposer(
        address=SiteAddress(site_url=SiteSampleText.SITE_URL.value)
    )


@pytest.fixture
def issue() -> RecommendedTask:
    """
    A task with neither a page on the site nor a command.
    """
    return RecommendedTask(
        repository=SiteRepository.PROJECT.value,
        title="An issue",
        page_url=SiteRepository.PROJECT.value.issue_url(number=735),
        rank=1,
        task_source_name=IssueTask.source_name,
        kind=None,
        actionable_because="issue #735, opened by someone, is assigned to nobody",
        owner_step=OwnerStep.TAKE_ISSUE,
        starts_new_work=True,
        was_reviewed=False,
        leverage=0,
        freed_item_count=0,
        size_bucket=None,
        points=0,
        pull_request_url=None,
        action_label=None,
        command=None,
        findings=(),
        work=f"{SiteRepository.PROJECT.value}#735",
        focus_areas=(),
    )


@pytest.fixture
def plan_item(composer: PhoneWidgetComposer, issue: RecommendedTask) -> RecommendedTask:
    """
    A task whose plan item has a card on the site, and whose pull request is ready to
    merge.
    """
    return dataclasses.replace(
        issue,
        title="A plan item",
        page_url=composer.address.item_url(
            repository=SiteRepository.NOTES.value,
            plan_identifier="a-plan",
            item_identifier="an-item",
        ),
        actionable_because="pull request #491 needs you to merge it",
        owner_step=OwnerStep.MERGE,
        action_label="Resume",
        command="/plan-item-resolve a-plan an-item",
    )
