"""
Tests for the one-time personal-notes setup: its command line, the full setup, and its
care with a remote and labels it was not asked to change.

It runs in-process against a local bare notes remote, with GitHub answered from memory.
"""

from __future__ import annotations

import shutil
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from basstler.directory_tree import DirectoryTree
from basstler.exceptions import MalformedEmailAddressError
from basstler.exit_codes import PersonalNotesSetupExitCode, SetupCheckExitCode
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.client import GitHubClient, GitHubPath, GitHubResponse, GitHubWrite
from basstler.github.label import NewLabel, RepositoryLabel
from basstler.github.pull_request_record import (
    AccountField,
)
from basstler.github.repository import Repository
from basstler.github.repository_access import GitHubRepository
from basstler.github.tooling_labels import GitHubLabel
from basstler.locations import ClaudeCodeVariable, PluginLocation, ProjectLocation
from basstler.setup.locations import SetupPluginLocation, SetupPluginSkillLocation
from basstler.plugin_root import PluginRoot
from basstler.setup.exceptions import (
    CheckSetupFailedError,
    ForeignNotesRemoteError,
    NotesUnreadableError,
)
from basstler.setup.personal_notes import (
    PersonalNotesSetup,
    SetupOption,
    SetupRequest,
)
from basstler.setup.report import (
    CheckResult,
    CheckStatus,
    SetupCheckName,
    SetupReport,
)
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile
from basstler_testing.constants.environment import (
    BashStubVariable,
    CheckSetupStubVariable,
    ShellExitStatus,
)
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import (
    DatasetLocation,
    PlaybookSnippet,
    RepositoryLocation,
)
from basstler_testing.executable_stubs import (
    NEEDS_SCRIPT_AS_EXECUTABLE,
    ExecutableStubDirectory,
)
from basstler_testing.scratch_repository import (
    SCRATCH_IDENTITY,
    GitIdentity,
    ScratchRepository,
)

SCRIPTS_UNDER_TEST = (
    PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
    SetupPluginLocation.SETUP_CHECK_SCRIPT.name,
    PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name,
    PluginLocation.PERSONAL_NOTES_WRITER_SCRIPT.name,
    SetupPluginLocation.GIT_IDENTITY_SAVING_SCRIPT.name,
    PluginLocation.SESSION_START_SCRIPT.name,
    PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
)
"""
The hook scripts a full setup run drives, and what they source.
"""

CREDENTIAL_OWNER = Repository(owner="the-credential-owner", name="a-project")
"""
A repository owned by the account the credential belongs to.
"""

SOMEONE_ELSE = Repository(owner="someone-else", name="a-project")
"""
A repository owned by anybody but the credential's owner, which must be refused.
"""

# %% GitHub, answered from memory


@dataclass(kw_only=True)
class GitHubAnsweringFromMemory(GitHubClient):
    """
    A client whose account and labels live in memory, recording every label it is asked
    to create.
    """

    repository: Repository
    """
    The repository the setup reads and writes.
    """

    login: str = CREDENTIAL_OWNER.owner
    """
    The account the credential belongs to.
    """

    may_push: bool = False
    """
    Whether :attr:`login` may push to :attr:`repository`.
    """

    present_labels: set[str] = field(default_factory=set)
    """
    The labels the repository carries.
    """

    created_labels: list[GitHubWrite] = field(default_factory=list)
    """
    Every label creation sent, in order.
    """

    def get(self, *, path: str) -> Any:
        if path == self.repository.api_path:
            return {
                "default_branch": "main",
                "fork": False,
                "private": False,
                "permissions": {"push": self.may_push},
            }
        assert path == str(GitHubPath.AUTHENTICATED_USER)
        return {AccountField.LOGIN: self.login}

    def get_pages(self, *, path: str) -> list[Any]:
        return [
            [
                RepositoryLabel(name=label).to_json()
                for label in sorted(self.present_labels)
            ]
        ]

    def attempt_send(self, *, write: GitHubWrite) -> GitHubResponse:
        self.created_labels.append(write)
        self.present_labels.add(RepositoryLabel.from_json(data=write.to_json()).name)
        return GitHubResponse(body=write.to_json())

    def to_repository(self) -> GitHubRepository:
        """
        :return: The repository client the setup is handed, calling through this one.
        """
        return GitHubRepository(repository=self.repository, client=self)


