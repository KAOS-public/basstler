"""
The functions a sample suite runs.
"""

from __future__ import annotations


def run_while_loading() -> int:
    """
    Run when the module is imported.
    """
    return 1


LOADED = run_while_loading()
"""
A value made at import.
"""


def run_by_one_test() -> int:
    """
    Run by one test alone.
    """

    def within() -> int:
        return 2

    return within()


def run_by_shared_fixture() -> int:
    """
    Run once for every test using the fixture.
    """
    return 3


def run_in_another_process() -> int:
    """
    Run by a program a test starts.
    """
    return 4


def run_by_no_test() -> int:
    """
    Never run.
    """
    return 5
