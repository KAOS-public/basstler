from __future__ import annotations

from program import State, is_open

NOT_OPEN = (State.LATE,)


def test_late_is_not_open():
    assert not any(is_open(state) for state in NOT_OPEN)
