"""
Tests for :mod:`basstler.orchestration.mode_setting`: the orchestration mode a
repository sets on its notes branch, and the mode a command runs in.
"""

from __future__ import annotations

import json

from enum import Enum, StrEnum
from pathlib import Path, PurePosixPath

import pydantic
import pytest

from basstler.github.client import GitHubPath
from basstler.github.pull_request_record import AccountField
from basstler.github.repository import Repository
from basstler.environment import EnvironmentFlag
from basstler.locations import ClaudeCodeVariable, ProjectLocation
from basstler.orchestration import command_line
from basstler.orchestration.command_line import (
    DelegationOptions,
    OrchestrationExitCode,
    print_delegation,
    set_mode,
    show_mode,
)
from basstler.orchestration.delegation import (
    Delegation,
)
from basstler.orchestration.mode import OrchestrationMode
from basstler.orchestration.exceptions import (
    ModeChangeRefusal,
    ModeLooserThanSetting,
    ModeReservedToOwner,
)
from basstler.orchestration.mode_setting import (
    ModeSettingNotice,
    OrchestrationModeSetting,
    OrchestrationModeStore,
)
from basstler.personal_notes.branch import (
    NotesBranchWriter,
    NotesEdit,
    NotesWriteOutcome,
)

from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.github.path_answering_client import PathAnsweringClient
from basstler_testing.scratch_repository import ScratchRepository
from .test_delegation import ORCHESTRATOR


class NamedRepository(Enum):
    """
    The repositories the tests set modes for and keep notes on.
    """

    PROJECT = Repository.parse(text="an-owner/a-project")
    """
    The repository the scratch clone's ``origin`` names.
    """

    OTHER_PROJECT = Repository.parse(text="an-owner/another-project")
    """
    Another repository sharing the notes branch.
    """

    NOTES = Repository.parse(text="an-owner/notes")
    """
    The repository holding the notes branch.
    """


class OtherAccount(StrEnum):
    """
    The logins of the accounts that do not own the notes repository.
    """

    COLLEAGUE = "a-colleague"
    """
    Someone who shares :attr:`NamedRepository.NOTES` without owning it.
    """


def modes_reserved_to_owner() -> list[OrchestrationMode]:
    """
    :return: The modes only the notes repository's owner may set.
    """
    return [mode for mode in OrchestrationMode if mode.is_reserved_to_owner]


def work_as(
    monkeypatch: pytest.MonkeyPatch,
    login: str | None,
    administers_notes: bool = False,
) -> None:
    """
    Make the commands run as the GitHub account *login*, or as one GitHub does not name.

    :param monkeypatch: Replaces the client the commands ask GitHub with.
    :param login: The account's login, ``None`` when GitHub refuses to say.
    :param administers_notes: Whether GitHub reports the account as an admin of
        :attr:`NamedRepository.NOTES`.
    """
    answers = (
        {}
        if login is None
        else {str(GitHubPath.AUTHENTICATED_USER): {AccountField.LOGIN.value: login}}
    )
    if administers_notes:
        answers[NamedRepository.NOTES.value.api_path] = json.loads(
            TextFile(path=DatasetLocation.ADMINISTERED_REPOSITORY_RESOURCE).read()
        )
    monkeypatch.setattr(
        command_line, "GitHubRestClient", lambda: PathAnsweringClient(answers=answers)
    )


# %% the repositories