# %% the scratch layout


@pytest.fixture
def setup_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository that is deliberately not set up yet: the plugin, the package
    and the project's tooling files are in place, but there is no notes branch, no notes
    remote configured and no ``CLAUDE.local.md``.

    :param scratch_repository: The initialized scratch repository and notes remote.
    :return: The same repository, ready for a setup run.
    """
    scratch_repository.install_hook_scripts(*SCRIPTS_UNDER_TEST)
    scratch_repository.install_package()
    scratch_repository.install_package_environment()
    scratch_repository.write_setup_prerequisites()
    starter_notes = PluginRoot(directory=scratch_repository.plugin_root).path_of(
        location=SetupPluginSkillLocation.STARTER_NOTES
    )
    starter_notes.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(
        PluginRoot(directory=RepositoryLocation.PLUGIN.value).path_of(
            location=SetupPluginSkillLocation.STARTER_NOTES
        ),
        starter_notes,
    )
    scratch_repository.commit_everything(message="initial commit")
    return scratch_repository


def identity_arguments(identity: GitIdentity) -> list[str]:
    """
    :param identity: The identity to record.
    :return: The options recording it.
    """
    return [SetupOption.NAME, identity.name, SetupOption.EMAIL, identity.email]


def setup_for(
    repository: ScratchRepository,
    *arguments: str,
    github: GitHubAnsweringFromMemory | None = None,
    environment: Mapping[str, str] | None = None,
) -> PersonalNotesSetup:
    """
    :param repository: A fixture-built scratch repository.
    :param arguments: The command line after ``--remote``, which names the scratch
        notes remote.
    :param github: The GitHub access the run has, none by default.
    :param environment: The environment the run has, the scratch layout's own by
        default.
    :return: A setup run against the scratch layout's plugin.
    """
    return PersonalNotesSetup(
        project_root=repository.project_root,
        environment=(
            repository.runner_environment() if environment is None else environment
        ),
        request=SetupRequest.from_arguments(
            arguments=[
                SetupOption.REMOTE,
                str(repository.notes_remote_path),
                *arguments,
            ]
        ),
        github=None if github is None else github.to_repository(),
        plugin_root=PluginRoot(directory=repository.plugin_root),
    )


def check_setup_report(repository: ScratchRepository) -> SetupReport:
    """
    :param repository: The scratch repository a setup ran in.
    :return: What check-setup.sh reports there now.
    """
    return SetupReport.from_completed_process(
        process=repository.run_hook_script(
            script_name=SetupPluginLocation.SETUP_CHECK_SCRIPT.name
        )
    )


def published_notes_commit(repository: ScratchRepository) -> str:
    """
    :param repository: A fixture-built scratch repository.
    :return: The commit the notes branch is at on the notes remote, empty if it has none.
    """
    return repository.run_git(
        RemoteSubcommand.LIST_REMOTE,
        str(repository.notes_remote_path),
        ScratchBranch.PERSONAL_NOTES,
    ).stdout


def labels_setup(
    *arguments: str, github: GitHubAnsweringFromMemory
) -> PersonalNotesSetup:
    """
    :param arguments: The command line after ``--remote``.
    :param github: The GitHub access the run has.
    :return: A setup whose GitHub-facing steps can run on their own.
    """
    return PersonalNotesSetup(
        project_root=Path(),
        environment={},
        request=SetupRequest.from_arguments(
            arguments=[SetupOption.REMOTE, CREDENTIAL_OWNER.full_name, *arguments]
        ),
        github=github.to_repository(),
        plugin_root=PluginRoot(directory=RepositoryLocation.PLUGIN.value),
    )


# %% the command line


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        [SetupOption.REMOTE, "origin", "--not-an-option"],
        [SetupOption.REMOTE, "origin", SetupOption.NAME, SCRATCH_IDENTITY.name],
        [
            SetupOption.REMOTE,
            "origin",
            SetupOption.NAME,
            SCRATCH_IDENTITY.name,
            SetupOption.EMAIL,
            "not-an-email-address",
        ],
    ],
    ids=["no remote", "unknown option", "name without email", "malformed email"],
)
def test_refuses_an_incomplete_or_unknown_command_line(arguments: list[str]):
    """
    Refuses an incomplete or unknown command line.
    """
    with pytest.raises(SystemExit) as refusal:
        SetupRequest.from_arguments(arguments=arguments)
    assert refusal.value.code == PersonalNotesSetupExitCode.USAGE


def test_explains_a_malformed_email_in_its_own_words(
    capsys: pytest.CaptureFixture[str],
):
    """
    Explains a malformed email in its own words.
    """
    malformed = "not-an-email-address"
    with pytest.raises(SystemExit):
        SetupRequest.from_arguments(
            arguments=[
                SetupOption.REMOTE,
                "origin",
                SetupOption.NAME,
                SCRATCH_IDENTITY.name,
                SetupOption.EMAIL,
                malformed,
            ]
        )
    assert (
        MalformedEmailAddressError(text=malformed).error_message()
        in capsys.readouterr().err
    )


# %% a full setup


def test_completes_a_full_setup(setup_repository: ScratchRepository):
    """
    Completes a full setup.
    """
    exit_code = setup_for(setup_repository, *identity_arguments(SCRATCH_IDENTITY)).run()

    assert exit_code is PersonalNotesSetupExitCode.SUCCESS
    assert check_setup_report(setup_repository).exit_code == exit_code


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_runs_every_hook_script_in_the_bash_claude_code_is_configured_with(
    setup_repository: ScratchRepository, tmp_path: Path
):
    """
    Runs every hook script in the bash claude code is configured with.
    """
    stubs = ExecutableStubDirectory.create(parent=tmp_path)
    stubs.install(executable_name="bash")
    call_log = tmp_path / "bash-calls.log"
    setup = setup_for(
        setup_repository,
        environment=setup_repository.runner_environment(
            **{
                ClaudeCodeVariable.GIT_BASH_PATH: str(stubs.path / "bash"),
                BashStubVariable.CALL_LOG: str(call_log),
            }
        ),
    )
    setup.run()

    assert TextFile(path=call_log).read().splitlines() == [
        str(setup.plugin_root.path_of(location=script))
        for script in (
            SetupPluginLocation.SETUP_CHECK_SCRIPT,
            PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT,
            PluginLocation.SESSION_START_SCRIPT,
            SetupPluginLocation.SETUP_CHECK_SCRIPT,
        )
    ]


def test_points_the_notes_remote_at_the_one_it_was_given(
    setup_repository: ScratchRepository,
):
    """
    Points the notes remote at the one it was given.
    """
    setup_for(setup_repository, *identity_arguments(SCRATCH_IDENTITY)).run()

    configured = setup_repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitOption.GET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )
    assert configured.stdout.strip() == str(setup_repository.notes_remote_path)


def test_leaves_a_new_notes_file_empty_without_starter_notes(
    setup_repository: ScratchRepository, tmp_path: Path
):
    """
    Leaves a new notes file empty without starter notes.
    """
    setup_for(setup_repository, *identity_arguments(SCRATCH_IDENTITY)).run()

    checkout = setup_repository.clone_notes_branch(destination=tmp_path / "notes")
    assert (checkout / ProjectLocation.PERSONAL_NOTES_DOCUMENT).read_text(
        encoding="utf-8"
    ) == ""


def test_seeds_a_new_notes_file_from_the_starter_notes_when_asked(
    setup_repository: ScratchRepository, tmp_path: Path
):
    """
    Seeds a new notes file from the starter notes when asked.
    """
    setup_for(
        setup_repository,
        *identity_arguments(SCRATCH_IDENTITY),
        SetupOption.STARTER_NOTES,
    ).run()

    checkout = setup_repository.clone_notes_branch(destination=tmp_path / "notes")
    assert (checkout / ProjectLocation.PERSONAL_NOTES_DOCUMENT).read_text(
        encoding="utf-8"
    ) == PluginRoot(directory=RepositoryLocation.PLUGIN.value).path_of(
        location=SetupPluginSkillLocation.STARTER_NOTES
    ).read_text(encoding="utf-8")


def test_never_seeds_over_notes_that_already_exist(
    setup_repository: ScratchRepository, tmp_path: Path
):
    """
    Never seeds over notes that already exist.
    """
    setup_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "my own notes\n"}
    )

    setup_for(
        setup_repository,
        *identity_arguments(SCRATCH_IDENTITY),
        SetupOption.STARTER_NOTES,
    ).run()

    checkout = setup_repository.clone_notes_branch(destination=tmp_path / "notes")
    assert (checkout / ProjectLocation.PERSONAL_NOTES_DOCUMENT).read_text(
        encoding="utf-8"
    ) == "my own notes\n"


def test_a_second_run_changes_nothing(setup_repository: ScratchRepository):
    """
    A second run changes nothing.
    """
    arguments = (*identity_arguments(SCRATCH_IDENTITY), SetupOption.STARTER_NOTES)
    setup_for(setup_repository, *arguments).run()
    commit_after_first_run = published_notes_commit(setup_repository)

    exit_code = setup_for(setup_repository, *arguments).run()

    assert exit_code is PersonalNotesSetupExitCode.SUCCESS
    assert published_notes_commit(setup_repository) == commit_after_first_run


# %% the git identity every clone authors as


def test_records_the_git_identity_it_is_given(
    setup_repository: ScratchRepository, tmp_path: Path
):
    """
    Records the git identity it is given.
    """
    setup_for(setup_repository, *identity_arguments(SCRATCH_IDENTITY)).run()

    checkout = setup_repository.clone_notes_branch(destination=tmp_path / "notes")
    recorded = GitIdentity.from_git_config_file(
        path=checkout / ProjectLocation.GIT_IDENTITY
    )
    assert recorded == SCRATCH_IDENTITY


def test_finishes_everything_else_when_given_no_identity(
    setup_repository: ScratchRepository,
):
    """
    Finishes everything else when given no identity.
    """
    exit_code = setup_for(setup_repository).run()

    assert exit_code is PersonalNotesSetupExitCode.SETUP_INCOMPLETE
    report = check_setup_report(setup_repository)
    assert report.results[SetupCheckName.GIT_IDENTITY].status is CheckStatus.NEEDS_SETUP
    assert report.results[SetupCheckName.NOTES_FILE].status is CheckStatus.OK


# %% a check-setup.sh run that fails


def test_stops_with_check_setup_failed_when_check_setup_sh_reports_nothing(
    setup_repository: ScratchRepository,
):
    """
    Stops with check setup failed when check setup sh reports nothing.
    """
    standard_error = "check-setup.sh: a-missing-command: command not found"
    status = ShellExitStatus.COMMAND_NOT_FOUND
    setup = setup_for(
        setup_repository,
        environment=setup_repository.runner_environment(
            **{
                CheckSetupStubVariable.ERROR: standard_error,
                CheckSetupStubVariable.STATUS: str(status),
            }
        ),
    )
    shutil.copy(
        DatasetLocation.FAILING_CHECK_SETUP_STUB,
        setup.plugin_root.path_of(location=SetupPluginLocation.SETUP_CHECK_SCRIPT),
    )

    with pytest.raises(CheckSetupFailedError) as refusal:
        setup.run()

    assert refusal.value.exit_code is PersonalNotesSetupExitCode.CHECK_SETUP_FAILED
    assert refusal.value.status == status
    assert refusal.value.standard_error == f"{standard_error}\n"


def test_a_failed_first_check_leaves_the_clone_s_git_config_unchanged(
    setup_repository: ScratchRepository,
):
    """
    The first check runs before any write, so a run it stops leaves nothing to undo.
    """
    setup = setup_for(
        setup_repository,
        environment=setup_repository.runner_environment(
            **{
                CheckSetupStubVariable.ERROR: "check-setup.sh: failed",
                CheckSetupStubVariable.STATUS: str(ShellExitStatus.COMMAND_NOT_FOUND),
            }
        ),
    )
    shutil.copy(
        DatasetLocation.FAILING_CHECK_SETUP_STUB,
        setup.plugin_root.path_of(location=SetupPluginLocation.SETUP_CHECK_SCRIPT),
    )

    with pytest.raises(CheckSetupFailedError):
        setup.run()

    unset = setup_repository.run_git_allowing_failure(
        GitSubcommand.CONFIGURATION,
        GitOption.GET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )
    assert unset.returncode != 0


# %% notes the first check cannot read


def test_a_remote_that_cannot_be_reached_is_not_said_to_hold_the_notes(
    setup_repository: ScratchRepository, caplog: pytest.LogCaptureFixture
):
    """
    The run stops with the first check's own words, before anything is written.
    """
    DirectoryTree(root=setup_repository.notes_remote_path).remove()

    with pytest.raises(NotesUnreadableError) as stopped:
        setup_for(
            setup_repository,
            *identity_arguments(SCRATCH_IDENTITY),
            SetupOption.STARTER_NOTES,
        ).run()

    setup_repository.resolve_notes_remote_to()
    checked = check_setup_report(setup_repository).results
    assert stopped.value.exit_code is PersonalNotesSetupExitCode.NOTES_UNREADABLE
    assert stopped.value.unread == {
        check_name: checked[check_name]
        for check_name in (SetupCheckName.NOTES_BRANCH, SetupCheckName.NOTES_FILE)
    }
    assert checked[SetupCheckName.NOTES_BRANCH].detail in stopped.value.error_message()
    assert "already exists" not in caplog.text


def test_a_run_stopped_by_unread_notes_leaves_the_clone_s_git_config_unchanged(
    setup_repository: ScratchRepository,
):
    """
    There is nothing to undo.
    """
    DirectoryTree(root=setup_repository.notes_remote_path).remove()

    with pytest.raises(NotesUnreadableError):
        setup_for(setup_repository).run()

    unset = setup_repository.run_git_allowing_failure(
        GitSubcommand.CONFIGURATION,
        GitOption.GET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )
    assert unset.returncode != 0


@pytest.mark.parametrize(
    ("arguments", "is_needed"),
    [((SetupOption.STARTER_NOTES,), True), ((), False)],
    ids=["starter-notes", "no-starter-notes"],
)
@pytest.mark.parametrize(
    ("status", "is_known"),
    [
        (CheckStatus.OK, True),
        (CheckStatus.NEEDS_SETUP, True),
        (CheckStatus.UNVERIFIED, False),
    ],
)
def test_the_notes_file_has_to_be_read_only_where_it_would_be_seeded(
    setup_repository: ScratchRepository,
    arguments: tuple[str, ...],
    is_needed: bool,
    status: CheckStatus,
    is_known: bool,
):
    """
    A run that seeds no notes file does not stop at one that could not be read.
    """
    notes_file = CheckResult(status=status, detail="why")
    report = SetupReport(
        exit_code=SetupCheckExitCode.SETUP_INCOMPLETE,
        results={
            SetupCheckName.NOTES_BRANCH: CheckResult(
                status=CheckStatus.OK, detail="found"
            ),
            SetupCheckName.NOTES_FILE: notes_file,
        },
        repository_results=[],
    )

    unread = setup_for(setup_repository, *arguments).unread_notes(initial_report=report)

    stops = is_needed and not is_known
    assert unread == ({SetupCheckName.NOTES_FILE: notes_file} if stops else {})


# %% a project that leaves the checks of the notes out


@pytest.fixture
def repository_without_notes_checks(
    setup_repository: ScratchRepository,
) -> ScratchRepository:
    """
    :param setup_repository: A repository that is not set up yet.
    :return: The same repository, whose playbook holds no check of the notes branch or
        the notes file.
    """
    shutil.copytree(
        PlaybookSnippet.SETUP_CHECK_WITHOUT_NOTES,
        setup_repository.project_root,
        dirs_exist_ok=True,
    )
    return setup_repository


def test_a_project_without_the_checks_still_gets_its_notes(
    repository_without_notes_checks: ScratchRepository, tmp_path: Path
):
    """
    Where no remote has the notes branch, it is created and seeded.
    """
    exit_code = setup_for(
        repository_without_notes_checks,
        *identity_arguments(SCRATCH_IDENTITY),
        SetupOption.STARTER_NOTES,
    ).run()

    checkout = repository_without_notes_checks.clone_notes_branch(
        destination=tmp_path / "notes"
    )
    assert exit_code is PersonalNotesSetupExitCode.SUCCESS
    assert (
        TextFile(path=checkout / ProjectLocation.PERSONAL_NOTES_DOCUMENT).read()
        == TextFile(
            path=PluginRoot(directory=RepositoryLocation.PLUGIN.value).path_of(
                location=SetupPluginSkillLocation.STARTER_NOTES
            )
        ).read()
    )


def test_a_project_without_the_checks_keeps_the_notes_it_has(
    repository_without_notes_checks: ScratchRepository, tmp_path: Path
):
    """
    A notes branch that is there is neither created again nor seeded.
    """
    repository_without_notes_checks.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "my own notes\n"}
    )

    exit_code = setup_for(
        repository_without_notes_checks,
        *identity_arguments(SCRATCH_IDENTITY),
        SetupOption.STARTER_NOTES,
    ).run()

    checkout = repository_without_notes_checks.clone_notes_branch(
        destination=tmp_path / "notes"
    )
    assert exit_code is PersonalNotesSetupExitCode.SUCCESS
    assert (
        TextFile(path=checkout / ProjectLocation.PERSONAL_NOTES_DOCUMENT).read()
        == "my own notes\n"
    )


def test_a_colleague_joins_shared_notes_in_a_project_without_the_checks(
    repository_without_notes_checks: ScratchRepository,
):
    """
    The notes branch counts as there although the project's checks do not say so.
    """
    repository_without_notes_checks.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "shared notes\n"}
    )
    shared_commit = published_notes_commit(repository_without_notes_checks)

    exit_code = setup_for(
        repository_without_notes_checks,
        github=GitHubAnsweringFromMemory(repository=SOMEONE_ELSE, may_push=True),
    ).run()

    assert exit_code is PersonalNotesSetupExitCode.SETUP_INCOMPLETE
    assert published_notes_commit(repository_without_notes_checks) == shared_commit


def test_an_unreachable_remote_stops_a_project_without_the_checks(
    repository_without_notes_checks: ScratchRepository,
):
    """
    Both parts of the notes are named, and nothing is written.
    """
    DirectoryTree(root=repository_without_notes_checks.notes_remote_path).remove()

    with pytest.raises(NotesUnreadableError) as stopped:
        setup_for(repository_without_notes_checks, SetupOption.STARTER_NOTES).run()

    unset = repository_without_notes_checks.run_git_allowing_failure(
        GitSubcommand.CONFIGURATION,
        GitOption.GET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )
    assert {
        check_name: result.status for check_name, result in stopped.value.unread.items()
    } == {
        SetupCheckName.NOTES_BRANCH: CheckStatus.UNVERIFIED,
        SetupCheckName.NOTES_FILE: CheckStatus.UNVERIFIED,
    }
    assert unset.returncode != 0


# %% the remote's owner


def test_refuses_a_remote_someone_else_owns_before_writing_anything(
    setup_repository: ScratchRepository,
):
    """
    Refuses a remote someone else owns before writing anything.
    """
    github = GitHubAnsweringFromMemory(repository=SOMEONE_ELSE)

    with pytest.raises(ForeignNotesRemoteError) as refusal:
        setup_for(
            setup_repository, *identity_arguments(SCRATCH_IDENTITY), github=github
        ).run()

    assert refusal.value.repository == SOMEONE_ELSE
    assert refusal.value.login == github.login
    unset = setup_repository.run_git_allowing_failure(
        GitSubcommand.CONFIGURATION,
        GitOption.GET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )
    assert unset.returncode != 0
    assert published_notes_commit(setup_repository) == ""


def test_accepts_a_remote_whose_owner_differs_only_in_case(
    setup_repository: ScratchRepository,
):
    """
    Accepts a remote whose owner differs only in case.
    """
    github = GitHubAnsweringFromMemory(
        repository=CREDENTIAL_OWNER, login=CREDENTIAL_OWNER.owner.upper()
    )

    setup_for(setup_repository, github=github).verify_notes_remote_access(
        initial_report=check_setup_report(setup_repository)
    )


# %% joining a notes branch colleagues share


def test_a_colleague_who_may_push_joins_the_notes_branch_already_there(
    setup_repository: ScratchRepository,
):
    """
    A colleague who may push joins the notes branch already there.
    """
    setup_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "shared notes\n"}
    )
    shared_commit = published_notes_commit(setup_repository)
    setup_repository.resolve_notes_remote_to()
    github = GitHubAnsweringFromMemory(repository=SOMEONE_ELSE, may_push=True)

    setup_for(setup_repository, github=github).verify_notes_remote_access(
        initial_report=check_setup_report(setup_repository)
    )

    assert published_notes_commit(setup_repository) == shared_commit


def test_a_colleague_who_may_push_never_creates_a_notes_branch_for_the_owner(
    setup_repository: ScratchRepository,
):
    """
    A colleague who may push never creates a notes branch for the owner.
    """
    github = GitHubAnsweringFromMemory(repository=SOMEONE_ELSE, may_push=True)

    with pytest.raises(ForeignNotesRemoteError):
        setup_for(setup_repository, github=github).verify_notes_remote_access(
            initial_report=check_setup_report(setup_repository)
        )


def test_a_colleague_who_may_not_push_is_refused_even_where_notes_exist(
    setup_repository: ScratchRepository,
):
    """
    A colleague who may not push is refused even where notes exist.
    """
    setup_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "shared notes\n"}
    )
    setup_repository.resolve_notes_remote_to()
    github = GitHubAnsweringFromMemory(repository=SOMEONE_ELSE, may_push=False)

    with pytest.raises(ForeignNotesRemoteError):
        setup_for(setup_repository, github=github).verify_notes_remote_access(
            initial_report=check_setup_report(setup_repository)
        )


# %% pull request labels


def test_reports_missing_labels_without_creating_them():
    """
    Reports missing labels without creating them.
    """
    github = GitHubAnsweringFromMemory(
        repository=CREDENTIAL_OWNER, present_labels={GitHubLabel.MERGED}
    )

    labels_setup(github=github).check_labels()

    assert github.created_labels == []


def test_creates_only_the_missing_labels_when_asked():
    """
    Setup creates the labels the repository lacks, and only those.
    """
    github = GitHubAnsweringFromMemory(
        repository=CREDENTIAL_OWNER,
        present_labels=set(GitHubLabel) - {GitHubLabel.IN_REVIEW},
    )

    labels_setup(SetupOption.CREATE_LABELS, github=github).check_labels()

    assert github.created_labels == [
        NewLabel(
            repository=github.repository,
            label=RepositoryLabel(
                name=GitHubLabel.IN_REVIEW, description=GitHubLabel.IN_REVIEW.purpose
            ),
        )
    ]


def test_creates_every_label_a_fresh_repository_lacks():
    """
    Creates every label a fresh repository lacks.
    """
    github = GitHubAnsweringFromMemory(repository=CREDENTIAL_OWNER)

    labels_setup(SetupOption.CREATE_LABELS, github=github).check_labels()

    assert github.present_labels == set(GitHubLabel)
