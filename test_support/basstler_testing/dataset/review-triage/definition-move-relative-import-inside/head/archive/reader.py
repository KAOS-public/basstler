"""
What an archive reads from its settings.
"""

from __future__ import annotations

SETTINGS_NAME = "archive"
"""
The name the settings are listed under.
"""


def row_limit() -> int:
    """
    :return: The lowest number of rows that is too many.
    """
    from . import settings

    return settings.ROW_LIMIT
