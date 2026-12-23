"""
A test that never ends, beside one that does.
"""

import threading

# %% waiting


def test_nobody_comes():
    """
    Waits for an event nothing sets.
    """
    threading.Event().wait()


def test_one_is_one():
    """
    Holds.
    """
    assert 1 == 1
