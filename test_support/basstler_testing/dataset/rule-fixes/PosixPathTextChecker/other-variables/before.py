"""
Gives paths to other variables, and to a call whose result a folder list takes.
"""

from __future__ import annotations

import os

from basstler.environment import PythonVariable
from basstler.locations import ProjectLocation

ENVIRONMENT = {
    "HOME": str(ProjectLocation.PLANS),
    PythonVariable.BYTECODE_DIRECTORY: str(ProjectLocation.PLANS),
    "PATH": os.environ.get(str(ProjectLocation.PLANS), "bin"),
    "PYTHONPATH": "bin" if str(ProjectLocation.PLANS) else "lib",
    str(ProjectLocation.PLANS): "PATH",
}
