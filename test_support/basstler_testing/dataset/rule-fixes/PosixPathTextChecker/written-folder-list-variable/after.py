"""
Gives paths to variables listing folders, each named by a string, and one elsewhere.
"""

from __future__ import annotations

import os

import pytest

from basstler.locations import ProjectLocation

ENVIRONMENTS = [
    {"PATH": str(ProjectLocation.PLANS)},
    dict(os.environ, PYTHONPATH=str(ProjectLocation.PLANS)),
    {"PATH": os.pathsep.join([str(ProjectLocation.PLANS), "bin"])},
    {"PATH": f"{ProjectLocation.PLANS}{os.pathsep}bin"},
    {"PATH": str(ProjectLocation.PLANS) + os.pathsep + "bin"},
    {"PATH": os.path.relpath(ProjectLocation.PLANS) if os.name == "nt" else "bin"},
]
pytest.MonkeyPatch().setenv("PATH", str(ProjectLocation.PLANS))
os.environ["PYTHONPATH"] = str(ProjectLocation.PLANS)
ELSEWHERE = ProjectLocation.PLANS.as_posix()
