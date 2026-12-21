"""
Tests for ``basstler hooks check`` run as a script runs it, through the ``basstler``
command.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from basstler.environment import UserDirectoryVariable
from basstler.locations import ClaudeCodeVariable, PackageLocation
from basstler.playbook.commands import HooksCommand
from basstler.playbook.hook_stamp import HookStampFile
from basstler.playbook.hooks_command import HooksExitCode
from basstler.playbook.session_state import SessionState
from basstler.text_file import TextFile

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
    A damaged stamp ends the check with its status and one line saying what to do, never
    a traceback.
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
