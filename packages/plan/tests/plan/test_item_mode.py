"""
Tests for basstler.plan.item_mode, which resolves how a plan-item skill starts an item,
against a local scratch repository.
"""

from __future__ import annotations

import json
import subprocess
import tomllib
from pathlib import Path

import pytest

import basstler.plan.item_mode
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.git_option import GitOption
from basstler.git_reference import SymbolicReference
from basstler.git_subcommand import GitSubcommand
from basstler.locations import PluginLocation, ProjectLocation
from basstler.plan.locations import PlanPackageLocation, PlanProjectLocation
from basstler.plan.item_mode import (
    CommandLineOption,
    ExecutionMode,
    MalformedModeSettingsError,
    ModeSetting,
    ModeSource,
    PinnedModesUnreadableError,
    PlanItemModeExitCode,
    PlanItemSkill,
    ReportKey,
    Subcommand,
    UnknownModeError,
    personal_settings,
    write_mode,
)

from basstler_testing.lost_git_object import lose_file
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.script_runner import PythonModuleRunner

MODE_MODULE = basstler.plan.item_mode.__name__
"""
The import path the scratch layout's copy of the module under test is run by, read off
the module rather than spelled out.
"""

BASH_ENTRY_POINTS = (
    PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.value.name,
    PluginLocation.PERSONAL_NOTES_WRITER_SCRIPT.value.name,
)
"""
The two shell scripts the module sources and runs, named by the locations it reads them
from rather than retyped.
"""

# %% fixtures


@pytest.fixture
def mode_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository carrying the scripts this module drives and a published notes
    branch that has no personal settings file yet.

    :param scratch_repository: The initialized scratch repository and notes remote.
    :return: The same repository, ready to resolve a mode in.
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


def run_mode(
    repository: ScratchRepository, *arguments: str
) -> subprocess.CompletedProcess[str]:
    """
    Run the scratch layout's copy of the module under test with *arguments*.

    :param repository: A fixture-built scratch repository.
    :param arguments: CLI arguments to pass.
    :return: The finished subprocess.
    """
    return PythonModuleRunner(
        project_root=repository.project_root, module_name=MODE_MODULE
    ).run(*arguments)


def resolve(
    repository: ScratchRepository, skill: PlanItemSkill, *arguments: str
) -> dict[str, object]:
    """
    Resolve *skill*'s mode and parse the report, failing the test if the run refused.

    :param repository: A fixture-built scratch repository.
    :param skill: The skill whose mode to resolve.
    :param arguments: Further CLI arguments, such as a requested mode.
    :return: The parsed report.
    """
    finished = run_mode(
        repository, Subcommand.RESOLVE, CommandLineOption.SKILL, skill, *arguments
    )
    assert finished.returncode == PlanItemModeExitCode.SUCCESS, finished.stderr
    return json.loads(finished.stdout)


def published_settings(repository: ScratchRepository, tmp_path: Path) -> dict[str, str]:
    """
    Read the personal settings file as it actually is on the notes branch, rather than
    what a run reported.

    :param repository: A fixture-built scratch repository.
    :param tmp_path: Somewhere to check the notes branch out into.
    :return: The parsed settings.
    """
    checkout = repository.clone_notes_branch(destination=tmp_path / "published")
    return tomllib.loads(
        (checkout / PlanProjectLocation.PERSONAL_PLAN_ITEM_MODES).read_text(
            encoding="utf-8"
        )
    )


# %% resolving with nothing configured


@pytest.mark.parametrize("skill", list(PlanItemSkill))
def test_a_clone_with_no_personal_settings_runs_on_its_own(
    mode_repository: ScratchRepository, skill: PlanItemSkill
):
    """
    The zero-configuration default is to implement without asking, for every skill.
    """
    report = resolve(mode_repository, skill)
    assert report[ReportKey.MODE] == ExecutionMode.AUTO
    assert report[ReportKey.SOURCE] == ModeSource.COMMITTED_DEFAULT
    assert report[ReportKey.SKILL] == skill
    assert report[ReportKey.SETTING_KEY] == skill.setting_key


