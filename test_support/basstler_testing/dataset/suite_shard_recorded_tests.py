"""
A suite of passing tests, two lasting long enough for a run to record their durations
and one too short.
"""

from __future__ import annotations

import time

from basstler_testing.suite_shard import MINIMUM_RECORDED_SECONDS

# %% the tests


def test_first_long_enough():
    """
    Last the minimum a run records.
    """
    time.sleep(MINIMUM_RECORDED_SECONDS)


def test_second_long_enough():
    """
    Last the minimum a run records.
    """
    time.sleep(MINIMUM_RECORDED_SECONDS)


def test_too_short():
    """
    End at once, too short to be recorded.
    """


LONG_ENOUGH_TESTS = (test_first_long_enough, test_second_long_enough)
"""
The tests lasting long enough to be recorded.
"""
