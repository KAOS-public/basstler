"""
Tests for naming a project's upstream in the user's personal-notes ``stack.toml``, and
for check-setup.sh's row reporting it, which fails only a check made for a caller that
needs an upstream.
"""

from __future__ import annotations

import subprocess
import tomllib
from enum import StrEnum
from pathlib import Path

import pytest

import basstler.setup.steps
from basstler.git.commands import GitCommandResult, GitCommandRunner
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import RemoteSubcommand
from basstler.github.stack_configuration import StackSetting
from basstler.locations import ClaudeCodeVariable, PluginLocation, ProjectLocation
from basstler.personal_notes.access import NotesRepositoryAccess
from basstler.personal_notes.exceptions import NotesRepositoryNotReachedError
from basstler.setup.locations import SetupPluginLocation
from basstler.setup.report import CheckResult, CheckStatus, SetupCheckName, SetupReport
from basstler.setup.steps import (
    PersonalNotesWriteRefusedError,
    PersonalUpstream,
    SetupCommand,
    SetupCommandOption,
    main,
)
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.stack import RemoteName
from basstler_testing.scratch_repository import SCRATCH_IDENTITY, ScratchRepository
from basstler_testing.script_runner import PythonModuleRunner

SETUP_STEPS_MODULE = basstler.setup.steps.__name__

BASH_ENTRY_POINTS = (
    PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.value.name,
    PluginLocation.PERSONAL_NOTES_WRITER_SCRIPT.value.name,
    SetupPluginLocation.SETUP_CHECK_SCRIPT.value.name,
)
"""
The shell scripts the step drives and the check runs as.
"""


class UpstreamSample(StrEnum):
    """
    The repositories and settings these tests write.
    """

    UPSTREAM = "an-upstream-owner/a-project"
    """
    The upstream a user names.
    """

    PREVIOUS_UPSTREAM = "an-old-upstream/a-project"
    """
    An upstream named before, which a new one replaces.
    """

    MALFORMED = "no-owner-part"
    """
    A value that names no repository.
    """

    OTHER_SETTING = 'upstream_remote = "mine"\n'
    """
    A personal setting the step has no business touching.
    """


REQUIRE_UPSTREAM = "--require-upstream"
"""
What a caller needing an upstream passes check-setup.sh.
"""


@pytest.fixture
def upstream_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository with the scripts this step drives and a published notes branch
    naming no upstream.

    :param scratch_repository: The initialized scratch repository and notes remote.
    :return: The same repository.
    """
    scratch_repository.install_hook_scripts(*BASH_ENTRY_POINTS)
    scratch_repository.install_package()
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "notes\n"}
    )
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


def configure_upstream(
    repository: ScratchRepository, upstream: str
) -> subprocess.CompletedProcess[str]:
    """
    Run the step naming *upstream*.

    :param repository: A fixture-built scratch repository.
    :param upstream: The ``owner/name`` to name.
    :return: The finished subprocess.
    """
    return PythonModuleRunner(
        project_root=repository.project_root, module_name=SETUP_STEPS_MODULE
    ).run(
        SetupCommand.CONFIGURE_UPSTREAM,
        SetupCommandOption.REPOSITORY,
        upstream,
    )


def published_stack_settings(
    repository: ScratchRepository, tmp_path: Path
) -> dict[str, str]:
    """
    Read the personal ``stack.toml`` as it is on the notes branch.

    :param repository: A fixture-built scratch repository.
    :param tmp_path: Somewhere to check the notes branch out into.
    :return: The parsed settings.
    """
    checkout = repository.clone_notes_branch(destination=tmp_path / "published")
    return tomllib.loads(
        (checkout / ProjectLocation.PERSONAL_STACK_CONFIGURATION).read_text(
            encoding="utf-8"
        )
    )


def upstream_row(
    repository: ScratchRepository,
    *arguments: str,
    row: SetupCheckName = SetupCheckName.STACK_UPSTREAM,
) -> CheckResult:
    """
    Run check-setup.sh and pick out one row.

    :param repository: A fixture-built scratch repository.
    :param arguments: Arguments to pass the check.
    :param row: The row to pick out, the upstream's by default.
    :return: What the check reported for that row.
    """
    finished = repository.run_hook_script(
        *arguments, script_name=SetupPluginLocation.SETUP_CHECK_SCRIPT.value.name
    )
    return SetupReport.from_completed_process(process=finished).results[row]


# %% the step


def test_the_upstream_is_saved_to_the_personal_stack_file(
    upstream_repository: ScratchRepository, tmp_path: Path
):
    """The upstream is saved to the personal stack file."""
    finished = configure_upstream(upstream_repository, UpstreamSample.UPSTREAM)

    assert finished.returncode == 0, finished.stderr
    assert published_stack_settings(upstream_repository, tmp_path) == {
        StackSetting.UPSTREAM_REPOSITORY: UpstreamSample.UPSTREAM
    }


def test_naming_an_upstream_again_replaces_it_and_keeps_every_other_setting(
    upstream_repository: ScratchRepository, tmp_path: Path
):
    """Naming an upstream again replaces it and keeps every other setting."""
    upstream_repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_STACK_CONFIGURATION,
        content=f'{StackSetting.UPSTREAM_REPOSITORY} = "{UpstreamSample.PREVIOUS_UPSTREAM}"\n'
        f"{UpstreamSample.OTHER_SETTING}",
    )

    finished = configure_upstream(upstream_repository, UpstreamSample.UPSTREAM)

    assert finished.returncode == 0, finished.stderr
    settings = published_stack_settings(upstream_repository, tmp_path)
    assert settings[StackSetting.UPSTREAM_REPOSITORY] == UpstreamSample.UPSTREAM
    assert settings[StackSetting.UPSTREAM_REMOTE] == "mine"


@pytest.mark.usefixtures("session_in_another_project")
def test_the_personal_stack_file_is_read_from_the_project_the_step_runs_for(
    notes_repository: ScratchRepository,
):
    """
    The earlier settings are the ones on the notes branch of the project given,
    whichever project the session runs in.
    """
    notes_repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_STACK_CONFIGURATION,
        content=UpstreamSample.OTHER_SETTING,
    )

    existing = PersonalUpstream.existing(project_root=notes_repository.project_root)

    assert tomllib.loads(existing) == tomllib.loads(UpstreamSample.OTHER_SETTING)


def test_naming_an_upstream_stops_when_the_earlier_settings_cannot_be_read(
    upstream_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    Settings that cannot be read are not taken for none, which would write a file
    without them.
    """
    unreadable = upstream_repository.project_root / "gone.git"
    upstream_repository.resolve_notes_remote_to(remote=unreadable)
    monkeypatch.setenv(
        ClaudeCodeVariable.PROJECT_DIRECTORY,
        upstream_repository.project_root.as_posix(),
    )

    status = main(
        [
            SetupCommand.CONFIGURE_UPSTREAM,
            SetupCommandOption.REPOSITORY,
            UpstreamSample.UPSTREAM,
        ]
    )

    refusal = PersonalNotesWriteRefusedError(
        detail=f"{NotesRepositoryNotReachedError(remote=str(unreadable))}"
    )
    assert (status, capsys.readouterr().err) == (1, f"{refusal}\n")