def test_the_report_names_where_a_personal_setting_would_go(
    mode_repository: ScratchRepository,
):
    """
    The path is reported even when the file is absent, so a session can tell the user
    where to put one without deriving the path itself.
    """
    report = resolve(mode_repository, PlanItemSkill.KICKOFF)
    assert (
        report[ReportKey.PERSONAL_SETTING_PATH]
        == PlanProjectLocation.PERSONAL_PLAN_ITEM_MODES.as_posix()
    )


def test_an_unreachable_notes_branch_still_resolves_to_the_default(
    scratch_repository: ScratchRepository,
):
    """
    Someone who has never set personal notes up still gets a working skill: an absent
    setting is unset, not an error.
    """
    scratch_repository.install_hook_scripts(*BASH_ENTRY_POINTS)
    scratch_repository.install_package()
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")

    report = resolve(scratch_repository, PlanItemSkill.KICKOFF)
    assert report[ReportKey.MODE] == ExecutionMode.AUTO
    assert report[ReportKey.SOURCE] == ModeSource.COMMITTED_DEFAULT


# %% resolving with a personal setting

# Every setting below pins a mode the committed default is not, so a resolution that
# silently fell through to the default would fail rather than coincide with the answer.


def test_a_personal_setting_overrides_the_committed_default(
    mode_repository: ScratchRepository,
):
    """
    Pinning one skill's mode changes that skill and leaves the other on the default.
    """
    mode_repository.update_notes_branch_file(
        relative_path=PlanProjectLocation.PERSONAL_PLAN_ITEM_MODES,
        content=f'{PlanItemSkill.KICKOFF.setting_key} = "{ExecutionMode.PLAN}"\n',
    )

    kickoff = resolve(mode_repository, PlanItemSkill.KICKOFF)
    assert kickoff[ReportKey.MODE] == ExecutionMode.PLAN
    assert kickoff[ReportKey.SOURCE] == ModeSource.PERSONAL_SETTING

    resolve_skill = resolve(mode_repository, PlanItemSkill.RESOLVE)
    assert resolve_skill[ReportKey.MODE] == ExecutionMode.AUTO
    assert resolve_skill[ReportKey.SOURCE] == ModeSource.COMMITTED_DEFAULT


def test_the_invocation_argument_beats_the_personal_setting(
    mode_repository: ScratchRepository,
):
    """
    A mode asked for on the command line wins, so one run can depart from the setting.
    """
    mode_repository.update_notes_branch_file(
        relative_path=PlanProjectLocation.PERSONAL_PLAN_ITEM_MODES,
        content=f'{PlanItemSkill.KICKOFF.setting_key} = "{ExecutionMode.PLAN}"\n',
    )

    report = resolve(
        mode_repository,
        PlanItemSkill.KICKOFF,
        CommandLineOption.REQUESTED,
        ExecutionMode.ASK,
    )
    assert report[ReportKey.MODE] == ExecutionMode.ASK
    assert report[ReportKey.SOURCE] == ModeSource.INVOCATION_ARGUMENT


@pytest.mark.usefixtures("session_in_another_project")
def test_the_personal_settings_are_read_from_the_project_asked_about(
    notes_repository: ScratchRepository,
):
    """
    The settings are the ones on the notes branch of the project given, whichever
    project the session runs in.
    """
    notes_repository.update_notes_branch_file(
        relative_path=PlanProjectLocation.PERSONAL_PLAN_ITEM_MODES,
        content=f'{PlanItemSkill.KICKOFF.setting_key} = "{ExecutionMode.PLAN}"\n',
    )

    assert personal_settings(notes_repository.project_root) == {
        PlanItemSkill.KICKOFF.setting_key: ExecutionMode.PLAN
    }


def test_no_personal_setting_is_read_from_notes_the_fetch_did_not_bring(
    notes_repository: ScratchRepository,
):
    """
    A setting an earlier fetch left in the clone may no longer be the one on the remote.
    """
    notes_repository.update_notes_branch_file(
        relative_path=PlanProjectLocation.PERSONAL_PLAN_ITEM_MODES,
        content=f'{PlanItemSkill.KICKOFF.setting_key} = "{ExecutionMode.PLAN}"\n',
    )
    personal_settings(notes_repository.project_root)
    notes_repository.resolve_notes_remote_to(
        remote=notes_repository.project_root / "gone.git"
    )

    with pytest.raises(PinnedModesUnreadableError):
        personal_settings(notes_repository.project_root)


