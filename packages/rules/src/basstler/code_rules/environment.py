"""
The environment variables the programs the code rules run would read.
"""

from __future__ import annotations

from basstler.environment import EnvironmentVariable


class ShellcheckVariable(EnvironmentVariable):
    """
    The variables shellcheck reads.
    """

    OPTIONS = "SHELLCHECK_OPTS"
    """
    Options it adds to those it is run with.
    """
