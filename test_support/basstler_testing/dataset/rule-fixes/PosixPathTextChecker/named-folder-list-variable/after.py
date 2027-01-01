"""
Gives paths to variables listing folders, each named by its enumeration member, and one elsewhere.
"""

from __future__ import annotations

import os

import pytest

from basstler import environment
from basstler.environment import PythonVariable as Variable
from basstler.locations import ProjectLocation
from basstler_testing.constants.environment import SearchPathVariable

ENVIRONMENT = {
    Variable.IMPORT_PATH: str(ProjectLocation.PLANS),
    Variable.IMPORT_PATH.value: str(ProjectLocation.PLANS),
    SearchPathVariable.EXECUTABLE_SEARCH_PATH: str(ProjectLocation.PLANS),
}
pytest.MonkeyPatch().setenv(
    SearchPathVariable.EXECUTABLE_SEARCH_PATH, str(ProjectLocation.PLANS)
)
os.environ[environment.OperatingSystemVariable.EXECUTABLE_SEARCH_PATH] = str(
    ProjectLocation.PLANS
)
ELSEWHERE = ProjectLocation.PLANS.as_posix()