@pytest.fixture
def unreachable_notes(mode_repository: ScratchRepository) -> ScratchRepository:
    """
    :param mode_repository: The repository whose notes hold the personal settings.
    :return: It, pinned to asking before a kickoff, with a notes remote that cannot be
        reached.
    """
    mode_repository.update_notes_branch_file(
        relative_path=PlanProjectLocation.PERSONAL_PLAN_ITEM_MODES,
        content=f'{PlanItemSkill.KICKOFF.setting_key} = "{ExecutionMode.ASK}"\n',
    )
    report = resolve(mode_repository, PlanItemSkill.KICKOFF)
    assert report[ReportKey.MODE] == ExecutionMode.ASK
    mode_repository.resolve_notes_remote_to(
        remote=mode_repository.project_root / "unreachable"
    )
    return mode_repository


def test_no_mode_is_resolved_while_a_pinned_one_cannot_be_read(
    unreachable_notes: ScratchRepository,
):
    """
    Someone who pinned being asked is not worked for unasked because the notes gave no
    answer: the refusal's own status tells the session to ask.
    """
    finished = run_mode(
        unreachable_notes,
        Subcommand.RESOLVE,
        CommandLineOption.SKILL,
        PlanItemSkill.KICKOFF,
    )

    assert (finished.returncode, finished.stdout) == (
        PlanItemModeExitCode.PINNED_MODES_UNREADABLE,
        "",
    )


def test_the_mode_the_user_answers_with_needs_no_notes(
    unreachable_notes: ScratchRepository,
):
    """
    The session goes on with the user's answer while the notes stay out of reach.
    """
    report = resolve(
        unreachable_notes,
        PlanItemSkill.KICKOFF,
        CommandLineOption.REQUESTED,
        ExecutionMode.PLAN,
    )

    assert report[ReportKey.MODE] == ExecutionMode.PLAN
    assert report[ReportKey.SOURCE] == ModeSource.INVOCATION_ARGUMENT


def test_notes_another_remote_serves_do_not_stand_in_for_the_configured_ones(
    unreachable_notes: ScratchRepository,
):
    """
    The pinned mode is kept on the configured remote, so what it says stays unknown.
    """
    unreachable_notes.track_notes_on_fork()

    with pytest.raises(PinnedModesUnreadableError):
        personal_settings(unreachable_notes.project_root)


def test_a_settings_file_git_lists_and_cannot_read_is_refused(
    mode_repository: ScratchRepository,
):
    """
    A file the clone lost may pin a mode, so it is not read as an absent one.
    """
    mode_repository.update_notes_branch_file(
        relative_path=PlanProjectLocation.PERSONAL_PLAN_ITEM_MODES,
        content=f'{PlanItemSkill.KICKOFF.setting_key} = "{ExecutionMode.ASK}"\n',
    )
    assert personal_settings(mode_repository.project_root) == {
        PlanItemSkill.KICKOFF.setting_key: ExecutionMode.ASK
    }
    lose_file(
        git=mode_repository.git,
        revision=PersonalNotesBranch.fetched_revision,
        path=PlanProjectLocation.PERSONAL_PLAN_ITEM_MODES,
    )

    with pytest.raises(PinnedModesUnreadableError):
        personal_settings(mode_repository.project_root)


def test_pinning_one_mode_stops_while_the_other_cannot_be_read(
    unreachable_notes: ScratchRepository,
):
    """
    The settings file is written whole, so a mode that cannot be read would be lost.
    """
    with pytest.raises(PinnedModesUnreadableError):
        write_mode(
            [PlanItemSkill.RESOLVE], ExecutionMode.PLAN, unreachable_notes.project_root
        )


# %% refusals


