"""
Gives paths to other variables, and to a call whose result a folder list takes.
"""

from __future__ import annotations

import os

from basstler.environment import PythonVariable
from basstler.locations import ProjectLocation

ENVIRONMENT = {
    "HOME": ProjectLocation.PLANS.as_posix(),
    PythonVariable.BYTECODE_DIRECTORY: ProjectLocation.PLANS.as_posix(),
    "PATH": os.environ.get(ProjectLocation.PLANS.as_posix(), "bin"),
    "PYTHONPATH": "bin" if ProjectLocation.PLANS.as_posix() else "lib",
    ProjectLocation.PLANS.as_posix(): "PATH",
}
