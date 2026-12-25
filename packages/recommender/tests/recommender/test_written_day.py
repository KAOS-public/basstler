"""
Tests for basstler.recommender.written_day: the days a text names.
"""

from __future__ import annotations

from datetime import date

import pytest

from basstler.recommender.written_day import WrittenDay

WRITTEN_ON = date(2030, 1, 21)
"""
The day every text is written.
"""


@pytest.mark.parametrize(
    ("text", "days"),
    [
        ("By 2030-02-14, as a demo", [date(2030, 2, 14)]),
        ("14 February", [date(2030, 2, 14)]),
        ("before 3 Jan", [date(2031, 1, 3)]),
        ("3 March 2032 or 2030-04-01", [date(2030, 4, 1), date(2032, 3, 3)]),
        ("30 February", []),
        ("in two weeks", []),
    ],
)
def test_a_day_is_read_as_it_is_written(text: str, days: list[date]):
    """
    One without its year is the next of that name.
    """
    assert [
        written.day for written in WrittenDay.every_in(text=text, written_on=WRITTEN_ON)
    ] == days
