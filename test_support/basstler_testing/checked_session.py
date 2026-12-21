"""
The Claude Code session the tests of ``basstler hooks check`` run it in.
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest

from basstler.environment import UserDirectoryVariable
from basstler.locations import ClaudeCodeVariable
from basstler.playbook.session_state import SessionState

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
