"""
Gives paths to variables listing folders, each named by its enumeration member.
"""

from __future__ import annotations

import os

from basstler import environment
from basstler.environment import PythonVariable as Variable
from basstler.locations import ProjectLocation

ENVIRONMENT = {Variable.IMPORT_PATH: str(ProjectLocation.PLANS)}
os.environ[environment.OperatingSystemVariable.EXECUTABLE_SEARCH_PATH] = str(
    ProjectLocation.PLANS
)
