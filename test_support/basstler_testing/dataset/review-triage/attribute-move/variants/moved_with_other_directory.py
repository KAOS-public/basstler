"""
The files setting the tool up.
"""

from __future__ import annotations

from enum import StrEnum


class SetupPluginLocation(StrEnum):
    """
    A file of the plugin that sets the tool up.
    """

    HOOKS = "scripts"
    """
    The hook scripts.
    """

    SETUP_SCRIPT = HOOKS + "/setup.sh"
    """
    The script setting the tool up.
    """
