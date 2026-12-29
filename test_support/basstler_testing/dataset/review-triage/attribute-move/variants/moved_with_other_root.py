"""
The files setting the tool up.
"""

from __future__ import annotations

from enum import StrEnum

from tool.locations import PluginLocation

ROOT = "/srv/"
"""
The directory the files are installed in.
"""


class SetupPluginLocation(StrEnum):
    """
    A file of the plugin that sets the tool up.
    """

    SETUP_SCRIPT = PluginLocation.HOOKS + "/setup.sh"
    """
    The script setting the tool up.
    """

    @property
    def installed_path(self) -> str:
        """
        Where the script is installed.
        """
        return ROOT + self.value