def test_a_mode_the_enum_does_not_name_is_refused_in_the_personal_file(
    mode_repository: ScratchRepository,
):
    """
    A typo fails loudly: a silent fall back to the default is indistinguishable from the
    setting having worked.
    """
    mode_repository.update_notes_branch_file(
        relative_path=PlanProjectLocation.PERSONAL_PLAN_ITEM_MODES,
        content=f'{PlanItemSkill.KICKOFF.setting_key} = "atuo"\n',
    )

    finished = run_mode(
        mode_repository,
        Subcommand.RESOLVE,
        CommandLineOption.SKILL,
        PlanItemSkill.KICKOFF,
    )
    assert finished.returncode == PlanItemModeExitCode.UNKNOWN_MODE
    assert finished.stdout == ""
    assert PlanItemModeExitCode.UNKNOWN_MODE.name_for_a_caller in finished.stderr


def test_a_mode_the_enum_does_not_name_is_refused_on_the_command_line(
    mode_repository: ScratchRepository,
):
    """
    The command line is validated the same way the file is, so both refusals read alike.
    """
    finished = run_mode(
        mode_repository,
        Subcommand.RESOLVE,
        CommandLineOption.SKILL,
        PlanItemSkill.KICKOFF,
        CommandLineOption.REQUESTED,
        "go",
    )
    assert finished.returncode == PlanItemModeExitCode.UNKNOWN_MODE
    assert finished.stdout == ""


def test_a_personal_settings_file_that_will_not_parse_is_refused(
    mode_repository: ScratchRepository,
):
    """
    Broken syntax is reported rather than read as an absent setting.
    """
    mode_repository.update_notes_branch_file(
        relative_path=PlanProjectLocation.PERSONAL_PLAN_ITEM_MODES,
        content="kickoff_mode = \n",
    )

    finished = run_mode(
        mode_repository,
        Subcommand.RESOLVE,
        CommandLineOption.SKILL,
        PlanItemSkill.KICKOFF,
    )
    assert finished.returncode == PlanItemModeExitCode.MALFORMED_MODE_SETTINGS
    assert finished.stdout == ""


def test_a_usage_error_exits_with_the_status_the_enum_reserves_for_it(
    mode_repository: ScratchRepository,
):
    """
    2 is left out of the refusals this tool raises because the command-line parser owns
    it.
    """
    finished = run_mode(
        mode_repository, Subcommand.RESOLVE, CommandLineOption.SKILL, "bogus"
    )

    assert finished.returncode == PlanItemModeExitCode.USAGE
    assert finished.stdout == ""


def test_each_refusal_carries_its_own_exit_code():
    """
    Each refusal carries its own exit code.
    """
    codes = {
        UnknownModeError: PlanItemModeExitCode.UNKNOWN_MODE,
        MalformedModeSettingsError: PlanItemModeExitCode.MALFORMED_MODE_SETTINGS,
        basstler.plan.item_mode.SettingsWriteRefusedError: PlanItemModeExitCode.SETTINGS_WRITE_REFUSED,
    }
    assert {error: error.exit_code for error in codes} == codes


def test_a_refusal_composes_its_message_from_its_own_fields():
    """
    A refusal composes its message from its own fields.
    """
    refusal = UnknownModeError(
        setting=ModeSetting(key=PlanItemSkill.KICKOFF.setting_key, value="go")
    )
    assert refusal.error_message() in str(refusal)
    assert refusal.suggest_correction() in str(refusal)


def test_a_refusal_names_the_setting_the_bad_value_came_from():
    """
    The key is a field of the setting rather than an argument passed alongside its
    value, so a refusal can always say which setting or option it is about.
    """
    setting = ModeSetting(key=PlanItemSkill.RESOLVE.setting_key, value="atuo")

    assert setting.key in UnknownModeError(setting=setting).error_message()
    with pytest.raises(UnknownModeError):
        setting.parse()


# %% writing the setting


def test_setting_one_mode_preserves_the_other(
    mode_repository: ScratchRepository, tmp_path: Path
):
    """
    Writing one key must not clobber the key the user was not changing.
    """
    mode_repository.update_notes_branch_file(
        relative_path=PlanProjectLocation.PERSONAL_PLAN_ITEM_MODES,
        content=f'{PlanItemSkill.KICKOFF.setting_key} = "{ExecutionMode.PLAN}"\n',
    )

    finished = run_mode(
        mode_repository,
        Subcommand.SET,
        CommandLineOption.SKILL,
        PlanItemSkill.RESOLVE,
        CommandLineOption.MODE,
        ExecutionMode.ASK,
    )
    assert finished.returncode == PlanItemModeExitCode.SUCCESS, finished.stderr

    assert published_settings(mode_repository, tmp_path) == {
        PlanItemSkill.KICKOFF.setting_key: ExecutionMode.PLAN,
        PlanItemSkill.RESOLVE.setting_key: ExecutionMode.ASK,
    }


