"""
The rows of an archive.
"""

from __future__ import annotations

ROW_LIMIT = 5
"""
The lowest number of rows that is too many for archives.
"""


def fits(row_count: int) -> bool:
    """
    :param row_count: How many rows there are.
    :return: Whether they are few enough.
    """
    return row_count < ROW_LIMIT
