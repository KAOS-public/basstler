"""
Moves the home directory by setting ``HOME`` in the environment itself, or under the
name an enumeration gives it.
"""

from __future__ import annotations

import os
from os import environ

from basstler.environment import OperatingSystemVariable


def test_with_a_home(tmp_path, monkeypatch, settings):
    """
    Sets ``HOME`` in each way, then a setting of that name which is no variable.
    """
    monkeypatch.setitem(os.environ, "HOME", str(tmp_path))  # violation
    monkeypatch.setenv(OperatingSystemVariable.HOME, str(tmp_path))  # violation
    os.environ["HOME"] = str(tmp_path)  # violation
    environ[OperatingSystemVariable.HOME] = str(tmp_path)  # violation

    monkeypatch.setitem(settings, "HOME", str(tmp_path))
    settings["HOME"] = str(tmp_path)
    os.environ["XDG_CACHE_HOME"] = str(tmp_path)
    assert os.environ["HOME"] != str(tmp_path.parent)
