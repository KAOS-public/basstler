"""
Calls that wait for an answer are made side by side.
"""

from __future__ import annotations

import pytest

from basstler.simultaneous_calls import SimultaneousCalls

from basstler_testing.calls_awaiting_company import CallsAwaitingCompany


def test_calls_wait_side_by_side():
    """
    Calls that are answered only together are all answered, in the order of the items.
    """
    company = CallsAwaitingCompany(expected_count=3)

    def double(number: int) -> int:
        """
        :param number: A number.
        :return: Twice as much, once the others wait too.
        """
        company.wait()
        return 2 * number

    answers = SimultaneousCalls(most_at_once=3).answers(call=double, items=(1, 2, 3))

    assert tuple(answers) == (2, 4, 6)


def test_a_call_that_fails_keeps_the_waiting_ones_from_being_made():
    """
    A failure reaches whoever asked, and the calls not begun by then are never made.
    """
    made = []

    def fail(number: int) -> None:
        """
        :param number: A number.
        :raises ValueError: Always.
        """
        made.append(number)
        raise ValueError(number)

    with pytest.raises(ValueError):
        tuple(SimultaneousCalls(most_at_once=1).answers(call=fail, items=range(1000)))

    assert len(made) < 1000
