"""
A test that reads which installation of basstler it was told to use.
"""

from __future__ import annotations

import os

# %% surroundings


def test_no_installation_is_named():
    """
    Holds where no variable of basstler's is set.
    """
    assert not [name for name in os.environ if name.startswith("BASSTLER_")]
