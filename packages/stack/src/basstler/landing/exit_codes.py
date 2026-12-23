"""
What the landing commands' exit status tells a caller.
"""

from __future__ import annotations

from basstler.exit_codes import ExitCode, StackExitCode


class LandingExitCode(ExitCode):
    """
    How a ``basstler land`` command ended.
    """

    SUCCESS = 0
    """
    Every pull request given may land, or the batch was landed.
    """

    USAGE = StackExitCode.USAGE.value
    """
    No such command, or the wrong arguments.
    """

    SOME_LEFT_OUT = 3
    """
    The rest of the batch may land, without the pull requests the report names.
    """

    NOTHING_LANDABLE = 4
    """
    No batch passed, so nothing may land.
    """

    LANDING_REFUSED = 5
    """
    What was checked is not what would land; the reasons are on stderr.
    """

    DESTINATION_NOT_LOCAL = 7
    """
    The destination is not a bare repository on this machine.
    """
