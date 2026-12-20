"""
The files and directories the experiments name.
"""

from __future__ import annotations

from pathlib import Path

from basstler.locations import PathEnumeration


class ExperimentLocation(PathEnumeration):
    """
    Where experiments keep the tools they install, the checkouts they read and the
    results they write; short, since Windows limits the length of a path.
    """

    WORKSPACE = Path.home() / ".cache" / "basstler-experiments"
    """
    Everything the experiments keep.
    """

    TOOLS = WORKSPACE / "tools"
    """
    One virtual environment per installed tool.
    """

    CHECKOUTS = WORKSPACE / "checkouts"
    """
    The worktrees of the commits an experiment reads files of.
    """

    RESULTS = WORKSPACE / "results"
    """
    The tables the experiments write.
    """
