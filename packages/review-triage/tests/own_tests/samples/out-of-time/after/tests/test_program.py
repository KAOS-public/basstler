from __future__ import annotations

import program


def test_waiting_ends():
    assert program.waited() == 1


def test_quick():
    assert program.quick() == 1
