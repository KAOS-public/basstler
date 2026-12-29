"""
Tests for basstler.github.pull_request_models.CheckStatus: which reported checks hold a
pull request back.
"""

from __future__ import annotations

import pytest

from basstler.github.pull_request_models import CheckResult, CheckStatus
from basstler.github.states import CheckOutcome

# %% checks holding a pull request back


@pytest.mark.parametrize(
    ("outcome", "holds_back"),
    [
        (CheckOutcome.SUCCESS, False),
        (CheckOutcome.NEUTRAL, False),
        (CheckOutcome.SKIPPED, False),
        (CheckOutcome.FAILURE, True),
        (CheckOutcome.ERROR, True),
        (CheckOutcome.CANCELLED, True),
        (CheckOutcome.TIMED_OUT, True),
        (CheckOutcome.ACTION_REQUIRED, True),
        (CheckOutcome.STALE, True),
        (CheckOutcome.STARTUP_FAILURE, True),
        (CheckOutcome.PENDING, True),
        (CheckOutcome.EXPECTED, True),
    ],
)
def test_a_check_holds_the_pull_request_back_unless_it_passed_or_was_set_aside(
    outcome: CheckOutcome, holds_back: bool
):
    """
    Only a passed, neutral or skipped check leaves the pull request free.
    """
    check = CheckResult(name="a check", outcome=outcome, target_url="")

    assert CheckStatus.over(results=[check]).holding_back == (
        [check] if holds_back else []
    )


# %% whether any check tested the commit


@pytest.mark.parametrize(
    ("outcome", "tested_nothing"),
    [
        (outcome, outcome in {CheckOutcome.NEUTRAL, CheckOutcome.SKIPPED})
        for outcome in CheckOutcome
    ],
)
def test_checks_tested_nothing_only_when_each_was_skipped_or_neutral(
    outcome: CheckOutcome, tested_nothing: bool
):
    """
    One check with any other outcome, beside a skipped one, did test the commit or will.
    """
    checks = CheckStatus.over(
        results=[
            CheckResult(name="a check", outcome=beside, target_url="")
            for beside in (CheckOutcome.SKIPPED, outcome)
        ]
    )

    assert checks.tested_nothing is tested_nothing
