"""
Stand-ins that show which git runners are built with the network timeout.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner


def forbid_runners_with_network_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Make building a runner with the network timeout fail, for code no hook runs.

    :param monkeypatch: The fixture undoing the change after the test.
    """

    def refuse(cls: type[GitCommandRunner], working_directory: Path) -> None:
        raise AssertionError(f"{cls.__name__} built with a network timeout")

    monkeypatch.setattr(GitCommandRunner, "with_network_timeout", classmethod(refuse))
