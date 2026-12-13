"""
The environment variables the setup reads.
"""

from __future__ import annotations

from basstler.locations import BasstlerShellVariable


class SetupBasstlerVariable(BasstlerShellVariable):
    """
    The shell configuration's variables the setup reads.
    """

    HOME = "BASSTLER_HOME"
    """
    Where basstler keeps the environments and programs it installs for the user.
    """
