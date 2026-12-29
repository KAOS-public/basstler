"""
Tests for :mod:`basstler_testing.fixtures`: the environment every suite runs in.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from basstler.locations import ClaudeCodeVariable
from basstler.shell_configuration import PersonalNotesSetting

from basstler_testing.constants.paths import RepositoryLocation
from basstler_testing.dataset import suite_environment_names

# %% the variables of the session running the suite


@pytest.mark.parametrize(
    "variable",
    [
        ClaudeCodeVariable.PROJECT_DIRECTORY,
        ClaudeCodeVariable.REMOTE,
        *(setting.environment_variable for setting in PersonalNotesSetting),
    ],
)
def test_a_suite_does_not_see_the_session_running_it(variable: str):
    """
    A script a test runs would otherwise work on the session's own project and notes,
    and push what the test writes to them.
    """
    names = subprocess.run(
        [sys.executable, "-m", suite_environment_names.__name__],
        capture_output=True,
        check=True,
        encoding="utf-8",
        cwd=RepositoryLocation.ROOT.value / "test_support",
        env={**os.environ, variable: "the session's"},
    ).stdout

    assert variable not in json.loads(names)
