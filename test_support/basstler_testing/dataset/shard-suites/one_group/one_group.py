"""
A suite of one group of tests, all of which one shard holds.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group("one group")
@pytest.mark.parametrize("number", range(8))
def test_of_the_group(number):
    """
    Passes, whichever shard runs it.
    """
