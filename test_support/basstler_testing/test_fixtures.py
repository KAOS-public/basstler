"""
Tests for :mod:`basstler_testing.fixtures`: the environment every suite runs in.
"""

from __future__ import annotations

import importlib
import os

import pytest

from basstler.locations import ClaudeCodeVariable
from basstler.shell_configuration import PersonalNotesSetting

from basstler_testing import fixtures

# %% the variables of the session running the suite


@pytest.mark.parametrize(
    "variable",
    [
        ClaudeCodeVariable.PROJECT_DIRECTORY,
        ClaudeCodeVariable.REMOTE,
        *(setting.environment_variable for setting in PersonalNotesSetting),
    ],
)
def test_importing_the_fixtures_removes_what_the_session_works_on(
    variable: str, monkeypatch: pytest.MonkeyPatch
):
    """
    A script a test runs would otherwise work on the session's own project and notes,
    and push what the test writes to them.
    """
    monkeypatch.setenv(variable, "the session's")

    importlib.reload(fixtures)

    assert variable not in os.environ
