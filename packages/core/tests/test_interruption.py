"""
Tests for :mod:`basstler.interruption`: what an interrupted block tells its threads.
"""

from __future__ import annotations

from threading import Event

import pytest

from basstler.interruption import InterruptibleThreads


@pytest.fixture
def interrupted(monkeypatch: pytest.MonkeyPatch) -> Event:
    """
    :return: What :class:`InterruptibleThreads` sets, of this test alone.
    """
    event = Event()
    monkeypatch.setattr(InterruptibleThreads, "interrupted", event)
    return event


@pytest.mark.parametrize(
    ("raised", "is_told"), [(KeyboardInterrupt, True), (LookupError, False)]
)
def test_only_an_interruption_is_told_to_the_threads(
    raised: type[BaseException], is_told: bool, interrupted: Event
):
    """
    The block's exception goes on either way.
    """
    with pytest.raises(raised), InterruptibleThreads():
        raise raised()

    assert interrupted.is_set() is is_told


def test_a_block_that_ends_tells_its_threads_nothing(interrupted: Event):
    """
    What they still do goes on.
    """
    with InterruptibleThreads():
        pass

    assert not interrupted.is_set()
