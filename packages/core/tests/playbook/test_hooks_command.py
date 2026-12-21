"""
Tests for :mod:`basstler.playbook.hooks_command`: the check that the plugin's hooks are
live in the session running it.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from basstler.environment import UserDirectoryVariable
from basstler.locations import BasstlerVariable, ClaudeCodeVariable, PackageLocation
from basstler.package_map import Distribution
from basstler.playbook.commands import HooksCommand
from basstler.playbook.hook_event import HookEvent
from basstler.playbook.hook_stamp import HookStamp, HookStampFile
from basstler.playbook.hooks_command import HookRequirement, HooksExitCode, check
from basstler.playbook.plugin import HookRegistrationsFile
from basstler.playbook.session_state import SessionState
from basstler.plugin_root import PluginRoot
from basstler.text_file import TextFile

# %% the session asking

SESSION_ID = UUID("8aae2504-28bd-4b16-8d84-6c06de90c974")
"""
The session the check runs in.
"""


@pytest.fixture
def session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SessionState:
    """
    :return: The session the check runs in, its state in this test's cache.
    """
    monkeypatch.setenv(ClaudeCodeVariable.SESSION_IDENTIFIER, str(SESSION_ID))
    monkeypatch.setenv(UserDirectoryVariable.CACHE_HOME.variable, str(tmp_path))
    return SessionState(SESSION_ID, SessionState.user_sessions_directory())


@pytest.fixture
def stamp() -> HookStamp:
    """
    :return: The stamp the session's start leaves with the plugin under test.
    """
    plugin_root = PluginRoot(Path(os.environ[BasstlerVariable.PLUGIN_ROOT]))
    return HookStamp(
        SESSION_ID,
        version(Distribution.CORE),
        HookRegistrationsFile.read_registrations(plugin_root),
        datetime.now(UTC),
    )


# %% the verdicts


def test_a_session_whose_start_stamped_the_hooks_passes(
    session: SessionState, stamp: HookStamp
):
    """
    The stamp of this session and the installed version, holding the turn's end, passes.
    """
    HookStampFile(session).write(stamp)
    assert check("Stop:playbook.turn_end") is HooksExitCode.SUCCESS


def test_a_session_whose_start_left_no_stamp_fails(session: SessionState):
    """
    Without the plugin, nothing stamped the session.
    """
    assert check() is HooksExitCode.STAMP_MISSING


@pytest.mark.parametrize(
    "changes",
    [{"session_id": uuid4()}, {"basstler_version": "0.0.1"}],
    ids=["another session", "another version"],
)
def test_a_stamp_of_another_session_or_version_is_stale(
    session: SessionState, stamp: HookStamp, changes: dict
):
    """
    A stamp left by another session, or by a version since replaced, does not show
    what is in force now.
    """
    HookStampFile(session).write(replace(stamp, **changes))
    assert check() is HooksExitCode.STAMP_STALE


def test_a_registration_the_stamp_lacks_fails(session: SessionState, stamp: HookStamp):
    """
    A hook the caller relies on that the plugin did not register fails the check.
    """
    HookStampFile(session).write(stamp)
    assert check("PreToolUse:playbook.turn_end") is HooksExitCode.REGISTRATION_MISSING


def test_outside_a_session_the_check_fails(monkeypatch: pytest.MonkeyPatch):
    """
    With no session to ask about, nothing is live.
    """
    monkeypatch.delenv(ClaudeCodeVariable.SESSION_IDENTIFIER, raising=False)
    assert check() is HooksExitCode.NOT_IN_SESSION


@pytest.mark.parametrize(
    "requirement", ["Teardown:playbook.turn_end", "playbook.turn_end"]
)
def test_a_requirement_naming_no_event_is_a_usage_error(
    session: SessionState, stamp: HookStamp, requirement: str
):
    """
    A requirement must name one of the events a plugin hook runs on.
    """
    HookStampFile(session).write(stamp)
    assert check(requirement) is HooksExitCode.USAGE


# %% a requirement


@pytest.mark.parametrize(
    ("text", "requirement"),
    [
        (
            "Stop:playbook.turn_end",
            HookRequirement(HookEvent.STOP, "playbook.turn_end"),
        ),
        (
            "PreToolUse:plan_site.attach_approval",
            HookRequirement(HookEvent.PRE_TOOL_USE, "plan_site.attach_approval"),
        ),
        ("Teardown:playbook.turn_end", None),
        ("playbook.turn_end", None),
    ],
)
def test_a_requirement_is_read_as_event_and_module(
    text: str, requirement: HookRequirement | None
):
    """
    Each text beside the requirement it names, or ``None`` for one naming no event.
    """
    assert HookRequirement.from_text(text) == requirement


# %% run as a script runs it


def run_check(environment: dict[str, str]) -> subprocess.CompletedProcess:
    """
    :param environment: The variables set for the command besides the test's own.
    :return: ``basstler hooks check`` run as a script runs it, whatever its status.
    """
    return subprocess.run(
        [
            sys.executable,
            "-m",
            PackageLocation.DIRECTORY.name,
            HooksCommand.group,
            HooksCommand.CHECK,
        ],
        capture_output=True,
        encoding="utf-8",
        env={**os.environ, **environment},
        check=False,
    )


@pytest.mark.parametrize(
    "stamp_text",
    ['{"session_id": ', '{"session_id": "not a session"}'],
    ids=["no json", "not a stamp"],
)
def test_a_stamp_that_cannot_be_read_is_one_line_and_its_own_status(
    session: SessionState, stamp_text: str
):
    """
    A damaged stamp ends the check with its status and one line saying what to do,
    never a traceback.
    """
    path = HookStampFile(session).path
    path.parent.mkdir(parents=True)
    TextFile(path).write(stamp_text)
    completed = run_check({})
    assert (completed.returncode, len(completed.stderr.splitlines())) == (
        HooksExitCode.STAMP_UNREADABLE,
        1,
    )


def test_a_session_identifier_of_another_shape_is_one_line_and_not_a_session(
    tmp_path: Path,
):
    """
    An identifier that is no session's ends the check as outside a session, with one
    line saying so, never a traceback.
    """
    completed = run_check(
        {
            ClaudeCodeVariable.SESSION_IDENTIFIER: "../not-a-session",
            UserDirectoryVariable.CACHE_HOME.variable: str(tmp_path),
        }
    )
    assert (completed.returncode, len(completed.stderr.splitlines())) == (
        HooksExitCode.NOT_IN_SESSION,
        1,
    )
