"""
Tests for :mod:`basstler.playbook.plugin`.
"""

from __future__ import annotations

import json
import shutil

import pytest
from basstler_testing.constants.paths import PlaybookSnippet
from basstler_testing.self_naming_plugin import SelfNamingPlugin

import basstler.playbook.skills_command
from basstler.locations import ClaudeCodeVariable, PluginLocation
from basstler.playbook.playbook import Playbook
from basstler.playbook.plugin import (
    HookRegistrations,
    HookRegistrationsFile,
    PackageModuleCommand,
    PluginFiles,
    PluginScriptCommand,
    PreToolUseHook,
    SessionStartHook,
)
from basstler.playbook.skill import SkillInstructions
from basstler.plugin_root import PluginRoot
from basstler.text_file import TextFile

from .components import (
    DeclaredSkill,
    ExtensionOfExtensionSkill,
    ExtensionOfReviewedExtensionSkill,
    ExtensionSkill,
    FaultyPartsExtensionSkill,
    MiscountedProcedureSkill,
    MisplacedExtensionSkill,
    MissectionedPart,
    NoStepExtensionSkill,
    NoStepPart,
    PlanningReviewPart,
    ProcedureSkill,
    RepeatedStepProcedureSkill,
    ReplacingExtensionSkill,
    ReviewedExtensionSkill,
    UnshippedSkill,
)

DATASET_PLUGIN = PluginRoot(directory=PlaybookSnippet.PLUGIN)
"""
The dataset plugin, whose hook registrations hold :data:`SESSION_START_HOOK` and
:data:`SHELL_TOOL_HOOK`.
"""

SESSION_START_HOOK = SessionStartHook(
    command=PluginScriptCommand(script=PluginLocation.SESSION_START_SCRIPT)
)
"""
A hook running one of the plugin's scripts on every session start.
"""

SHELL_TOOL_HOOK = PreToolUseHook(
    command=PackageModuleCommand(module=basstler.playbook.skills_command),
    matcher="Bash",
    condition="Bash(*basstler.sh*)",
)
"""
A hook running a package module before the shell tool runs the entry point.
"""


@pytest.fixture
def plugin_copy(tmp_path):
    """
    A copy of the dataset plugin that a test may write to.
    """
    return PluginRoot(
        directory=shutil.copytree(PlaybookSnippet.PLUGIN, tmp_path / "plugin")
    )


def registrations_file(plugin_root, *hooks):
    """
    :return: The hook registrations file of *plugin_root* holding *hooks*.
    """
    return HookRegistrationsFile(
        plugin_root=plugin_root,
        registrations=PluginFiles(
            plugin_root=plugin_root, skills=(), hooks=hooks
        ).hook_registrations,
    )


# %% hook registrations


def test_hook_registrations_group_hooks_by_event_in_event_order():
    """
    Hooks are listed under their event, events in their enumeration's order.
    """
    registrations = registrations_file(
        DATASET_PLUGIN, SHELL_TOOL_HOOK, SESSION_START_HOOK
    )

    assert (
        registrations.text
        == TextFile(
            path=DATASET_PLUGIN.path_of(location=PluginLocation.HOOK_REGISTRATIONS)
        ).read()
    )


def test_hook_registrations_read_back_from_their_file():
    """
    The registrations file parses back into the registrations it was written from.
    """
    registrations = registrations_file(
        DATASET_PLUGIN, SESSION_START_HOOK, SHELL_TOOL_HOOK
    )
    written = TextFile(path=registrations.path).read()

    assert HookRegistrations.from_json(data=json.loads(written)) == (
        registrations.registrations
    )


def test_hook_registrations_are_stale_once_a_hook_is_left_out():
    """
    A file still holding a hook the playbook left out is stale.
    """
    assert not registrations_file(DATASET_PLUGIN, SESSION_START_HOOK).is_current()


def test_writing_a_generated_file_makes_it_current(plugin_copy):
    """
    Writing the registrations brings the file up to date.
    """
    registrations = registrations_file(plugin_copy, SESSION_START_HOOK)

    registrations.write()

    assert registrations.is_current()


# %% hook commands


@pytest.mark.parametrize(
    ("hook", "script"),
    [
        (SESSION_START_HOOK, PluginLocation.SESSION_START_SCRIPT),
        (SHELL_TOOL_HOOK, PluginLocation.ENTRY_POINT_SCRIPT),
    ],
    ids=["plugin script", "package module"],
)
def test_a_hook_runs_from_a_plugin_folder_with_a_space(tmp_path, hook, script):
    """
    A hook's script is found in a plugin installed under a folder with a space.
    """
    plugin = SelfNamingPlugin.install_in(root=tmp_path / "First Last" / "plugin")

    assert (
        plugin.path_started_by(
            command=hook.command.command_line,
            root_variable=ClaudeCodeVariable.PLUGIN_ROOT,
        )
        == plugin.root / script
    )


# %% skills


