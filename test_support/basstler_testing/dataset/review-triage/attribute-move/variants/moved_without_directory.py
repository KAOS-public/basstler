"""
The files the tool names.
"""

from __future__ import annotations

from enum import StrEnum


class PluginLocation(StrEnum):
    """
    A file of the plugin.
    """

    SAVE_SCRIPT = "hooks/save.sh"
    """
    The script saving the notes.
    """
