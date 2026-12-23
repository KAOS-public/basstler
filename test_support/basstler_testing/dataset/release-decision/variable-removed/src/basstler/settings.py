"""
Things a project configures.
"""

from __future__ import annotations

from basstler.environment import EnvironmentVariable
from basstler.playbook.component import PlaybookComponent


class GreetingVariable(EnvironmentVariable):
    """
    The variables greeting reads.
    """


class GreetingStyle(PlaybookComponent):
    """
    How a project greets.
    """