def test_the_earlier_settings_are_read_only_where_the_new_ones_are_saved(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    The notes repository gives no answer once, while the current branch's own remote
    has a notes branch without the settings.
    """
    notes_repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_STACK_CONFIGURATION,
        content=UpstreamSample.OTHER_SETTING,
    )
    notes_repository.publish_origin_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "notes\n"}
    )
    notes_repository.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        GitOption.SET_UPSTREAM,
        RemoteName.ORIGIN,
        ScratchBranch.WORK,
    )
    attempt = GitCommandRunner.attempt
    unanswered = [str(notes_repository.notes_remote_path)]

    def fail_once(runner: GitCommandRunner, *arguments: str, **options):
        """
        Fail the first command asking the notes repository, and run every other.
        """
        if not set(unanswered) & set(arguments):
            return attempt(runner, *arguments, **options)
        unanswered.clear()
        return GitCommandResult(
            arguments=arguments, exit_status=128, output="", error_output=""
        )

    monkeypatch.setattr(GitCommandRunner, "attempt", fail_once)

    with pytest.raises(PersonalNotesWriteRefusedError):
        PersonalUpstream.existing(project_root=notes_repository.project_root)


def test_settings_that_cannot_be_read_say_how_a_session_reaches_them(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    A cloud session is told how to attach the notes repository, as a save tells it.
    """
    notes_repository.resolve_notes_remote_to(
        remote=notes_repository.project_root / "gone.git"
    )
    advice = "attach the notes repository"
    monkeypatch.setattr(
        NotesRepositoryAccess, "missing_in_this_session", lambda **keywords: advice
    )

    with pytest.raises(PersonalNotesWriteRefusedError) as raised:
        PersonalUpstream.existing(project_root=notes_repository.project_root)

    assert raised.value.detail == advice


def test_a_value_naming_no_repository_is_refused_and_nothing_is_saved(
    upstream_repository: ScratchRepository, tmp_path: Path
):
    """A value naming no repository is refused and nothing is saved."""
    finished = configure_upstream(upstream_repository, UpstreamSample.MALFORMED)

    assert finished.returncode != 0
    checkout = upstream_repository.clone_notes_branch(
        destination=tmp_path / "published"
    )
    assert not (checkout / ProjectLocation.PERSONAL_STACK_CONFIGURATION).exists()


# %% the check


def test_an_unnamed_upstream_is_context_for_a_check_that_does_not_need_one(
    upstream_repository: ScratchRepository,
):
    """
    Most projects have no upstream, so its absence never fails a session's setup check.
    """
    result = upstream_row(upstream_repository)

    assert result.status == CheckStatus.INFORMATIONAL


def test_an_unnamed_upstream_needs_setup_for_a_check_that_needs_one(
    upstream_repository: ScratchRepository,
):
    """An unnamed upstream needs setup for a check that needs one."""
    result = upstream_row(upstream_repository, REQUIRE_UPSTREAM)

    assert result.status == CheckStatus.NEEDS_SETUP
    assert SetupCommand.CONFIGURE_UPSTREAM in result.detail


def test_an_upstream_the_step_saved_passes_the_check(
    upstream_repository: ScratchRepository,
):
    """An upstream the step saved passes the check."""
    configure_upstream(upstream_repository, UpstreamSample.UPSTREAM)

    result = upstream_row(upstream_repository, REQUIRE_UPSTREAM)

    assert result.status == CheckStatus.OK
    assert (ProjectLocation.PERSONAL_STACK_CONFIGURATION).as_posix() in result.detail


def test_an_upstream_the_project_commits_passes_the_check(
    upstream_repository: ScratchRepository,
):
    """An upstream the project commits passes the check."""
    upstream_repository.write(
        relative_path=ProjectLocation.PROJECT_STACK_CONFIGURATION,
        content=f'{StackSetting.UPSTREAM_REPOSITORY} = "{UpstreamSample.UPSTREAM}"\n',
    )

    result = upstream_row(upstream_repository, REQUIRE_UPSTREAM)

    assert result.status == CheckStatus.OK
    assert (ProjectLocation.PROJECT_STACK_CONFIGURATION).as_posix() in result.detail


# %% the Action


def install_action(repository: ScratchRepository, branch_or_tag: str) -> None:
    """
    Run the step installing the Action at *branch_or_tag*.

    :param repository: A fixture-built scratch repository.
    :param branch_or_tag: The basstler branch or tag it runs.
    """
    finished = PythonModuleRunner(
        project_root=repository.project_root, module_name=SETUP_STEPS_MODULE
    ).run(
        SetupCommand.INSTALL_UPSTREAM_REVIEWS_ACTION,
        SetupCommandOption.BRANCH_OR_TAG,
        branch_or_tag,
    )
    assert finished.returncode == 0, finished.stderr


def plugin_release(detail: str) -> str:
    """:return: The release a row's install command names."""
    return detail.split(f"{SetupCommandOption.BRANCH_OR_TAG} ")[1].split()[0]


def test_the_action_is_not_checked_without_an_upstream(
    upstream_repository: ScratchRepository,
):
    """The action is not checked without an upstream."""
    result = upstream_row(
        upstream_repository, row=SetupCheckName.UPSTREAM_REVIEWS_ACTION
    )

    assert result.status == CheckStatus.INFORMATIONAL


def test_an_action_not_installed_is_context_naming_the_step(
    upstream_repository: ScratchRepository,
):
    """An action not installed is context naming the step."""
    configure_upstream(upstream_repository, UpstreamSample.UPSTREAM)

    result = upstream_row(
        upstream_repository, row=SetupCheckName.UPSTREAM_REVIEWS_ACTION
    )

    assert result.status == CheckStatus.INFORMATIONAL
    assert SetupCommand.INSTALL_UPSTREAM_REVIEWS_ACTION in result.detail


def test_an_action_the_step_installed_passes_the_check(
    upstream_repository: ScratchRepository,
):
    """An action the step installed passes the check."""
    configure_upstream(upstream_repository, UpstreamSample.UPSTREAM)
    uninstalled = upstream_row(
        upstream_repository, row=SetupCheckName.UPSTREAM_REVIEWS_ACTION
    )
    install_action(upstream_repository, plugin_release(uninstalled.detail))

    result = upstream_row(
        upstream_repository,
        REQUIRE_UPSTREAM,
        row=SetupCheckName.UPSTREAM_REVIEWS_ACTION,
    )

    assert result.status == CheckStatus.OK


def test_an_action_at_another_release_needs_setup(
    upstream_repository: ScratchRepository,
):
    """An action at another release needs setup."""
    configure_upstream(upstream_repository, UpstreamSample.UPSTREAM)
    install_action(upstream_repository, "v0.0.1")

    result = upstream_row(
        upstream_repository, row=SetupCheckName.UPSTREAM_REVIEWS_ACTION
    )

    assert result.status == CheckStatus.NEEDS_SETUP
    assert "v0.0.1" in result.detail


def test_the_recorded_identity_is_read_after_the_action_check_fetched_its_branch(
    upstream_repository: ScratchRepository,
):
    """The recorded identity is read after the action check fetched its branch."""
    upstream_repository.update_notes_branch_file(
        relative_path=ProjectLocation.GIT_IDENTITY,
        content=SCRATCH_IDENTITY.to_git_config_file(),
    )
    configure_upstream(upstream_repository, UpstreamSample.UPSTREAM)
    install_action(upstream_repository, "v0.0.1")

    result = upstream_row(upstream_repository, row=SetupCheckName.GIT_IDENTITY)

    assert result.status == CheckStatus.OK
