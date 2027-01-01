"""
The files the tool names.
"""

from __future__ import annotations

from enum import StrEnum

ROOT = "/opt/"
"""
The directory the files are installed in.
"""


class PluginLocation(StrEnum):
    """
    A file of the plugin.
    """

    HOOKS = "hooks"
    """
    The hook scripts.
    """

    SETUP_SCRIPT = HOOKS + "/setup.sh"
    """
    The script setting the tool up.
    """

    SAVE_SCRIPT = HOOKS + "/save.sh"
    """
    The script saving the notes.
    """

    @property
    def installed_path(self) -> str:
        """
        Where the script is installed.
        """
        return ROOT + self.value
