"""
Gives paths to variables listing folders, each named by a string.
"""

from __future__ import annotations

import os

from basstler.locations import ProjectLocation

ENVIRONMENTS = [
    {"PATH": str(ProjectLocation.PLANS)},
    dict(os.environ, PYTHONPATH=str(ProjectLocation.PLANS)),
    {"PATH": os.pathsep.join([str(ProjectLocation.PLANS), "bin"])},
    {"PATH": f"{ProjectLocation.PLANS}{os.pathsep}bin"},
    {"PATH": str(ProjectLocation.PLANS) + os.pathsep + "bin"},
    {"PATH": os.path.relpath(ProjectLocation.PLANS) if os.name == "nt" else "bin"},
]
os.environ["PYTHONPATH"] = str(ProjectLocation.PLANS)
