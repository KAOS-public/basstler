from __future__ import annotations

import program
import pytest


def test_number_is_three():
    assert program.number() == 3


@pytest.mark.skip
def test_left_out():
    assert program.number() == 2
