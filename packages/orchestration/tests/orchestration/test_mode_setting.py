"""
Tests for :mod:`basstler.orchestration.mode_setting`: the orchestration mode a
repository sets on its notes branch, and the mode a command runs in.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pydantic
import pytest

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


def publish_mode(project: ScratchRepository, mode: OrchestrationMode) -> None:
    """
    Push a notes branch whose mode setting is *mode*.
    """
    project.publish_notes_branch(
        {SETTING_FILE: OrchestrationModeSetting(mode).render()}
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

    assert (
        status,
        OrchestrationModeSetting.from_yaml(project.published_file(SETTING_FILE) or ""),
    ) == (OrchestrationExitCode.SUCCESS, OrchestrationModeSetting(mode))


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


def test_a_mode_not_checked_is_production(
    project: ScratchRepository, capsys: pytest.CaptureFixture[str]
):
    """
    When the notes branch cannot be fetched, the setting is not checked and the
    delegation is printed in production, never autonomous.
    """
    print_delegation(ORCHESTRATOR.identifier)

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
