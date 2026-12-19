"""
Tests for :mod:`basstler.orchestration.mode_setting`: the orchestration mode a
repository sets on its notes branch, and the mode a command runs in.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pydantic
import pytest

from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.orchestration.command_line import (
    OrchestrationExitCode,
    print_delegation,
    set_mode,
    show_mode,
)
from basstler.orchestration.delegation import (
    CloudSession,
    Delegation,
    OrchestrationMode,
)
from basstler.orchestration.locations import OrchestrationProjectLocation
from basstler.orchestration.mode_setting import (
    ModeSettingNotice,
    OrchestrationModeSetting,
)

from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.scratch_repository import ScratchRepository

ORCHESTRATOR = CloudSession("session_01orchestrator")
"""
The orchestrator session the user delegated to.
"""

SETTING_FILE = PurePosixPath(OrchestrationProjectLocation.MODE_SETTING)
"""
Where the mode setting sits on the notes branch.
"""

PROJECT = Repository.parse("an-owner/a-project")
"""
The repository the scratch clone's ``origin`` names.
"""

OTHER_PROJECT = Repository.parse("an-owner/another-project")
"""
Another repository sharing the notes branch.
"""

# %% the repositories


@pytest.fixture
def project(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: A scratch repository, entered, whose notes remote it resolves to.
    """
    scratch_repository.write("README.md", "scratch repo\n")
    scratch_repository.commit_everything("initial commit")
    scratch_repository.resolve_notes_remote_to()
    scratch_repository.serve_origin_as(PROJECT.clone_url)
    monkeypatch.chdir(scratch_repository.project_root)
    return scratch_repository


def publish_notes_without_mode(project: ScratchRepository) -> None:
    """
    Push a notes branch that holds the repository's rules and no mode setting.
    """
    project.publish_notes_branch(
        {
            PurePosixPath(ProjectLocation.PLAN_RULES): TextFile(
                DatasetLocation.REPOSITORY_RULES
            ).read()
        }
    )


def publish_mode(
    project: ScratchRepository,
    mode: OrchestrationMode,
    repository: Repository = PROJECT,
) -> None:
    """
    Push a notes branch whose mode setting puts *repository*, and only it, in *mode*.
    """
    project.publish_notes_branch(
        {SETTING_FILE: OrchestrationModeSetting({repository: mode}).render()}
    )


def published_setting(project: ScratchRepository) -> OrchestrationModeSetting:
    """
    :return: The mode setting the notes remote carries now.
    """
    return OrchestrationModeSetting.from_yaml(
        project.published_file(SETTING_FILE) or ""
    )


def delegation_printed(capsys: pytest.CaptureFixture[str]) -> str:
    """
    :return: The delegation a command printed.
    """
    return capsys.readouterr().out.strip()


def delegation_text(mode: OrchestrationMode) -> str:
    """
    :return: The delegation to :data:`ORCHESTRATOR` in *mode*, as printed.
    """
    return Delegation(ORCHESTRATOR, mode=mode).system_prompt_text.strip()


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
        OrchestrationModeSetting({PROJECT: mode}),
    )


def test_setting_a_mode_keeps_another_repository_s(project: ScratchRepository):
    """
    ``set-mode`` changes only the repository it is given.
    """
    publish_mode(project, OrchestrationMode.AUTONOMOUS, OTHER_PROJECT)

    set_mode(OrchestrationMode.SEMI_AUTONOMOUS, PROJECT)

    assert published_setting(project) == OrchestrationModeSetting(
        {
            OTHER_PROJECT: OrchestrationMode.AUTONOMOUS,
            PROJECT: OrchestrationMode.SEMI_AUTONOMOUS,
        }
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
    publish_mode(project, OrchestrationMode.AUTONOMOUS, OTHER_PROJECT)

    show_mode(OTHER_PROJECT)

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

    print_delegation(ORCHESTRATOR.identifier, mode=OrchestrationMode.PRODUCTION)

    assert delegation_printed(capsys) == delegation_text(OrchestrationMode.PRODUCTION)


@pytest.mark.parametrize(
    "mode",
    [OrchestrationMode.SEMI_AUTONOMOUS, OrchestrationMode.AUTONOMOUS],
    ids=str,
)
@pytest.mark.parametrize("repository", [None, PROJECT, OTHER_PROJECT], ids=str)
def test_a_mode_not_checked_is_production(
    project: ScratchRepository,
    mode: OrchestrationMode,
    repository: Repository | None,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
):
    """
    When the notes branch cannot be fetched, the setting is not checked and the
    delegation is printed in production, never in the mode an earlier fetch held for
    any repository.
    """
    project.publish_notes_branch(
        {
            SETTING_FILE: OrchestrationModeSetting(
                {PROJECT: mode, OTHER_PROJECT: mode}
            ).render()
        }
    )
    show_mode()
    project.resolve_notes_remote_to(tmp_path / "unreachable.git")
    capsys.readouterr()

    print_delegation(ORCHESTRATOR.identifier, repository=repository)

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


@pytest.mark.parametrize(
    "mode",
    [OrchestrationMode.SEMI_AUTONOMOUS, OrchestrationMode.AUTONOMOUS],
    ids=str,
)
def test_another_repository_s_mode_never_applies(
    project: ScratchRepository,
    mode: OrchestrationMode,
    capsys: pytest.CaptureFixture[str],
):
    """
    A mode the notes branch sets for another repository leaves this one in production.
    """
    publish_mode(project, mode, OTHER_PROJECT)

    print_delegation(ORCHESTRATOR.identifier)

    assert delegation_printed(capsys) == delegation_text(OrchestrationMode.PRODUCTION)


def test_a_setting_naming_no_mode_is_refused(project: ScratchRepository):
    """
    A setting file naming a mode that does not exist stops the command rather than
    choosing one.
    """
    project.publish_notes_branch(
        {SETTING_FILE: TextFile(DatasetLocation.ORCHESTRATION_MODE_UNKNOWN).read()}
    )

    with pytest.raises(pydantic.ValidationError):
        print_delegation(ORCHESTRATOR.identifier)