@pytest.fixture
def project(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: A scratch repository of :attr:`NamedRepository.PROJECT`, entered, whose
        notes are on :attr:`NamedRepository.NOTES`, worked on by its owner outside a
        cloud session.
    """
    monkeypatch.delenv(ClaudeCodeVariable.REMOTE, raising=False)
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.resolve_notes_remote_to()
    scratch_repository.serve_notes_remote_as(
        clone_url=NamedRepository.NOTES.value.clone_url
    )
    scratch_repository.serve_origin_as(
        clone_url=NamedRepository.PROJECT.value.clone_url
    )
    monkeypatch.chdir(scratch_repository.project_root)
    work_as(monkeypatch, NamedRepository.NOTES.value.owner)
    return scratch_repository


def publish_notes_without_mode(project: ScratchRepository) -> None:
    """
    Push a notes branch that holds the repository's rules and no mode setting.
    """
    project.publish_notes_branch(
        files={
            PurePosixPath(ProjectLocation.PLAN_RULES): TextFile(
                path=DatasetLocation.REPOSITORY_RULES
            ).read()
        }
    )


def publish_mode(
    project: ScratchRepository,
    mode: OrchestrationMode,
    repository: Repository = NamedRepository.PROJECT.value,
) -> None:
    """
    Push a notes branch whose mode setting puts *repository*, and only it, in *mode*.
    """
    project.publish_notes_branch(
        files={
            OrchestrationModeStore.document_path: OrchestrationModeSetting(
                modes={repository: mode}
            ).render()
        }
    )


def published_setting(project: ScratchRepository) -> OrchestrationModeSetting:
    """
    :return: The mode setting the notes remote carries now.
    """
    return OrchestrationModeSetting.from_yaml(
        text=project.published_file(path=OrchestrationModeStore.document_path) or ""
    )


def delegation_printed(capsys: pytest.CaptureFixture[str]) -> str:
    """
    :return: The delegation a command printed.
    """
    return capsys.readouterr().out.strip()


def delegation_text(mode: OrchestrationMode) -> str:
    """
    :return: The delegation to the orchestrator in *mode*, as printed.
    """
    return Delegation(orchestrator=ORCHESTRATOR, mode=mode).system_prompt_text.strip()


# %% setting and showing the mode


@pytest.mark.parametrize("mode", list(OrchestrationMode), ids=str)
def test_a_set_mode_is_pushed_to_the_notes_branch(
    project: ScratchRepository, mode: OrchestrationMode
):
    """
    ``set-mode`` writes the mode to the repository's notes branch.
    """
    publish_notes_without_mode(project)

    status = set_mode(mode)

    assert (status, published_setting(project)) == (
        OrchestrationExitCode.SUCCESS,
        OrchestrationModeSetting(modes={NamedRepository.PROJECT.value: mode}),
    )


def test_setting_a_mode_keeps_another_repository_s(project: ScratchRepository):
    """
    ``set-mode`` changes only the repository it is given.
    """
    publish_mode(
        project, OrchestrationMode.AUTONOMOUS, NamedRepository.OTHER_PROJECT.value
    )

    set_mode(OrchestrationMode.SEMI_AUTONOMOUS, NamedRepository.PROJECT.value)

    assert published_setting(project) == OrchestrationModeSetting(
        modes={
            NamedRepository.OTHER_PROJECT.value: OrchestrationMode.AUTONOMOUS,
            NamedRepository.PROJECT.value: OrchestrationMode.SEMI_AUTONOMOUS,
        }
    )


def test_setting_a_mode_keeps_what_another_session_set_meanwhile(
    project: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    Another session may change another repository's mode after this one read the setting
    and before it writes.
    """
    publish_mode(
        project, OrchestrationMode.AUTONOMOUS, NamedRepository.OTHER_PROJECT.value
    )
    changed_meanwhile = OrchestrationModeSetting(
        modes={NamedRepository.OTHER_PROJECT.value: OrchestrationMode.PRODUCTION}
    )
    write = NotesBranchWriter.write

    def write_after_the_other_session(
        writer: NotesBranchWriter, *, edit: NotesEdit, message: str
    ) -> NotesWriteOutcome:
        """
        :return: What the write did, made once the other session has pushed its own.
        """
        project.update_notes_branch_file(
            relative_path=OrchestrationModeStore.document_path,
            content=changed_meanwhile.render(),
        )
        return write(writer, edit=edit, message=message)

    monkeypatch.setattr(NotesBranchWriter, "write", write_after_the_other_session)

    set_mode(OrchestrationMode.SEMI_AUTONOMOUS, NamedRepository.PROJECT.value)

    assert published_setting(project) == changed_meanwhile.copy_with_repository_mode(
        repository=NamedRepository.PROJECT.value, mode=OrchestrationMode.SEMI_AUTONOMOUS
    )


@pytest.mark.parametrize("mode", list(OrchestrationMode), ids=str)
def test_the_repository_s_mode_is_shown(
    project: ScratchRepository,
    mode: OrchestrationMode,
    capsys: pytest.CaptureFixture[str],
):
    """
    ``show-mode`` prints the mode the notes branch holds.
    """
    publish_mode(project, mode)

    show_mode()

    assert capsys.readouterr().out.strip() == mode


def test_the_mode_of_a_repository_given_is_shown(
    project: ScratchRepository, capsys: pytest.CaptureFixture[str]
):
    """
    ``show-mode`` prints the mode of the repository it is given, not the clone's.
    """
    publish_mode(
        project, OrchestrationMode.AUTONOMOUS, NamedRepository.OTHER_PROJECT.value
    )

    show_mode(NamedRepository.OTHER_PROJECT.value)

    assert capsys.readouterr().out.strip() == OrchestrationMode.AUTONOMOUS


def test_a_repository_that_set_no_mode_shows_production(
    project: ScratchRepository, capsys: pytest.CaptureFixture[str]
):
    """
    A notes branch without a mode setting reads as production.
    """
    publish_notes_without_mode(project)

    show_mode()

    assert capsys.readouterr().out.strip() == OrchestrationMode.PRODUCTION


# %% who may set a mode


@pytest.mark.parametrize(
    "login", [OtherAccount.COLLEAGUE, None], ids=["a colleague", "unknown"]
)
@pytest.mark.parametrize("mode", modes_reserved_to_owner(), ids=str)
def test_only_the_notes_owner_may_set_a_mode_past_production(
    project: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    mode: OrchestrationMode,
    login: str | None,
):
    """
    ``set-mode`` refuses a mode reserved to the owner to anyone GitHub does not name as
    the notes repository's owner, and pushes nothing.
    """
    publish_notes_without_mode(project)
    work_as(monkeypatch, login)

    with pytest.raises(ModeReservedToOwner):
        set_mode(mode)

    assert project.published_file(path=OrchestrationModeStore.document_path) is None


@pytest.mark.parametrize("mode", modes_reserved_to_owner(), ids=str)
def test_an_admin_of_the_notes_repository_may_set_a_mode_past_production(
    project: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    mode: OrchestrationMode,
):
    """
    An account GitHub reports as admin of the notes repository passes as its owner, as
    for a repository an organisation owns.
    """
    publish_notes_without_mode(project)
    work_as(monkeypatch, OtherAccount.COLLEAGUE, administers_notes=True)

    set_mode(mode)

    assert published_setting(project) == OrchestrationModeSetting(
        modes={NamedRepository.PROJECT.value: mode}
    )


def test_anyone_may_set_production(
    project: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    ``set-mode production`` is not reserved to the owner.
    """
    publish_mode(project, OrchestrationMode.AUTONOMOUS)
    work_as(monkeypatch, OtherAccount.COLLEAGUE)

    set_mode(OrchestrationMode.PRODUCTION)

    assert published_setting(project) == OrchestrationModeSetting(
        modes={NamedRepository.PROJECT.value: OrchestrationMode.PRODUCTION}
    )


@pytest.mark.parametrize("mode", modes_reserved_to_owner(), ids=str)
def test_a_cloud_session_may_not_set_a_mode_past_production(
    project: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    mode: OrchestrationMode,
):
    """
    ``set-mode`` refuses a mode reserved to the owner inside a cloud session, even to
    the owner's account, and pushes nothing.
    """
    publish_notes_without_mode(project)
    monkeypatch.setenv(ClaudeCodeVariable.REMOTE, EnvironmentFlag.TRUE)

    with pytest.raises(ModeReservedToOwner) as refusal:
        set_mode(mode)

    assert (
        refusal.value.reason,
        project.published_file(path=OrchestrationModeStore.document_path),
    ) == (
        ModeChangeRefusal.CLOUD_SESSION,
        None,
    )


def test_a_cloud_session_may_set_production(
    project: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    ``set-mode production`` stays open to a cloud session.
    """
    publish_mode(project, OrchestrationMode.AUTONOMOUS)
    monkeypatch.setenv(ClaudeCodeVariable.REMOTE, EnvironmentFlag.TRUE)

    set_mode(OrchestrationMode.PRODUCTION)

    assert published_setting(project) == OrchestrationModeSetting(
        modes={NamedRepository.PROJECT.value: OrchestrationMode.PRODUCTION}
    )


# %% the mode a delegation is printed in


def test_with_no_option_the_repository_s_mode_applies(
    project: ScratchRepository, capsys: pytest.CaptureFixture[str]
):
    """
    The delegation follows the repository's setting when the command names no mode.
    """
    publish_mode(project, OrchestrationMode.AUTONOMOUS)

    print_delegation(ORCHESTRATOR.identifier)

    assert delegation_printed(capsys) == delegation_text(OrchestrationMode.AUTONOMOUS)


def test_the_option_wins_over_the_repository_s_mode(
    project: ScratchRepository, capsys: pytest.CaptureFixture[str]
):
    """
    A mode the command is given outranks the repository's setting.
    """
    publish_mode(project, OrchestrationMode.AUTONOMOUS)

    print_delegation(
        ORCHESTRATOR.identifier,
        options=DelegationOptions(mode=OrchestrationMode.PRODUCTION),
    )

    assert delegation_printed(capsys) == delegation_text(OrchestrationMode.PRODUCTION)


@pytest.mark.parametrize(
    ("setting", "option"),
    [
        (setting, option)
        for setting in OrchestrationMode
        for option in OrchestrationMode
        if not option.is_looser_than(other=setting)
    ],
    ids=str,
)
def test_an_option_no_looser_than_the_setting_is_printed(
    project: ScratchRepository,
    setting: OrchestrationMode,
    option: OrchestrationMode,
    capsys: pytest.CaptureFixture[str],
):
    """
    ``--mode`` may lower the repository's mode, or name it, and is then printed.
    """
    publish_mode(project, setting)

    print_delegation(ORCHESTRATOR.identifier, options=DelegationOptions(mode=option))

    assert delegation_printed(capsys) == delegation_text(option)


@pytest.mark.parametrize(
    ("setting", "option"),
    [
        (setting, option)
        for setting in OrchestrationMode
        for option in OrchestrationMode
        if option.is_looser_than(other=setting)
    ],
    ids=str,
)
def test_an_option_looser_than_the_setting_is_refused(
    project: ScratchRepository,
    setting: OrchestrationMode,
    option: OrchestrationMode,
    capsys: pytest.CaptureFixture[str],
):
    """
    ``--mode`` may not raise the repository's mode: the refusal names the setting, and
    no delegation is printed.
    """
    publish_mode(project, setting)

    with pytest.raises(ModeLooserThanSetting) as refusal:
        print_delegation(
            ORCHESTRATOR.identifier, options=DelegationOptions(mode=option)
        )

    assert (refusal.value.setting, delegation_printed(capsys)) == (setting, "")


@pytest.mark.parametrize("option", modes_reserved_to_owner(), ids=str)
def test_an_option_past_production_is_refused_when_not_checked(
    project: ScratchRepository, option: OrchestrationMode
):
    """
    With the setting not checked, production is the setting ``--mode`` may not pass.
    """
    with pytest.raises(ModeLooserThanSetting) as refusal:
        print_delegation(
            ORCHESTRATOR.identifier, options=DelegationOptions(mode=option)
        )

    assert refusal.value.setting is OrchestrationMode.PRODUCTION


@pytest.mark.parametrize(
    ("looser", "stricter"),
    [
        (OrchestrationMode.SEMI_AUTONOMOUS, OrchestrationMode.PRODUCTION),
        (OrchestrationMode.AUTONOMOUS, OrchestrationMode.SEMI_AUTONOMOUS),
    ],
    ids=str,
)
def test_a_mode_leaving_the_orchestrator_more_is_looser(
    looser: OrchestrationMode, stricter: OrchestrationMode
):
    """
    A mode that leaves the orchestrator more decisions is the looser of two.
    """
    assert (
        looser.is_looser_than(other=stricter),
        stricter.is_looser_than(other=looser),
    ) == (
        True,
        False,
    )


@pytest.mark.parametrize("mode", modes_reserved_to_owner(), ids=str)
@pytest.mark.parametrize(
    "repository",
    [None, NamedRepository.PROJECT.value, NamedRepository.OTHER_PROJECT.value],
    ids=str,
)
def test_a_mode_not_checked_is_production(
    project: ScratchRepository,
    mode: OrchestrationMode,
    repository: Repository | None,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
):
    """
    When the notes branch cannot be fetched, the setting is not checked and the
    delegation is printed in production, never in the mode an earlier fetch held for any
    repository.
    """
    project.publish_notes_branch(
        files={
            OrchestrationModeStore.document_path: OrchestrationModeSetting(
                modes={
                    NamedRepository.PROJECT.value: mode,
                    NamedRepository.OTHER_PROJECT.value: mode,
                }
            ).render()
        }
    )
    show_mode()
    project.resolve_notes_remote_to(remote=tmp_path / "unreachable.git")
    capsys.readouterr()

    print_delegation(
        ORCHESTRATOR.identifier, options=DelegationOptions(repository=repository)
    )

    assert delegation_printed(capsys) == delegation_text(OrchestrationMode.PRODUCTION)


def test_showing_a_mode_not_checked_says_so(
    project: ScratchRepository, capsys: pytest.CaptureFixture[str]
):
    """
    ``show-mode`` reports production, and on standard error that it was not checked.
    """
    show_mode()

    output = capsys.readouterr()
    assert (output.out.strip(), output.err.strip()) == (
        OrchestrationMode.PRODUCTION,
        ModeSettingNotice.NOT_CHECKED,
    )


def test_showing_a_mode_says_that_an_unreachable_repository_was_not_checked(
    project: ScratchRepository, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """
    A notes repository that cannot be read is reported as one without the notes branch.
    """
    project.resolve_notes_remote_to(remote=tmp_path / "unreachable.git")

    show_mode()

    assert capsys.readouterr().err.strip() == ModeSettingNotice.NOT_CHECKED


@pytest.mark.parametrize("mode", modes_reserved_to_owner(), ids=str)
def test_another_repository_s_mode_never_applies(
    project: ScratchRepository,
    mode: OrchestrationMode,
    capsys: pytest.CaptureFixture[str],
):
    """
    A mode the notes branch sets for another repository leaves this one in production.
    """
    publish_mode(project, mode, NamedRepository.OTHER_PROJECT.value)

    print_delegation(ORCHESTRATOR.identifier)

    assert delegation_printed(capsys) == delegation_text(OrchestrationMode.PRODUCTION)


def test_a_setting_naming_no_mode_is_refused(project: ScratchRepository):
    """
    A setting file naming a mode that does not exist stops the command rather than
    choosing one.
    """
    project.publish_notes_branch(
        files={
            OrchestrationModeStore.document_path: TextFile(
                path=DatasetLocation.ORCHESTRATION_MODE_UNKNOWN
            ).read()
        }
    )

    with pytest.raises(pydantic.ValidationError):
        print_delegation(ORCHESTRATOR.identifier)
