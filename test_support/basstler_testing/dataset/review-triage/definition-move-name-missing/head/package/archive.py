"""
The columns of an archive.
"""

from __future__ import annotations

COLUMN_COUNT = 5
"""
How many columns an archive has.
"""


def fits(row_count: int) -> bool:
    """
    :param row_count: How many rows there are.
    :return: Whether they are few enough.
    """
    return row_count < ROW_LIMIT
