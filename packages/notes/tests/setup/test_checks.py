"""
Tests for :mod:`basstler.setup.checks`: the setup checks answered without check-
setup.sh.
"""

from __future__ import annotations

import inspect
import shutil
import subprocess
from pathlib import Path

import pytest

import basstler.setup
from basstler.directory_tree import DirectoryTree
from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.github.locations import ReleaseRepositoryLocation
from basstler.locations import (
    PluginLocation,
    ProjectLocation,
)
from basstler.package_map import Distribution
from basstler.personal_notes.contribution import NotesContribution
from basstler.plugin_root import PluginRoot
from basstler.setup.checks import (
    FeatureTipsCheck,
    IgnoredLocalInstructionsCheck,
    PackageDependenciesCheck,
    SessionStartHookCheck,
    SetupCheck,
    ToolingFilesCheck,
    WrittenLocalInstructionsCheck,
)
from basstler.setup.dependencies import (
    Dependency,
    InstalledDistribution,
    RequirementSource,
)
from basstler.setup.environment import SetupBasstlerVariable
from basstler.setup.feature_tips import FeatureTipsSetup
from basstler.setup.locations import BasstlerHomeFile, SetupPluginSkillLocation
from basstler.setup.notes_location_checks import NotesSettingCheck
from basstler.setup.report import (
    CheckResult,
    CheckStatus,
    InspectedClone,
    SetupCheckName,
)
from basstler.shell_configuration import ShellConfigurationFunction
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation

# %% a set up clone


@pytest.fixture
def clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> InspectedClone:
    """
    :return: A clone every check answered here finds set up, for a test to break one
        thing of; the package it runs is the distribution these tests belong to, which
        is all their own environment installs.
    """
    monkeypatch.setattr(
        RequirementSource,
        "from_this_package",
        lambda: InstalledDistribution(name=Distribution.NOTES),
    )
    monkeypatch.setenv(SetupBasstlerVariable.HOME, str(tmp_path / "home"))
    plugin_directory = tmp_path / "plugin"
    shutil.copytree(
        DatasetLocation.SET_UP_CHECKOUT / plugin_directory.name, plugin_directory
    )
    project_root = tmp_path / "project"
    shutil.copytree(DatasetLocation.SET_UP_PROJECT, project_root)
    GitCommandRunner(working_directory=project_root).run(
        GitSubcommand.INITIALIZE, GitOption.QUIET
    )
    TextFile(path=project_root / ProjectLocation.LOCAL_INSTRUCTIONS).write(
        text="notes\n"
    )
    return InspectedClone(
        project_root=project_root, plugin_root=PluginRoot(directory=plugin_directory)
    )


@pytest.mark.parametrize(
    ("check", "check_name"),
    [
        (ToolingFilesCheck(), SetupCheckName.TOOLING_FILES),
        (SessionStartHookCheck(), SetupCheckName.SESSION_START_HOOK),
        (IgnoredLocalInstructionsCheck(), SetupCheckName.CLAUDE_LOCAL_MD_IGNORED),
        (WrittenLocalInstructionsCheck(), SetupCheckName.CLAUDE_LOCAL_MD),
        (PackageDependenciesCheck(), SetupCheckName.PACKAGE_DEPENDENCIES),
    ],
)
def test_a_set_up_clone_passes_every_check(
    check: SetupCheck, check_name: SetupCheckName, clone: InspectedClone
):
    """
    Each check answers under its own name.
    """
    assert (check.check_name, check.result(clone=clone).status) == (
        check_name,
        CheckStatus.OK,
    )


# %% the plugin


@pytest.mark.parametrize(
    "file",
    [
        ReleaseRepositoryLocation.PLUGIN_MANIFEST.path_in_plugin,
        SetupPluginSkillLocation.PLAN_SCHEMA,
    ],
)
def test_a_tooling_file_the_plugin_is_missing_is_named(
    file: Path, clone: InspectedClone
):
    """
    Only the file that is not there is named.
    """
    missing = clone.plugin_root.directory / file
    missing.unlink()

    result = ToolingFilesCheck().result(clone=clone)

    assert result.status is CheckStatus.NEEDS_SETUP
    assert f"is missing: {missing.as_posix()} - " in result.detail


def test_a_hook_registration_without_the_session_start_needs_setup(
    clone: InspectedClone,
):
    """
    A plugin registering other hooks alone never writes the instructions.
    """
    TextFile(
        path=clone.plugin_root.path_of(location=PluginLocation.HOOK_REGISTRATIONS)
    ).write(text='{"hooks": {}}')

    assert SessionStartHookCheck().result(clone=clone).status is CheckStatus.NEEDS_SETUP