def test_a_shipped_skill_no_class_declares_is_reported():
    """
    A skill directory nothing declares is reported; a directory without instructions
    is not a skill.
    """
    plugin = PluginFiles(
        plugin_root=DATASET_PLUGIN, skills=(DeclaredSkill(),), hooks=()
    )

    assert plugin.undeclared_skill_names == ("undeclared",)


def test_a_declared_skill_without_instructions_is_reported():
    """
    A declared skill whose directory holds no instructions is missing.
    """
    plugin = PluginFiles(
        plugin_root=DATASET_PLUGIN, skills=(DeclaredSkill(), UnshippedSkill()), hooks=()
    )

    assert plugin.missing_skills == (UnshippedSkill(),)


def test_the_generated_files_are_the_registrations_and_each_shipped_skill():
    """
    The plugin generates its hook registrations and the instructions of every skill
    it ships instructions for.
    """
    plugin = PluginFiles(
        plugin_root=DATASET_PLUGIN,
        skills=(DeclaredSkill(), UnshippedSkill()),
        hooks=(SESSION_START_HOOK,),
    )

    assert plugin.generated_files == (
        HookRegistrationsFile(
            plugin_root=DATASET_PLUGIN, registrations=plugin.hook_registrations
        ),
        SkillInstructions(plugin_root=DATASET_PLUGIN, skill=DeclaredSkill()),
    )


def test_the_dataset_plugin_is_current_with_its_playbook():
    """
    No generated file of the dataset plugin differs from what its playbook builds.
    """
    plugin = PluginFiles(
        plugin_root=DATASET_PLUGIN,
        skills=(DeclaredSkill(),),
        hooks=(SESSION_START_HOOK, SHELL_TOOL_HOOK),
    )

    assert plugin.stale_files == ()


def test_the_plugin_files_follow_the_playbooks_skills_and_hooks():
    """
    The plugin takes the playbook's skills and hooks and nothing else.
    """
    playbook = Playbook(components=(DeclaredSkill(), SESSION_START_HOOK))

    assert PluginFiles.from_playbook(
        plugin_root=DATASET_PLUGIN, playbook=playbook
    ) == PluginFiles(
        plugin_root=DATASET_PLUGIN,
        skills=(DeclaredSkill(),),
        hooks=(SESSION_START_HOOK,),
    )


# %% skills extending one another

EXTENDING_PLUGIN_FILES = PluginFiles(
    plugin_root=PluginRoot(directory=PlaybookSnippet.EXTENDING_PLUGIN),
    skills=(
        ProcedureSkill(),
        MiscountedProcedureSkill(),
        RepeatedStepProcedureSkill(),
        ExtensionSkill(),
        MisplacedExtensionSkill(),
        ReplacingExtensionSkill(),
        ExtensionOfExtensionSkill(),
        ReviewedExtensionSkill(),
        ExtensionOfReviewedExtensionSkill(),
        FaultyPartsExtensionSkill(),
        NoStepExtensionSkill(),
    ),
    hooks=(),
)
"""
The files of the dataset plugin of :class:`ProcedureSkill`, the skills extending it and
their parts.
"""


def test_an_extension_naming_a_step_its_root_lacks_is_reported_with_that_step():
    """
    :class:`MisplacedExtensionSkill` adds to step 3, and :class:`ProcedureSkill` has
    steps 1 and 2. :class:`ExtensionOfExtensionSkill` adds to step 1 of its root,
    :class:`ProcedureSkill`, though its base has no numbered step.
    """
    assert EXTENDING_PLUGIN_FILES.unknown_extended_steps == {
        MisplacedExtensionSkill(): frozenset({3})
    }


def test_an_extension_section_replacing_a_step_is_reported():
    """An extension section replacing a step is reported."""
    assert EXTENDING_PLUGIN_FILES.non_additive_headings == {
        ReplacingExtensionSkill(): ("## Instead of step 2: a plan",)
    }


def test_a_skill_declaring_more_steps_than_its_body_numbers_is_reported():
    """A skill declaring more steps than its body numbers is reported."""
    assert EXTENDING_PLUGIN_FILES.skills_misnumbering_their_steps == (
        MiscountedProcedureSkill(),
    )


def test_a_skill_declaring_one_step_twice_is_reported():
    """A skill declaring one step twice is reported."""
    assert EXTENDING_PLUGIN_FILES.skills_repeating_a_step == (
        RepeatedStepProcedureSkill(),
    )


def test_a_part_adding_to_a_step_the_root_lacks_is_reported():
    """A part adding to a step the root lacks is reported."""
    assert EXTENDING_PLUGIN_FILES.parts_at_missing_steps == {
        FaultyPartsExtensionSkill(): (PlanningReviewPart,)
    }


def test_a_part_whose_document_is_not_divided_into_its_steps_is_reported():
    """A part whose document is not divided into its steps is reported."""
    assert EXTENDING_PLUGIN_FILES.missectioned_parts == (MissectionedPart,)


def test_a_part_adding_to_no_step_is_reported():
    """A part adding to no step is reported."""
    assert EXTENDING_PLUGIN_FILES.parts_adding_to_no_step == (NoStepPart,)
