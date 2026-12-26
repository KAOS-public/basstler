"""
Tests for :mod:`basstler.plan_site.chip_tone`: how an item card's chips are coloured.
"""

from __future__ import annotations

import pytest

from basstler.github.pull_request_state import LiveState
from basstler.github.states import CombinedCheckState
from basstler.plan.model import ItemStatus
from basstler.plan_site.chip_tone import ChipTone

# %% chip tones


@pytest.mark.parametrize(
    "check_state", [CombinedCheckState.FAILURE, CombinedCheckState.ERROR]
)
def test_a_failed_check_is_bad(check_state: CombinedCheckState):
    """
    A failed check is bad.
    """
    assert ChipTone.from_check_state(check_state=check_state) is ChipTone.BAD


def test_passing_checks_are_good():
    """
    Passing checks are good.
    """
    assert (
        ChipTone.from_check_state(check_state=CombinedCheckState.SUCCESS)
        is ChipTone.GOOD
    )


@pytest.mark.parametrize(
    "check_state", [CombinedCheckState.PENDING, CombinedCheckState.EXPECTED]
)
def test_unfinished_checks_are_a_warning(check_state: CombinedCheckState):
    """
    Unfinished checks are a warning.
    """
    assert ChipTone.from_check_state(check_state=check_state) is ChipTone.WARNING


def test_checks_nothing_reported_are_idle():
    """
    Checks nothing reported are idle.
    """
    assert (
        ChipTone.from_check_state(check_state=CombinedCheckState.NOT_REPORTED)
        is ChipTone.IDLE
    )


def test_every_status_and_live_state_has_a_tone():
    """
    Every status and live state has a tone.
    """
    assert {ChipTone.from_status(status=status) for status in ItemStatus} <= set(
        ChipTone
    )
    assert {ChipTone.from_live_state(live_state=state) for state in LiveState} <= set(
        ChipTone
    )


def test_a_merged_pull_request_is_good():
    """
    A merged pull request is good.
    """
    assert ChipTone.from_live_state(live_state=LiveState.MERGED) is ChipTone.GOOD


def test_a_blocked_item_is_bad():
    """
    A blocked item is bad.
    """
    assert ChipTone.from_status(status=ItemStatus.BLOCKED) is ChipTone.BAD