def test_setting_a_mode_with_no_personal_file_yet_seeds_it_from_the_defaults(
    mode_repository: ScratchRepository, tmp_path: Path
):
    """
    The first write records the committed default for every key it did not set, so the
    file always states the whole configuration rather than half of it.
    """
    finished = run_mode(
        mode_repository,
        Subcommand.SET,
        CommandLineOption.SKILL,
        PlanItemSkill.KICKOFF,
        CommandLineOption.MODE,
        ExecutionMode.ASK,
    )
    assert finished.returncode == PlanItemModeExitCode.SUCCESS, finished.stderr

    assert published_settings(mode_repository, tmp_path) == {
        PlanItemSkill.KICKOFF.setting_key: ExecutionMode.ASK,
        PlanItemSkill.RESOLVE.setting_key: ExecutionMode.AUTO,
    }


def notes_branch_commit_count(
    repository: ScratchRepository, tmp_path: Path, checkout_name: str
) -> int:
    """
    Count the commits on the published notes branch.

    :param repository: A fixture-built scratch repository.
    :param tmp_path: Somewhere to check the notes branch out into.
    :param checkout_name: A directory name not yet used in this test.
    :return: How many commits the branch carries.
    """
    checkout = repository.clone_notes_branch(destination=tmp_path / checkout_name)
    counted = repository.run_git(
        GitSubcommand.REVISION_LIST,
        GitOption.COUNT,
        SymbolicReference.HEAD,
        cwd=checkout,
    )
    return int(counted.stdout.strip())


def test_one_run_can_set_every_skill_at_once(
    mode_repository: ScratchRepository, tmp_path: Path
):
    """
    Naming both skills writes once, so changing the whole configuration costs one push
    to the notes branch rather than one per skill.
    """
    before = notes_branch_commit_count(mode_repository, tmp_path, "before")

    finished = run_mode(
        mode_repository,
        Subcommand.SET,
        CommandLineOption.SKILL,
        PlanItemSkill.KICKOFF,
        CommandLineOption.SKILL,
        PlanItemSkill.RESOLVE,
        CommandLineOption.MODE,
        ExecutionMode.PLAN,
    )
    assert finished.returncode == PlanItemModeExitCode.SUCCESS, finished.stderr

    assert published_settings(mode_repository, tmp_path) == {
        skill.setting_key: ExecutionMode.PLAN for skill in PlanItemSkill
    }
    assert json.loads(finished.stdout)[ReportKey.SKILLS] == [
        PlanItemSkill.KICKOFF,
        PlanItemSkill.RESOLVE,
    ]
    assert notes_branch_commit_count(mode_repository, tmp_path, "after") == before + 1


def test_a_written_setting_is_what_the_next_resolve_reads(
    mode_repository: ScratchRepository,
):
    """
    The round trip closes: what ``set`` pushes is what ``resolve`` picks up.
    """
    run_mode(
        mode_repository,
        Subcommand.SET,
        CommandLineOption.SKILL,
        PlanItemSkill.KICKOFF,
        CommandLineOption.MODE,
        ExecutionMode.PLAN,
    )

    report = resolve(mode_repository, PlanItemSkill.KICKOFF)
    assert report[ReportKey.MODE] == ExecutionMode.PLAN
    assert report[ReportKey.SOURCE] == ModeSource.PERSONAL_SETTING


# %% the committed defaults


def test_every_skill_names_a_key_the_committed_defaults_define():
    """
    The enum and the shipped TOML are edited in different files; this is what stops one
    gaining a skill the other has never heard of.
    """
    defaults = tomllib.loads(
        PlanPackageLocation.PLAN_ITEM_MODE_DEFAULTS.value.read_text(encoding="utf-8")
    )
    assert set(defaults) == {skill.setting_key for skill in PlanItemSkill}
