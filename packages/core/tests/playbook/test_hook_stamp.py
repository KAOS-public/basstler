"""
Tests for :mod:`basstler.playbook.hook_stamp`: the stamp a session's start leaves,
saying which of the plugin's hooks are in force.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import basstler.playbook.hook_stamp
from basstler.locations import BasstlerVariable, SessionStateLocation
from basstler.package_map import Distribution
from basstler.playbook.core_contribution import CoreContribution
from basstler.playbook.hook_event import HookEvent
from basstler.playbook.hook_stamp import HookStamp, HookStampFile, StartingSession
from basstler.playbook.plugin import (
    HookRegistrationsFile,
    PackageModuleCommand,
    SessionStartHook,
)
from basstler.playbook.session_state import SessionState
from basstler.playbook.step_failure import HookWarning, UndoneWork
from basstler.plugin_root import PluginRoot
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.plugin_hooks import registered_hook_commands, run_hook_module

# %% the stamp's file


def starting_session() -> StartingSession:
    """
    :return: The session the recorded ``SessionStart`` input starts.
    """
    text = TextFile(DatasetLocation.SESSION_STARTED).read()
    return StartingSession.from_json(json.loads(text))


def test_a_stamp_reads_back_as_written(tmp_path: Path):
    """
    What the session's start writes, the check reads back unchanged.
    """
    session = SessionState(starting_session().session_id, tmp_path)
    plugin_root = PluginRoot(Path(os.environ[BasstlerVariable.PLUGIN_ROOT]))
    stamp = HookStamp(
        session.session_id,
        "1.2.3",
        HookRegistrationsFile.read_registrations(plugin_root),
        datetime(2026, 12, 18, 9, 30, tzinfo=UTC),
    )
    HookStampFile(session).write(stamp)
    assert HookStampFile(session).read() == stamp


def test_a_session_whose_start_left_no_stamp_reads_none(tmp_path: Path):
    """
    No stamp is told apart from a stamp.
    """
    session = SessionState(starting_session().session_id, tmp_path)
    assert HookStampFile(session).read() is None


# %% the hook registration


def test_basstler_core_stamps_every_session_s_start():
    """
    The default playbook holds the stamp, and the plugin runs it when a session starts.
    """
    hook = SessionStartHook(PackageModuleCommand(basstler.playbook.hook_stamp))
    assert hook in CoreContribution.playbook_components
    assert hook.command.command_line in registered_hook_commands(
        HookEvent.SESSION_START
    )


# %% run as Claude Code runs it


def test_the_session_start_leaves_the_version_and_registrations_in_force(
    tmp_path: Path,
):
    """
    Run as Claude Code runs it, the hook writes the stamp of this session: the installed
    version, the plugin's registrations and when it ran.
    """
    before = datetime.now(UTC)
    hook_input = TextFile(DatasetLocation.SESSION_STARTED).read()
    completed = run_hook_module(basstler.playbook.hook_stamp, tmp_path, hook_input)
    sessions_directory = tmp_path / ".cache" / SessionStateLocation.SESSIONS
    session = SessionState(starting_session().session_id, sessions_directory)
    stamp = HookStampFile(session).read()
    plugin_root = PluginRoot(Path(os.environ[BasstlerVariable.PLUGIN_ROOT]))
    assert (completed.stdout, stamp.session_id, stamp.basstler_version) == (
        "",
        session.session_id,
        version(Distribution.CORE),
    )
    assert stamp.registrations == HookRegistrationsFile.read_registrations(plugin_root)
    assert before <= stamp.written_at <= datetime.now(UTC)


def test_a_session_start_that_cannot_stamp_warns_and_succeeds(tmp_path: Path):
    """
    Without a plugin root to read the registrations from, the session still starts: the
    hook exits successfully and warns the user that nothing was stamped.
    """
    hook_input = TextFile(DatasetLocation.SESSION_STARTED).read()
    environment = {
        name: value
        for name, value in os.environ.items()
        if name != BasstlerVariable.PLUGIN_ROOT
    }
    completed = run_hook_module(
        basstler.playbook.hook_stamp, tmp_path, hook_input, environment
    )
    warning = HookWarning.from_json(json.loads(completed.stdout))
    assert warning.message.startswith(f"{UndoneWork.NOT_STAMPED}: ")
