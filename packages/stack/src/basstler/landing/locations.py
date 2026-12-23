"""
The files landing keeps.
"""

from __future__ import annotations

from basstler.locations import RepositoryStateFile, RepositoryStateLocation


class LandingStateLocation(RepositoryStateFile):
    """
    Landing's scratch state.
    """

    RECORD = RepositoryStateLocation.DIRECTORY / "landing-record.json"
    """
    The last batch checked.
    """
