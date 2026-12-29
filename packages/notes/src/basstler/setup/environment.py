"""
The environment variables the setup reads.
"""

from __future__ import annotations

from basstler.environment import EnvironmentVariable
from basstler.locations import BasstlerShellVariable


class SetupBasstlerVariable(BasstlerShellVariable):
    """
    The shell configuration's variables the setup reads.
    """

    HOME = "BASSTLER_HOME"
    """
    Where basstler keeps the environments and programs it installs for the user.
    """

    REPOSITORY_URL = "BASSTLER_REPOSITORY_URL"
    """
    The repository an installed plugin's package comes from, basstler's own when unset.
    """


class GitAuthorVariable(EnvironmentVariable):
    """
    The variables git authors a commit with, over every git configuration.
    """

    NAME = "GIT_AUTHOR_NAME"
    """
    The author's name.
    """

    EMAIL = "GIT_AUTHOR_EMAIL"
    """
    The author's address.
    """
