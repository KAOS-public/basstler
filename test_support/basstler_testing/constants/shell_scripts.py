"""
The sources the shell script check is tested on.
"""

from __future__ import annotations

from basstler.locations import PathEnumeration

from basstler_testing.constants.paths import DatasetLocation


class ShellScriptSnippet(PathEnumeration):
    """
    Shell scripts with code shellcheck reports.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "shell-scripts"
    """
    The directory holding them.
    """

    FINDINGS = DIRECTORY / "findings.sh"
    """
    Warnings next to what shellcheck reports and the check leaves out.
    """

    BLOCKS = DIRECTORY / "blocks.sh"
    """
    A function and a condition, without a warning.
    """