def test_a_plugin_without_hook_registrations_needs_setup(clone: InspectedClone):
    """
    A missing file registers nothing.
    """
    clone.plugin_root.path_of(location=PluginLocation.HOOK_REGISTRATIONS).unlink()

    assert SessionStartHookCheck().result(clone=clone).status is CheckStatus.NEEDS_SETUP


# %% the session's instructions


def test_instructions_git_does_not_ignore_need_setup(clone: InspectedClone):
    """
    A commit of everything would hold the notes.
    """
    TextFile(path=clone.project_root / ".gitignore").write(text="build/\n")

    result = IgnoredLocalInstructionsCheck().result(clone=clone)

    assert result.status is CheckStatus.NEEDS_SETUP


def test_whether_git_ignores_the_instructions_is_not_guessed(clone: InspectedClone):
    """
    A git that cannot answer is an error, not an answer.
    """
    DirectoryTree(root=clone.project_root / ".git").remove()

    with pytest.raises(GitCommandFailed):
        IgnoredLocalInstructionsCheck().result(clone=clone)


def test_instructions_never_written_need_setup(clone: InspectedClone):
    """
    No session start has finished in this clone.
    """
    (clone.project_root / ProjectLocation.LOCAL_INSTRUCTIONS).unlink()

    result = WrittenLocalInstructionsCheck().result(clone=clone)

    assert result.status is CheckStatus.NEEDS_SETUP


# %% the package and Claude Code


@pytest.fixture
def shell_answer(monkeypatch: pytest.MonkeyPatch) -> CheckResult:
    """
    :return: What the shell configuration says of the dependencies.
    """
    answer = CheckResult(status=CheckStatus.IN_PROGRESS, detail="installing")

    def report(
        function: ShellConfigurationFunction, *, project_root: Path
    ) -> subprocess.CompletedProcess[str]:
        """
        Print the answer as the shell function does.
        """
        assert function is ShellConfigurationFunction.PACKAGE_DEPENDENCIES_REPORT
        return subprocess.CompletedProcess(
            args=(), returncode=0, stdout=f"{answer.fields}\n"
        )

    monkeypatch.setattr(ShellConfigurationFunction, "run", report)
    return answer


def test_a_missing_requirement_is_left_to_the_shell_configuration(
    clone: InspectedClone, monkeypatch: pytest.MonkeyPatch, shell_answer: CheckResult
):
    """
    Whether an install is under way, and how to run one, only it knows.
    """
    monkeypatch.setattr(
        InstalledDistribution,
        "requirements",
        lambda self: (Dependency(specifier="a-distribution-nobody-installed"),),
    )

    assert PackageDependenciesCheck().result(clone=clone) == shell_answer


def test_an_install_under_way_is_left_to_the_shell_configuration(
    clone: InspectedClone, tmp_path: Path, shell_answer: CheckResult
):
    """
    Every requirement can be there while an install is still replacing the package.
    """
    (tmp_path / "home" / BasstlerHomeFile.INSTALL_LOCKS / "a-project").mkdir(
        parents=True
    )

    assert PackageDependenciesCheck().result(clone=clone) == shell_answer


def test_a_shell_configuration_that_fails_gives_no_answer(
    clone: InspectedClone, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    What it printed before it failed is not taken for the row.
    """
    (tmp_path / "home" / BasstlerHomeFile.INSTALL_LOCKS / "a-project").mkdir(
        parents=True
    )
    printed = CheckResult(status=CheckStatus.OK, detail="installed")
    monkeypatch.setattr(
        ShellConfigurationFunction,
        "run",
        lambda function, *, project_root: subprocess.CompletedProcess(
            args=(), returncode=1, stdout=f"{printed.fields}\n"
        ),
    )

    with pytest.raises(subprocess.CalledProcessError):
        PackageDependenciesCheck().result(clone=clone)


def test_the_feature_tips_are_the_current_user_s(clone: InspectedClone):
    """
    The check says what the module's own command says.
    """
    assert FeatureTipsCheck().result(clone=clone) == (
        FeatureTipsSetup.from_current_user().status()
    )


# %% the default playbook


def test_every_check_is_in_the_default_playbook():
    """
    A check that is declared is also asked.
    """
    assert {
        type(component)
        for component in NotesContribution.playbook_components
        if isinstance(component, SetupCheck)
    } == {
        check
        for check in (
            *SetupCheck.__subclasses__(),
            *NotesSettingCheck.__subclasses__(),
        )
        if check.__module__.startswith(basstler.setup.__name__)
        and not inspect.isabstract(check)
    }
