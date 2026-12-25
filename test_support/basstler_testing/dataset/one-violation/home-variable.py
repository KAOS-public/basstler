"""
Breaks one rule in one place, with no other text its check may look for.
"""

from __future__ import annotations

from basstler.environment import OperatingSystemVariable


def test_home(monkeypatch):
    """
    Moves the home directory.
    """
    monkeypatch.setenv(OperatingSystemVariable.HOME, "/home")
